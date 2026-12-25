import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
import sys
sys.path.insert(0, str(ROOT / "scripts/release"))
from read_release import parse_release_yaml, validate_main_release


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

    def test_unlabeled_or_wrong_base_merge_cannot_publish(self):
        for branch, labels in (
            ("main", []),
            ("release/8.0", [{"name": "release-on-merge"}]),
        ):
            with self.subTest(branch=branch):
                result = self.resolve(
                    "pull_request", pull_request={"merged": True, "base": {"ref": branch}, "labels": labels},
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("release_ocis=true", result.stdout)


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
