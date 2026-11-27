#!/usr/bin/env bash
# public_export.sh — write the public artifact tree (committed files only) selected by deposit/PUBLIC_EXPORT.txt.
#
#   bash pilot/scripts/public_export.sh OUT_DIR     # OUT_DIR must not exist; prints counts, never file contents
#
# The tree keeps the repository's own paths (pilot/...), so scripts, tests and FREEZE.lock paths stay valid.
# It is taken from the committed tree (git archive HEAD); uncommitted files are never exported.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "${HERE}/../.." && pwd)"
OUT="${1:?usage: public_export.sh OUT_DIR}"
[ -e "${OUT}" ] && { echo "[export] FAIL: ${OUT} exists" >&2; exit 1; }
RULES="${REPO}/pilot/deposit/PUBLIC_EXPORT.txt"
specs=()
while IFS= read -r line; do
  case "${line}" in
    "+ "*) specs+=(":(glob)${line#+ }") ;;
    "- "*) specs+=(":(glob,exclude)${line#- }") ;;
  esac
done < "${RULES}"
# directory rules must match everything below them
fixed=()
for s in "${specs[@]}"; do
  p="${s#*)}"; m="${s%%)*})"
  if git -C "${REPO}" ls-tree -d --name-only HEAD -- "${p}" | grep -qx "${p}"; then fixed+=("${m}${p}/**"); else fixed+=("${s}"); fi
done
mkdir -p "${OUT}"
git -C "${REPO}" archive --format=tar HEAD -- "${fixed[@]}" | tar -C "${OUT}" -xf -
echo "[export] $(find "${OUT}" -type f | wc -l) files, $(du -sh "${OUT}" | cut -f1), commit $(git -C "${REPO}" rev-parse --short HEAD)"
