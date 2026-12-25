#!/usr/bin/env python3
"""Resolve the source pair for a single release branch."""

import argparse
import json
import os
import re
from pathlib import Path
from urllib.request import urlopen

from sync_chart_defaults import parse_release_yaml, read_chart_metadata
from update_upstream_defaults import STABLE_RELEASE_TAG, version_key


def latest_release(pages, series):
    return max(
        (
            release["tag_name"]
            for page in pages
            for release in page
            if not release["draft"]
            and not release["prerelease"]
            and release["published_at"]
            and STABLE_RELEASE_TAG.fullmatch(release["tag_name"])
            and release["tag_name"].startswith(f"v{series}.")
        ),
        key=version_key,
        default=None,
    )


def maintenance_ready(ref, chart):
    return (
        re.fullmatch(r"v8\.0\.[0-9]+", ref)
        and version_key(ref) >= (8, 0, 12)
        and re.fullmatch(r"0\.2\.[0-9]+", chart)
        and version_key(chart) >= (0, 2, 12)
    )


def standalone_web(makefile):
    refs = re.findall(r"^WEB_ASSETS_VERSION[ \t]*[:?]?=[ \t]*(v12\.[0-9]+\.[0-9]+)[ \t]*$", makefile, re.MULTILINE)
    if len(refs) != 1:
        raise SystemExit("Cannot determine the standalone Web version from the tagged oCIS Makefile")
    return refs[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", choices=("8.0", "9.0"), required=True)
    parser.add_argument("--releases", type=Path, required=True)
    parser.add_argument("--checkout", type=Path, required=True)
    args = parser.parse_args()

    current = parse_release_yaml(args.checkout / "release.yaml")
    current_ref = current["ocis"]["upstreamRef"]
    chart_version, _ = read_chart_metadata((args.checkout / "charts/ocis-subpath/Chart.yaml").read_text())
    latest = latest_release(json.loads(args.releases.read_text()), args.series)
    ready = current_ref.startswith(f"v{args.series}.")
    if args.series == "8.0":
        ready = maintenance_ready(current_ref, chart_version)
    output = Path(os.environ["GITHUB_OUTPUT"])
    if not ready or not latest or version_key(latest) <= version_key(current_ref):
        with output.open("a") as fh:
            print("update=false", file=fh)
        return

    if args.series == "8.0":
        url = f"https://raw.githubusercontent.com/owncloud/ocis/{latest}/services/web/Makefile"
        with urlopen(url, timeout=20) as response:
            web_ref = standalone_web(response.read().decode("utf-8"))
    else:
        web_ref = latest

    with output.open("a") as fh:
        print(f"update=true\nocis_ref={latest}\nweb_ref={web_ref}", file=fh)


if __name__ == "__main__":
    main()
