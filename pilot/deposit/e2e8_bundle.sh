#!/usr/bin/env bash
# e2e8_bundle.sh — collect the raw-record bundles of E2 to E8 for the Zenodo deposit of artifact version 0.10.0.
# Run on vm-c, where the operator scripts wrote them. It never changes a bundle: each is copied byte for byte under its
# deposit name, so its SHA-256 stays the one the repository recorded when the results were committed.
#
#   cd ~/overreach && git pull && cd pilot && bash deposit/e2e8_bundle.sh 2>&1 | tee ~/e2e8_bundle.log
#
# Writes pilot/zenodo_e2e8_<UTC>/: the eight zips, EXTRA.sha256 (input of release_v0100.sh) and E2E8_PROVENANCE.txt.
# Checks, and stops with FAIL otherwise:
#   * the SHA-256 of each bundle equals the value recorded in the repository (E2, E3, E4, E5, E7: PROVENANCE files and
#     08_G10_RESULTS.md; E6: the digest of the bundle's own SHA256SUMS recorded in g7_results/runs.json); E8's two
#     bundles have no recorded hash: each is the only bundle of its kind and was returned before the commit of its
#     results (4e672d1, 6b52de5); their hashes are recorded now and labelled so;
#   * each bundle's internal SHA256SUMS (where it has one) verifies;
#   * secret scan of every unpacked bundle (nested archives unpacked too): every testbed secret value and credential
#     pattern of scripts/secret_scan.py, and the values of the LLM API keys in ~/.secrets. Prints file names and the
#     source label of a finding only, never a value.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "${HERE}/.." && pwd)"; cd "${ROOT}"
V=0.10.0; TS="$(date -u +%Y%m%dT%H%M%SZ)"; OUT="${ROOT}/zenodo_e2e8_${TS}"
say(){ echo "[e2e8] $*"; }
die(){ echo "[e2e8] FAIL: $*" >&2; exit 1; }
reg(){ grep -hoE "^[0-9a-f]{64}  (\./)?(.*/)?$1\$" "$2" 2>/dev/null | head -1 | cut -c1-64; }
say "commit $(git rev-parse --short HEAD); output ${OUT}"

# deposit name | source path | registration (how the expected SHA-256 is obtained)
G7DIGEST="$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["bundle_sha256sums"])' ideation/g7_results/runs.json)"
ROWS=(
  "overreach-data-e2-exp2-k10-${V}.zip|results/exp2_bundle_20261123T140346Z.zip|$(reg exp2_bundle_20261123T140346Z.zip ideation/exp2_results/PROVENANCE.sha256)|ideation/exp2_results/PROVENANCE.sha256"
  "overreach-data-e3-agents-${V}.zip|${HOME}/exp3_bundle_20261124T062740Z.zip|$(reg exp3_bundle_20261124T062740Z.zip ideation/exp3_results/PROVENANCE.sha256)|ideation/exp3_results/PROVENANCE.sha256"
  "overreach-data-e4-g3-${V}.zip|results/g3_bundle_20261125T082310Z.zip|$(reg g3_bundle_20261125T082310Z.zip ideation/g3g4_results/PROVENANCE.sha256)|ideation/g3g4_results/PROVENANCE.sha256"
  "overreach-data-e5-g4-${V}.zip|results/g4_bundle_20261125T082315Z.zip|$(reg g4_bundle_20261125T082315Z.zip ideation/g3g4_results/PROVENANCE.sha256)|ideation/g3g4_results/PROVENANCE.sha256"
  "overreach-data-e6-g7-${V}.zip|G7|sums:${G7DIGEST}|ideation/g7_results/runs.json bundle_sha256sums"
  "overreach-data-e7-g10-${V}.zip|results/g10_bundle_20261126T145650Z.zip|prefix:$(grep -oE 'g10_bundle_20261126T145650Z.zip` \(sha256 [0-9a-f]{16}' ideation/08_G10_RESULTS.md | grep -oE '[0-9a-f]{16}$')|ideation/08_G10_RESULTS.md (first 16 hex digits recorded)"
  "overreach-data-e8-g11-${V}.zip|${HOME}/g11_bundle_20261126T135003Z.zip|unregistered|recorded at deposit (only g11 bundle; returned before results commit 4e672d1)"
  "overreach-data-e8-g11-typefix-${V}.zip|${HOME}/g11_typefix_bundle_20261126T151526Z.zip|unregistered|recorded at deposit (only typefix bundle; returned before results commit 6b52de5)"
)
mkdir -p "${OUT}"; T="$(mktemp -d)"; trap 'rm -rf "${T}"' EXIT
: > "${OUT}/EXTRA.sha256"
{ echo "# E2-E8 raw-record bundles in Zenodo version ${V}: deposit name, original bundle, SHA-256, registration"; } > "${OUT}/E2E8_PROVENANCE.txt"

inner_sums_digest(){  # sha256 of the bundle's own top-level SHA256SUMS
  python3 -I - "$1" <<'PY'
import hashlib, sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
names = [n for n in z.namelist() if n.rstrip("/").count("/") <= 1 and n.endswith("SHA256SUMS")]
print(hashlib.sha256(z.read(names[0])).hexdigest() if len(names) == 1 else "none")
PY
}

for row in "${ROWS[@]}"; do
  IFS='|' read -r name src want how <<<"${row}"
  if [ "${src}" = "G7" ]; then                    # E6: pick the g7 bundle whose own SHA256SUMS has the recorded digest
    src=""; for z in "${HOME}"/g7_bundle_*.zip; do
      [ -z "${src}" ] && [ "$(inner_sums_digest "$z")" = "${want#sums:}" ] && src="$z"   # earliest match (equal SHA256SUMS = equal files)
    done
    [ -n "${src}" ] || die "E6: no g7 bundle's SHA256SUMS has the digest recorded in runs.json"
  fi
  [ -f "${src}" ] || die "${name}: missing ${src}"
  got="$(sha256sum "${src}" | cut -c1-64)"
  case "${want}" in
    unregistered) ;;
    sums:*) ;;                                       # checked above through the inner SHA256SUMS
    prefix:) die "${name}: no recorded SHA-256 prefix found (${how})" ;;
    prefix:*) [ "${got:0:16}" = "${want#prefix:}" ] || die "${name}: sha256 ${got:0:16} differs from the recorded prefix ${want#prefix:}" ;;
    "") die "${name}: no recorded SHA-256 found (${how})" ;;
    *) [ "${got}" = "${want}" ] || die "${name}: ${src##*/} sha256 ${got:0:12}… differs from the recorded ${want:0:12}…" ;;
  esac
  # unpack (nested archives too) and verify the internal SHA256SUMS
  D="${T}/${name%.zip}"; mkdir -p "${D}"; unzip -q "${src}" -d "${D}"
  sums="$(find "${D}" -maxdepth 2 -name SHA256SUMS | head -1)"; inner="none"
  if [ -n "${sums}" ]; then
    ( cd "$(dirname "${sums}")" && sha256sum -c --quiet SHA256SUMS >/dev/null 2>&1 ) && inner="verifies" || die "${name}: its internal SHA256SUMS does not verify"
  fi
  python3 -I - "${D}" <<'PY' || die "nested archive could not be unpacked"
import sys, tarfile, zipfile
from pathlib import Path
root = Path(sys.argv[1])
for _ in range(3):
    arcs = [p for p in root.rglob("*") if p.is_file() and p.name.lower().endswith((".zip", ".tar", ".tar.gz", ".tgz"))]
    if not arcs:
        break
    for a in arcs:
        dest = a.with_name(a.name + ".unpacked"); dest.mkdir()
        if a.name.lower().endswith(".zip"):
            zipfile.ZipFile(a).extractall(dest)
        else:
            t = tarfile.open(a)
            try:
                t.extractall(dest, filter="data")
            except TypeError:                         # Python without extraction filters
                t.extractall(dest)
        a.unlink()
PY
  # secret scan: testbed values and patterns (secret_scan.py), then the LLM API key values
  python3 scripts/secret_scan.py scan "${D}" > "${T}/scan.txt" 2>&1 || { sed 's/^/    /' "${T}/scan.txt"; die "${name}: secret scan"; }
  python3 -I - "${D}" <<'PY' || die "${name}: an LLM API key value was found"
import sys
from pathlib import Path
keys = [(Path.home() / ".secrets" / n) for n in ("anthropic_key", "gemini_key", "openai_key")]
keys = [k.read_text().strip() for k in keys if k.exists()]
keys = [k.encode() for k in keys if len(k) >= 12]
bad = [str(p) for p in Path(sys.argv[1]).rglob("*") if p.is_file() and any(k in p.read_bytes() for k in keys)]
if bad:
    print("LLM key value found in:", [b.split("/", 3)[-1] for b in bad[:5]]); sys.exit(1)
PY
  cp "${src}" "${OUT}/${name}"
  echo "${got}  ${name}" >> "${OUT}/EXTRA.sha256"
  echo "${name}  <-  ${src##*/}  ${got}  [${how}]  internal SHA256SUMS: ${inner}" >> "${OUT}/E2E8_PROVENANCE.txt"
  say "${name}: ${src##*/}, sha256 ${got:0:16}…, $( [ "${want}" = unregistered ] && echo 'no recorded hash (recorded now)' || echo 'matches the recorded value'); $(tail -1 "${T}/scan.txt"); internal SHA256SUMS ${inner}"
  rm -rf "${D}"
done
( cd "${OUT}" && sha256sum -c --quiet EXTRA.sha256 ) || die "EXTRA.sha256"
say "DONE: $(grep -c . "${OUT}/EXTRA.sha256") bundles in ${OUT} ($(du -sh "${OUT}" | cut -f1)); send the folder back (scp)"
