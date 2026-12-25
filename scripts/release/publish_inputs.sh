#!/usr/bin/env bash
set -euo pipefail

case "${GITHUB_EVENT_NAME}" in
  pull_request)
    jq -e '
      .pull_request.merged == true
      and .pull_request.base.ref == "release/8.0"
      and any(.pull_request.labels[]; .name == "release-on-merge")
    ' "${GITHUB_EVENT_PATH}" >/dev/null
    base_sha="$(jq -er '.pull_request.base.sha' "${GITHUB_EVENT_PATH}")"
    head_sha="$(jq -er '.pull_request.merge_commit_sha' "${GITHUB_EVENT_PATH}")"
    GITHUB_OUTPUT= python3 scripts/release/sync_chart_defaults.py --check --base-ref "${base_sha}"
    python3 scripts/release/read_release.py --publish --base-sha "${base_sha}" --head-sha "${head_sha}"
    ;;
  workflow_dispatch)
    test "${GITHUB_REF}" = refs/heads/release/8.0
    GITHUB_OUTPUT= python3 scripts/release/sync_chart_defaults.py --check
    python3 scripts/release/read_release.py --publish
    ;;
  *)
    echo "Unsupported event for publication: ${GITHUB_EVENT_NAME}" >&2
    exit 1
    ;;
esac
