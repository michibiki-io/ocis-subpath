#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import contextlib
import io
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


class UpdateUpstreamDefaultsTests(unittest.TestCase):
    @mock.patch.object(update_upstream_defaults.subprocess, "check_output", return_value="")
    def test_tracking_outputs_publish_refs_and_advance_local_defaults(self, _git):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in (
                "release.yaml", "charts/ocis-subpath/Chart.yaml", "charts/ocis-subpath/values.yaml",
                "images/ocis-subpath/Dockerfile", "images/web-assets-patcher/Dockerfile",
                "scripts/build-patcher-image.sh", "compose/.env.example", "compose/docker-compose.yml",
            ):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text((update_upstream_defaults.ROOT / name).read_text())
            release = update_upstream_defaults.parse_release_yaml(root / "release.yaml")
            refs = [release[key]["upstreamRef"].rsplit(".", 1) for key in ("ocis", "web")]
            ocis, web = [f"{prefix}.{int(patch) + 1}" for prefix, patch in refs]
            for current in (False, True):
                output = io.StringIO()
                with (
                    mock.patch.object(update_upstream_defaults, "ROOT", root),
                    mock.patch.object(sys, "argv", ["update_upstream_defaults.py", "--ocis-ref", ocis, "--web-ref", web]),
                    mock.patch.dict("os.environ", {"GITHUB_OUTPUT": ""}),
                    contextlib.redirect_stdout(output),
                ):
                    self.assertEqual(update_upstream_defaults.main(), 0)
                self.assertIn(f"changed={str(not current).lower()}", output.getvalue())
                self.assertIn(f"next_ocis_ref={ocis}", output.getvalue())
                self.assertIn(f"next_web_ref={web}", output.getvalue())
            self.assertIn(f"OWNCLOUD_WEB_REF={web}", (root / "compose/.env.example").read_text())
            self.assertIn(f"OCIS_REF:-{ocis}", (root / "compose/docker-compose.yml").read_text())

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

    def test_main_repairs_chart_default_drift_without_upstream_movement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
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
    tag: "web-v12.4.0-subpath.3"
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

            output = io.StringIO()
            with (
                mock.patch.object(update_upstream_defaults, "ROOT", root),
                mock.patch.object(
                    sys,
                    "argv",
                    ["update_upstream_defaults.py", "--ocis-ref", "v8.0.4", "--web-ref", "v12.4.0"],
                ),
                contextlib.redirect_stdout(output),
            ):
                self.assertEqual(update_upstream_defaults.main(), 0)

            self.assertIn("changed=true", output.getvalue())
            self.assertIn(
                '    tag: "web-v12.4.0-subpath.4"',
                (root / "charts/ocis-subpath/values.yaml").read_text(encoding="utf-8"),
            )
            self.assertIn("version: 0.2.6", (root / "charts/ocis-subpath/Chart.yaml").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
