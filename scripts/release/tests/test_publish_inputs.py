import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[3]
import sys
sys.path.insert(0, str(ROOT / "scripts/release"))
from read_release import check_new_release_tags, parse_release_yaml, unpublished_targets, validate_main_release


class PublishInputsTests(unittest.TestCase):
    def resolve(self, event, ref="", pull_request=None):
        with tempfile.TemporaryDirectory() as directory:
            payload = Path(directory) / "event.json"
            payload.write_text(json.dumps({"pull_request": pull_request}))
            env = dict(os.environ, GITHUB_EVENT_NAME=event, GITHUB_REF=ref, GITHUB_EVENT_PATH=str(payload))
            env.pop("GITHUB_OUTPUT", None)
            env.pop("GITHUB_TOKEN", None)
            return subprocess.run(
                ["bash", "scripts/release/publish_inputs.sh"], cwd=ROOT, env=env,
                capture_output=True, text=True,
            )

    def test_dispatch_uses_the_configured_artifacts(self):
        result = self.resolve("workflow_dispatch", "refs/heads/main")
        self.assertEqual(result.returncode, 0, result.stderr)
        definitions = (ROOT / "release.yaml").read_text()
        chart = (ROOT / "charts/ocis-subpath/Chart.yaml").read_text()
        values = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        self.assertIn(f'imageTag: {values["ocis_image_tag"]}', definitions)
        self.assertIn(f'imageTag: {values["patcher_image_tag"]}', definitions)
        self.assertIn(f'version: {values["chart_version"]}', chart)

    def test_dispatch_rejects_a_different_branch(self):
        result = self.resolve("workflow_dispatch", "refs/heads/release/8.0")
        self.assertNotEqual(result.returncode, 0)

    def test_labeled_merge_on_the_main_branch_is_required(self):
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        branch = "main"
        accepted = dict(
            merged=True, base={"ref": branch, "sha": head}, merge_commit_sha=head,
            labels=[{"name": "release-on-merge"}],
        )
        result = self.resolve("pull_request", pull_request=accepted)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ocis_ref=v9.0.", result.stdout)

        for invalid in (
            {"labels": []},
            {"base": {"ref": "release/8.0", "sha": head}},
            {"merged": False},
        ):
            with self.subTest(invalid=invalid):
                result = self.resolve("pull_request", pull_request=accepted | invalid)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("ocis_ref=", result.stdout)

    def test_publication_rejects_standalone_web_and_wrong_series(self):
        data = parse_release_yaml(ROOT / "release.yaml")
        with self.subTest("standalone web"):
            data["web"]["repo"] = "https://github.com/owncloud/web.git"
            with self.assertRaisesRegex(SystemExit, "same upstream source"):
                validate_main_release(data, "0.4.0")
        with self.subTest("wrong oCIS series"):
            data["ocis"]["upstreamRef"] = "v8.0.12"
            with self.assertRaisesRegex(SystemExit, "v9.0.x"):
                validate_main_release(data, "0.4.0")

    def test_already_released_artifacts_are_not_published_again(self):
        self.assertEqual(
            unpublished_targets(
                {"release_ocis": "true", "release_patcher": "true", "release_chart": "false"},
                {"ocis": False, "patcher": True, "chart": True},
            ),
            {"release_ocis": "false", "release_patcher": "true", "release_chart": "false"},
        )

    @mock.patch("read_release.tag_exists", return_value=True)
    def test_a_selected_existing_tag_is_a_preflight_error(self, tag_exists):
        tags = {"ocis": "ocis/v9.0.0-subpath.1", "chart": "chart/v0.4.0"}
        with self.assertRaisesRegex(SystemExit, "Release tags already exist"):
            check_new_release_tags({"release_ocis": "true", "release_chart": "false"}, tags)
        tag_exists.assert_called_once_with(tags["ocis"])
