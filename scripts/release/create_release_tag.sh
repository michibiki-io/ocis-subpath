#!/usr/bin/env bash
set -euo pipefail

: "${GIT_TAG:?GIT_TAG is required}"
: "${GITHUB_SHA:?GITHUB_SHA is required}"

git fetch --force --tags origin

if git rev-parse -q --verify "refs/tags/${GIT_TAG}" >/dev/null; then
  tagged_commit="$(git rev-list -n 1 "${GIT_TAG}")"
  if [ "${tagged_commit}" = "${GITHUB_SHA}" ]; then
    echo "Tag already exists on this commit: ${GIT_TAG}"
    exit 0
  fi

  echo "Refusing to move ${GIT_TAG}; it already points to ${tagged_commit}, not ${GITHUB_SHA}" >&2
  exit 1
fi

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git tag -a "${GIT_TAG}" "${GITHUB_SHA}" -m "Release ${GIT_TAG}"
git push origin "refs/tags/${GIT_TAG}"
