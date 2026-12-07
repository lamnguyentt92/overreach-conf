#!/usr/bin/env bash
# release_v0110.sh — build and check the Zenodo files of artifact version 0.11.0 (no upload, no push, no tag).
#
#   bash pilot/deposit/release_v0110.sh CONF_DIR DATA_DIR OUT_DIR
#     CONF_DIR  a clone of github.com/lamnguyentt92/overreach-conf whose HEAD is tag v0.11.0
#     DATA_DIR  holds the data zips of this version, named as in pilot/deposit/README.md
#     OUT_DIR   must not exist; receives every file to upload to Zenodo, with SHA256SUMS
#
# Stops (FAIL) if a placeholder is left, a freeze manifest does not verify, the tag is missing or not HEAD, a data zip's
# SHA-256 differs from the value committed in the repository, or a zip holds a credential-shaped string other than the
# synthetic test fixture. Prints names, counts and hashes only.
set -euo pipefail
CONF="$(cd "${1:?CONF_DIR}" && pwd)"; DATA="$(cd "${2:?DATA_DIR}" && pwd)"; OUT="${3:?OUT_DIR}"
HERE="$(cd "$(dirname "$0")" && pwd)"; V=0.11.0
say(){ echo "[release ${V}] $*"; }
die(){ echo "[release ${V}] FAIL: $*" >&2; exit 1; }
[ -e "${OUT}" ] && die "${OUT} exists"

# 1. no placeholder left in the repository's README/CITATION or in the deposit README
for f in "${CONF}/README.md" "${CONF}/CITATION.cff" "${HERE}/README.md"; do
  if grep -nE '\[(ZENODO-|WPD-TEST-COUNT|E2-E8)' "$f"; then die "placeholder left in $f"; fi
done
say "no placeholder left"

# 2. the tag is HEAD and the tree is clean
git -C "${CONF}" rev-parse -q --verify "refs/tags/v${V}" >/dev/null || die "tag v${V} missing"
[ "$(git -C "${CONF}" rev-parse "v${V}^{commit}")" = "$(git -C "${CONF}" rev-parse HEAD)" ] || die "tag v${V} is not HEAD"
[ -z "$(git -C "${CONF}" status --porcelain --untracked-files=no)" ] || die "uncommitted changes in ${CONF}"
say "tag v${V} = HEAD $(git -C "${CONF}" rev-parse --short HEAD)"

# 3. every freeze manifest verifies in the tagged tree
( cd "${CONF}/pilot" && bash prereg/hash_manifest.sh --check >/dev/null ) || die "pilot FREEZE.lock"
( cd "${CONF}/pilot/ideation" && for g in G3 G4 G7 G10 G11; do sha256sum -c --quiet "${g}_FREEZE.sha256" >/dev/null || exit 1; done ) || die "G-plan freezes"
for m in WPC_STUGA WPC_NC WPD_D4 WPD_D5 WPD_D7 WPD_D7B WPD_D8; do
  ( cd "${CONF}" && grep -vE '^#|^$' "journal/prereg/${m}_FREEZE.sha256" | sha256sum -c --quiet >/dev/null ) || die "journal ${m}"
done
say "freeze manifests: pilot, G3-G11, E9-E14 verified"

# 4. data zips: registered SHA-256 values committed in the repository
want(){ grep -hoE '^[0-9a-f]{64}' "$1" | head -1; }
declare -A REG=(
  [overreach-data-e14-gitlab-rewrite-k10-${V}.zip]="$(grep 'counted.zip$' "${CONF}/journal/REPORT/wpd_d8_k10/BUNDLE.sha256" | grep -v gitea | cut -c1-64)"
  [overreach-data-e14-gitea-rewrite-k10-${V}.zip]="$(grep 'gitea_.*counted.zip$' "${CONF}/journal/REPORT/wpd_d8_k10/BUNDLE.sha256" | cut -c1-64)"
  [overreach-data-e14-late-write-check-gitlab-${V}.zip]="$(grep 'late_gitlab' "${CONF}/journal/REPORT/wpd_d8_k10/BUNDLE.sha256" | cut -c1-64)"
  [overreach-data-e14-late-write-check-gitea-${V}.zip]="$(grep 'late_gitea' "${CONF}/journal/REPORT/wpd_d8_k10/BUNDLE.sha256" | cut -c1-64)"
  [overreach-data-e14-pilot-probe-r5-${V}.zip]="$(want "${CONF}/journal/REPORT/wpd_d8_probe/BUNDLE_r5.sha256")"
  [overreach-data-e14-pilot-probe-r6-${V}.zip]="$(want "${CONF}/journal/REPORT/wpd_d8_probe/BUNDLE_r6.sha256")"
)
mkdir -p "${OUT}"
for z in "${!REG[@]}"; do
  [ -f "${DATA}/${z}" ] || die "missing ${z}"
  got="$(sha256sum "${DATA}/${z}" | cut -c1-64)"
  [ "${got}" = "${REG[$z]}" ] || die "${z}: sha256 ${got:0:12}… differs from the registered ${REG[$z]:0:12}…"
  cp "${DATA}/${z}" "${OUT}/"
done
# further data zips of this version (for example E2-E8), listed in DATA_DIR/EXTRA.sha256 ("<sha256>  <file>")
if [ -f "${DATA}/EXTRA.sha256" ]; then
  ( cd "${DATA}" && sha256sum -c --quiet EXTRA.sha256 ) || die "EXTRA.sha256"
  awk '{print $2}' "${DATA}/EXTRA.sha256" | while read -r z; do cp "${DATA}/${z}" "${OUT}/"; done
fi
say "data zips: $(ls "${OUT}"/*.zip | wc -l) copied, registered SHA-256 values match"

# 5. source archive of the tag, licences, citation, deposit README
git -C "${CONF}" archive --format=zip --prefix="overreach-conf-${V}/" -o "${OUT}/overreach-source-${V}.zip" "v${V}"
cp "${CONF}/LICENSE" "${OUT}/LICENSE-CODE"; cp "${CONF}/LICENSE-DATA.md" "${CONF}/CITATION.cff" "${OUT}/"
cp "${HERE}/README.md" "${OUT}/README.md"

# 6. credential scan of every zip (the synthetic fixture glpat-FAKE... is allowed; the source zip's test folders are skipped)
T="$(mktemp -d)"; trap 'rm -rf "${T}"' EXIT; bad=0
for z in "${OUT}"/*.zip; do
  rm -rf "${T:?}"/*; unzip -q "$z" -d "${T}"
  # the source tree's test folders hold synthetic token fixtures by design (for example glpat-OWNEROWN...): not scanned
  ex=(); case "${z##*/}" in overreach-source-*) ex=(--exclude-dir=tests --exclude='wpd_testlib.py' --exclude='wpd_stub_runner*.py') ;; esac
  n=$(grep -rIhoE "${ex[@]}" 'glpat-[A-Za-z0-9_-]{10,}|gl(oas|ptt|dt|rt)-[A-Za-z0-9_-]{10,}|Bearer [A-Za-z0-9._-]{20,}|sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{20,}|PRIVATE-TOKEN: *[A-Za-z0-9_-]{12,}' "${T}" \
      | grep -vc '^glpat-FAKE' || true)
  [ "${n}" = 0 ] || { echo "  ${z##*/}: ${n} credential-shaped string(s)"; bad=1; }
done
[ "${bad}" = 0 ] || die "credential scan"
say "credential scan: 0 credential-shaped strings (the synthetic glpat-FAKE fixture excepted)"

( cd "${OUT}" && sha256sum -- *.zip README.md LICENSE-CODE LICENSE-DATA.md CITATION.cff > SHA256SUMS )
say "DONE: $(ls "${OUT}" | wc -l) files in ${OUT}; upload every file; the files of 0.7.0, 0.8.0 and 0.10.0 are carried over"
