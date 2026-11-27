#!/usr/bin/env bash
# rebuild_gitea_mcp.sh — show that the gitea-mcp binary that ran in the measured
# configuration is exactly gitea-mcp v1.13.0 (commit 34ba56e9…), by rebuilding it from the
# source archive kept in this repo and comparing sha256 with the binary in the image.
#
# Expected: a24df0d1412b48944eec34a2370978e3714fa5b418ff5fa0d2fadd2b9ae301a5
#   = /app/gitea-mcp in docker.gitea.com/gitea-mcp-server@sha256:2daf12df…ea18 (linux/amd64)
# Build recipe = the repository's own Dockerfile at that commit:
#   CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -ldflags="-s -w -X main.Version=1.13.0"
# with the Go version recorded in the binary's build info (go1.27.3).
# Needs: go (any recent; GOTOOLCHAIN downloads go1.27.3) and network access to the Go
# module proxy. Builds only; the result is hashed, never executed.
#
# Optional: pass the binary copied out of the image on vm-c to compare against it too:
#   docker create --pull never --name t docker.gitea.com/gitea-mcp-server@sha256:2daf12df…ea18
#   docker cp t:/app/gitea-mcp ./gitea-mcp.from-image && docker rm t
#   bash rebuild_gitea_mcp.sh ./gitea-mcp.from-image
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
SNAP="${HERE}/gitea-mcp-1.13.0"
EXPECT="a24df0d1412b48944eec34a2370978e3714fa5b418ff5fa0d2fadd2b9ae301a5"
TMP="$(mktemp -d)"; trap 'rm -rf "${TMP}"' EXIT

python3 "${HERE}/upstream_snapshot.py" verify "${SNAP}"
tar -xzf "${SNAP}/source.tar.gz" -C "${TMP}"
cd "${TMP}/gitea-mcp"
GOTOOLCHAIN=go1.27.3 CGO_ENABLED=0 GOOS=linux GOARCH=amd64 \
  go build -trimpath -ldflags="-s -w -X main.Version=1.13.0" -o "${TMP}/gitea-mcp.rebuilt" .
GOT="$(sha256sum "${TMP}/gitea-mcp.rebuilt" | awk '{print $1}')"
echo "rebuilt  sha256 ${GOT}"
echo "expected sha256 ${EXPECT}"
RC=0
[ "${GOT}" = "${EXPECT}" ] && echo "RESULT rebuild: IDENTICAL to the measured image's binary" \
                         || { echo "RESULT rebuild: DIFFERENT"; RC=1; }
if [ $# -ge 1 ]; then
  IMG="$(sha256sum "$1" | awk '{print $1}')"
  echo "image    sha256 ${IMG}  ($1)"
  [ "${IMG}" = "${GOT}" ] && echo "RESULT image: IDENTICAL to rebuild" || { echo "RESULT image: DIFFERENT"; RC=1; }
fi
exit "${RC}"
