import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from upstream_series import latest_release, maintenance_ready, standalone_web


class UpstreamSeriesTests(unittest.TestCase):
    def test_selects_the_highest_published_stable_for_each_series(self):
        def release(tag, *, draft=False, prerelease=False, published_at="2026-12-25"):
            return dict(tag_name=tag, draft=draft, prerelease=prerelease, published_at=published_at)

        pages = [[release("v8.0.9"), release("v9.0.0"), release("v8.2.4")], [
            release("v8.0.12"), release("v8.0.13", draft=True),
            release("v9.0.1", published_at=None), release("v9.0.2-rc.1", prerelease=True),
        ]]
        self.assertEqual(latest_release(pages, "8.0"), "v8.0.12")
        self.assertEqual(latest_release(pages, "9.0"), "v9.0.0")

    def test_waits_for_the_maintenance_branch_bootstrap(self):
        self.assertFalse(maintenance_ready("v8.0.5", "0.2.8"))
        self.assertFalse(maintenance_ready("v8.0.12", "0.2.11"))
        self.assertFalse(maintenance_ready("v8.2.4", "0.2.12"))
        self.assertTrue(maintenance_ready("v8.0.12", "0.2.12"))
        self.assertTrue(maintenance_ready("v8.0.13", "0.2.13"))

    def test_standalone_web_must_be_unambiguous(self):
        self.assertEqual(standalone_web("WEB_ASSETS_VERSION = v12.3.6\n"), "v12.3.6")
        for invalid in ("# No Web version", "WEB_ASSETS_VERSION = latest", "WEB_ASSETS_VERSION = v12.3.6\nWEB_ASSETS_VERSION = v12.3.7"):
            with self.subTest(invalid=invalid), self.assertRaises(SystemExit):
                standalone_web(invalid)
