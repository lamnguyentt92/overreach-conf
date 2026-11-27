#!/usr/bin/env bash
# install_thv.sh — install the ToolHive CLI (thv) from the official GitHub release,
# verifying the sha256 against the release checksums file. Idempotent.
#
# Usage: testbed/capture/install_thv.sh [VERSION]   (default 0.66.0)
# Installs to /usr/local/bin/thv.
set -eu
VER="${1:-0.66.0}"
OS=linux
ARCH="$(uname -m)"; case "${ARCH}" in x86_64) ARCH=amd64;; aarch64|arm64) ARCH=arm64;; esac
BASE="https://github.com/stacklok/toolhive/releases/download/v${VER}"
TARBALL="toolhive_${VER}_${OS}_${ARCH}.tar.gz"
TMP="$(mktemp -d)"; trap 'rm -rf "${TMP}"' EXIT
cd "${TMP}"

if command -v thv >/dev/null 2>&1 && thv version 2>/dev/null | grep -q "v${VER}"; then
  echo "thv v${VER} already installed: $(command -v thv)"; exit 0
fi

echo "downloading ${TARBALL}"
curl -fsSL -o "${TARBALL}" "${BASE}/${TARBALL}"
curl -fsSL -o checksums.txt "${BASE}/toolhive_${VER}_checksums.txt"

echo "verifying sha256"
exp="$(grep "  ${TARBALL}\$" checksums.txt | awk '{print $1}')"
got="$(sha256sum "${TARBALL}" | awk '{print $1}')"
if [ -z "${exp}" ] || [ "${exp}" != "${got}" ]; then
  echo "CHECKSUM FAIL for ${TARBALL}: expected '${exp}', got '${got}'"; exit 1
fi
echo "sha256 ok: ${got}"

tar -xzf "${TARBALL}"
install -m 0755 thv /usr/local/bin/thv 2>/dev/null || sudo install -m 0755 thv /usr/local/bin/thv
echo "installed: $(thv version 2>&1 | head -1) -> $(command -v thv)"
