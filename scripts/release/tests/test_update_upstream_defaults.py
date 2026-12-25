#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import contextlib
import io
import json
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "update_upstream_defaults.py"
SPEC = importlib.util.spec_from_file_location("update_upstream_defaults", MODULE_PATH)
assert SPEC and SPEC.loader
update_upstream_defaults = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(update_upstream_defaults)


def release(
    tag: str, *, draft: bool = False, prerelease: bool = False, published_at: str | None = "2026-11-26T21:07:30Z",
) -> dict:
    return {"tag_name": tag, "draft": draft, "prerelease": prerelease, "published_at": published_at}


class UpdateUpstreamDefaultsTests(unittest.TestCase):
    @mock.patch.object(update_upstream_defaults.subprocess, "check_output", return_value="patcher/web-v12.3.6-subpath.1\npatcher/web-v12.3.6-subpath.4\n")
    def test_next_web_tag_does_not_reuse_a_published_revision(self, _git):
        self.assertEqual(
            update_upstream_defaults.next_web_tag_for_ref("v12.3.6", "v12.3.5", "web-v12.3.5-subpath.1"),
            "web-v12.3.6-subpath.5",
        )


    @mock.patch.object(update_upstream_defaults.subprocess, "check_output", return_value="")
    def test_next_tags_preserve_ocis_revision_when_only_web_moves(self, _git) -> None:
        self.assertEqual(
            update_upstream_defaults.next_ocis_tag_for_ref(
                "v8.0.1",
                "v8.0.1",
                "8.0.1-subpath.2",
            ),
            "8.0.1-subpath.2",
        )
        self.assertEqual(
            update_upstream_defaults.next_web_tag_for_ref(
                "v12.3.4",
                "v12.3.3",
                "web-v12.3.3-subpath.7",
            ),
            "web-v12.3.4-subpath.1",
        )

    @mock.patch.object(update_upstream_defaults.subprocess, "check_output", return_value="")
    def test_next_tags_preserve_web_revision_when_only_ocis_moves(self, _git) -> None:
        self.assertEqual(
            update_upstream_defaults.next_ocis_tag_for_ref(
                "v8.0.2",
                "v8.0.1",
                "8.0.1-subpath.2",
            ),
            "8.0.2-subpath.1",
        )
        self.assertEqual(
            update_upstream_defaults.next_web_tag_for_ref(
                "v12.3.3",
                "v12.3.3",
                "web-v12.3.3-subpath.7",
            ),
            "web-v12.3.3-subpath.7",
        )

    def test_refs_are_read_from_current_tags(self) -> None:
        self.assertEqual(update_upstream_defaults.ocis_ref_from_tag("8.0.1-subpath.2"), "v8.0.1")
        self.assertEqual(update_upstream_defaults.web_ref_from_tag("web-v12.3.3-subpath.7"), "v12.3.3")

    def write_checkout(self, root: Path) -> None:
        (root / "charts/ocis-subpath").mkdir(parents=True)
        (root / "images/ocis-subpath").mkdir(parents=True)
        (root / "scripts").mkdir()
        (root / "release.yaml").write_text(
            """\
release:
  mode: auto
ocis:
  upstreamRef: v8.0.4
  imageTag: 8.0.4-subpath.1
  repo: https://github.com/owncloud/ocis.git
web:
  upstreamRef: v12.4.0
  repo: https://github.com/owncloud/web.git
patcher:
  imageTag: web-v12.4.0-subpath.4
""",
            encoding="utf-8",
        )
        (root / "charts/ocis-subpath/values.yaml").write_text(
            """\
image:
  tag: "8.0.4-subpath.1"
webAssetsPatcher:
  image:
    tag: "web-v12.4.0-subpath.4"
""",
            encoding="utf-8",
        )
        (root / "charts/ocis-subpath/Chart.yaml").write_text(
            """\
apiVersion: v2
name: ocis-subpath
version: 0.2.5
appVersion: "ocis-8.0.4-subpath.1"
""",
            encoding="utf-8",
        )

        (root / "images/ocis-subpath/Dockerfile").write_text("ARG OCIS_REF=v8.0.4\n", encoding="utf-8")
        (root / "scripts/build-patcher-image.sh").write_text(
            'OWNCLOUD_WEB_REF="${OWNCLOUD_WEB_REF:-v12.4.0}"\n'
            'IMAGE_NAME="${IMAGE_NAME:-ocis-web-assets-patcher:web-v12.4.0-subpath.4}"\n',
            encoding="utf-8",
        )

    def run_update(self, root: Path, *args: str) -> str:
        output = io.StringIO()
        with (
            mock.patch.object(update_upstream_defaults, "ROOT", root),
            mock.patch.object(update_upstream_defaults.subprocess, "check_output", return_value=""),
            mock.patch.object(sys, "argv", ["update_upstream_defaults.py", *args]),
            mock.patch.dict("os.environ", {"GITHUB_OUTPUT": ""}),
            contextlib.redirect_stdout(output),
        ):
            self.assertEqual(update_upstream_defaults.main(), 0)
        return output.getvalue()

    def test_main_repairs_chart_default_drift_without_upstream_movement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_checkout(root)
            values = root / "charts/ocis-subpath/values.yaml"
            values.write_text(
                values.read_text(encoding="utf-8").replace("web-v12.4.0-subpath.4", "web-v12.4.0-subpath.3"),
                encoding="utf-8",
            )
            output = self.run_update(root, "--ocis-ref", "v8.0.4", "--web-ref", "v12.4.0")

            self.assertIn("changed=true", output)
            self.assertIn('    tag: "web-v12.4.0-subpath.4"', values.read_text(encoding="utf-8"))
            self.assertIn("version: 0.2.6", (root / "charts/ocis-subpath/Chart.yaml").read_text(encoding="utf-8"))

    def test_upgrades_ocis_while_keeping_web_ref_and_patch_revision(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_checkout(root)
            ocis_releases = root / "ocis-releases.json"
            web_releases = root / "web-releases.json"
            ocis_releases.write_text(json.dumps([[release("v8.0.5")]]), encoding="utf-8")
            web_releases.write_text(json.dumps([[release("v12.3.6")]]), encoding="utf-8")

            output = self.run_update(
                root, "--ocis-releases", str(ocis_releases), "--web-releases", str(web_releases),
            )

            self.assertIn("changed=true", output)
            self.assertIn("next_ocis_ref=v8.0.5", output)
            self.assertIn("next_ocis_tag=8.0.5-subpath.1", output)
            self.assertIn("next_web_ref=v12.4.0", output)
            self.assertIn("next_web_tag=web-v12.4.0-subpath.4", output)
            config = (root / "release.yaml").read_text(encoding="utf-8")
            self.assertIn("upstreamRef: v8.0.5", config)
            self.assertIn("upstreamRef: v12.4.0", config)
            self.assertIn("ARG OCIS_REF=v8.0.5", (root / "images/ocis-subpath/Dockerfile").read_text(encoding="utf-8"))
            self.assertIn(":-v12.4.0", (root / "scripts/build-patcher-image.sh").read_text(encoding="utf-8"))

    def test_equal_and_older_candidates_leave_synchronized_defaults_in_place(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_checkout(root)
            config = root / "release.yaml"
            original = config.read_text(encoding="utf-8")

            output = self.run_update(root, "--ocis-ref", "v8.0.3", "--web-ref", "v12.4.0")

            self.assertIn("changed=false", output)
            self.assertIn("next_ocis_ref=v8.0.4", output)
            self.assertIn("next_web_tag=web-v12.4.0-subpath.4", output)
            self.assertEqual(config.read_text(encoding="utf-8"), original)

    def test_latest_stable_ref_ranks_all_pages_and_filters_unsupported_releases(self) -> None:
        pages = [
            [
                release("v8.9.99"),
                release("v8.10.3"),
                release("v9.0.0", draft=True),
                release("v9.0.1", prerelease=True),
                release("v9.0.2", published_at=None),
            ],
            [
                release("v8.10.12"),
                release("v9.0.0-rc.1"),
                release("v9.0.0+build"),
                release("v09.0.0"),
                release("9.0.0"),
            ],
        ]
        with tempfile.TemporaryDirectory() as tmp:
            releases = Path(tmp) / "releases.json"
            releases.write_text(json.dumps(pages), encoding="utf-8")
            self.assertEqual(update_upstream_defaults.latest_stable_ref(releases), "v8.10.12")

    def test_latest_stable_ref_errors_when_no_eligible_release_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            releases = Path(tmp) / "releases.json"
            releases.write_text(json.dumps([[release("v9.0.0", prerelease=True)]]), encoding="utf-8")

            with self.assertRaisesRegex(SystemExit, "No supported stable release"):
                update_upstream_defaults.latest_stable_ref(releases)


if __name__ == "__main__":
    unittest.main()
