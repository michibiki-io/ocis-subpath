#!/usr/bin/env bash
set -euo pipefail

OWNCLOUD_WEB_REF="${OWNCLOUD_WEB_REF:-v9.0.0}"
OWNCLOUD_WEB_REPO="${OWNCLOUD_WEB_REPO:-https://github.com/owncloud/ocis.git}"
OWNCLOUD_WEB_SOURCE_DIR="${OWNCLOUD_WEB_SOURCE_DIR:-web}"
NODE_IMAGE="${NODE_IMAGE:-node:24.15.0-alpine}"
IMAGE_NAME="${IMAGE_NAME:-ocis-web-assets-patcher:web-v9.0.0-subpath.1}"

docker build \
  -f images/web-assets-patcher/Dockerfile \
  --build-arg "OWNCLOUD_WEB_REF=${OWNCLOUD_WEB_REF}" \
  --build-arg "OWNCLOUD_WEB_REPO=${OWNCLOUD_WEB_REPO}" \
  --build-arg "OWNCLOUD_WEB_SOURCE_DIR=${OWNCLOUD_WEB_SOURCE_DIR}" \
  --build-arg "NODE_IMAGE=${NODE_IMAGE}" \
  -t "${IMAGE_NAME}" \
  images/web-assets-patcher
