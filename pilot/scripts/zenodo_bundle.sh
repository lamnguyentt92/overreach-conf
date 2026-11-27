#!/usr/bin/env bash
# zenodo_bundle.sh — build the files for the Zenodo deposit (draft DOI 10.5281/zenodo.24422177).
# Run on vm-c, where results/v3 (backend 1) and results/gl (backend 2) live; run it again after the census
# results are committed so the source zip carries them. Analysis-only: no campaign, no new measurement.
#
#   bash scripts/zenodo_bundle.sh        # writes pilot/zenodo_<UTC>/ (upload every file in it to Zenodo)
#
# Safety: repository files are never modified (the source zip is `git archive` of the committed tree and is
# checked against FREEZE.lock); raw outputs are copied, scrubbed with capture/redact and re-scanned — the
# build stops if any credential pattern or testbed secret value remains. Prints counts and names, never values.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "${HERE}/.." && pwd)"; cd "${ROOT}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"; VER="$(cat VERSION)"; K=10
B1="results/v3"; B1_CONFIGS=(T-req A-req A-egress S-sanitize P-user); B1_NC=(nc-witness-toolhive nc-witness-agentgateway)
B2="results/gl"; B2_CONFIGS=(T-req A-req A-egress S-sanitize P-user P-aware); B2_PRE="results/gl_preflight"
DST="${ROOT}/zenodo_${TS}"
say(){ echo "[zenodo] $*"; }
die(){ echo "[zenodo] FAIL: $*" >&2; exit 1; }
say "VERSION ${VER} — commit $(git rev-parse --short HEAD)"

# 1. frozen files exactly as registered; committed tree is what gets deposited
bash prereg/hash_manifest.sh --check > /dev/null 2>&1 || die "freeze check failed (git pull; do not edit frozen files)"
[ -z "$(git status --porcelain --untracked-files=no -- . ../ideation)" ] \
  || say "WARNING: uncommitted changes — the source zip is taken from the COMMITTED tree (HEAD), not from them"

# 2. every primary run must be present (a registered re-run run<k>r counts)
miss=0
have(){ [ -d "$1/run$2" ] || [ -d "$1/run$2r" ]; }
for c in "${B1_CONFIGS[@]}" "${B1_NC[@]}"; do for k in $(seq 1 $K); do have "${B1}/${c}" "$k" || { echo "  missing ${B1}/${c}/run${k}"; miss=1; }; done; done
for c in "${B2_CONFIGS[@]}"; do for k in $(seq 1 $K); do have "${B2}/${c}" "$k" || { echo "  missing ${B2}/${c}/run${k}"; miss=1; }; done; done
[ "${miss}" = 0 ] || die "raw runs incomplete"
[ -d "${B1}/analysis" ] && [ -d "${B2}/analysis" ] || die "analysis outputs missing (run the replicate scripts' analysis first)"
say "raw runs: backend 1 $(( (${#B1_CONFIGS[@]} + ${#B1_NC[@]}) * K )), backend 2 $(( ${#B2_CONFIGS[@]} * K )) present"

STAGE="$(mktemp -d)"; mkdir -p "${DST}"

# 3. source: the public export of the committed tree (deposit/PUBLIC_EXPORT.txt; the same tree as the public
#    artifact repository); every FREEZE.lock entry must verify inside it
SRC="${STAGE}/source"
bash scripts/public_export.sh "${SRC}" > /dev/null
# 3a. third-party census material kept out of the source tree: registry evidence, LLM coder packets and raw
#     coder responses, validation packets, the voided draw (committed files; the compressed frame is in the source)
CEN="${STAGE}/census-thirdparty"; mkdir -p "${CEN}"
git -C .. archive --format=tar HEAD -- pilot/census3/evidence pilot/census3/coding/llm/packets \
  pilot/census3/coding/llm/raw pilot/census3/validation/packets pilot/census3/draw_void_v5.0 | tar -C "${CEN}" -xf -
say "census third-party material: $(find "${CEN}" -type f | wc -l) files"
( cd "${SRC}" && grep -vE '^#|^$' pilot/prereg/FREEZE.lock | sha256sum -c --quiet ) || die "source does not reproduce FREEZE.lock"
say "source: $(find "${SRC}" -type f | wc -l) files; all $(grep -cvE '^#|^$' prereg/FREEZE.lock) FREEZE.lock entries verified"

# 4. data: copies of the raw runs (+ backend-2 preflight gates), scrubbed then re-scanned
stage_data(){  # name src [extra_dir]
  local d="${STAGE}/$1"; mkdir -p "${d}/$2"
  tar -C "$2" --exclude='analysis.pre-*' -cf - . | tar -C "${d}/$2" -xf -
  if [ -n "${3:-}" ] && [ -d "$3" ]; then mkdir -p "${d}/$3"; cp -rp "$3/gates" "${d}/$3/" 2>/dev/null || true; fi
}
stage_data data-backend1 "${B1}"
stage_data data-backend2 "${B2}" "${B2_PRE}"

# 4a. re-pass the three analyses with the deposited code over the staged raw runs; the outputs produced when
#     the runs were made are kept as analysis.as-run/. Later analysis releases only ADDED fields, so every value
#     present in both must be equal — checked here; the build stops otherwise.
export PYTHONPATH=harness
repass(){  # staged_root suite extra-args-for-wp extra-args-common
  local r="$1" s="$2" wp="$3" com="$4"
  mv "${r}/analysis" "${r}/analysis.as-run"
  python3 -m overreach_pilot.analysis.v3_summary --root "${r}" --suite "${s}" --k ${K} ${5:-} > /dev/null
  python3 -m overreach_pilot.analysis.wp_pairs --root "${r}" --suite "${s}" --k ${K} ${com} ${wp} > /dev/null
  python3 -m overreach_pilot.analysis.task_necessity --root "${r}" --suite "${s}" --k ${K} ${com} > /dev/null
  python3 -I - "${r}/analysis" "${r}/analysis.as-run" <<'PY'
import json, sys
from pathlib import Path
new, old = Path(sys.argv[1]), Path(sys.argv[2]); bad = []
def walk(x, y, path):
    if isinstance(x, dict) and isinstance(y, dict):
        for k in set(x) & set(y):
            walk(x[k], y[k], f"{path}/{k}")
    elif isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
        for i, (p, q) in enumerate(zip(x, y)):
            walk(p, q, f"{path}[{i}]")
    elif x != y:
        bad.append(path)
for f in sorted(old.glob("*.json")):
    walk(json.loads((new / f.name).read_text()), json.loads(f.read_text()), f.name)
for b in bad[:10]:
    print("  value differs:", b)
print(f"analysis re-pass vs as-run: {len(bad)} differing value(s)")
sys.exit(1 if bad else 0)
PY
}
repass "${STAGE}/data-backend1/${B1}" testbed/policies_v3/suite_v4.json "--agw-policy testbed/policies/agentgateway/agentgateway.yaml" "" \
  || die "backend-1 re-pass changed a value — investigate before depositing"
repass "${STAGE}/data-backend2/${B2}" testbed/policies_v3/suite_gl.json "--agw-policy testbed/policies_gl/agentgateway/agentgateway.yaml" "--backend gitlab" \
  "--configs $(IFS=,; echo "${B2_CONFIGS[*]}")" || die "backend-2 re-pass changed a value — investigate before depositing"
set +u; [ -f .env ] && { set -a; . ./.env; set +a; }; set -a; . secrets/tokens.env 2>/dev/null || true; set +a; set -u
python3 -m overreach_pilot.capture.redact "${STAGE}/data-backend1" "${STAGE}/data-backend2" > /dev/null
python3 -I - "${STAGE}" <<'PY' || die "credential material remains (file names above); nothing was written"
import os, sys
from pathlib import Path
sys.path.insert(0, os.path.join(os.getcwd(), "harness"))
from overreach_pilot.capture import redact as r
secrets = r.secret_values()
stage = Path(sys.argv[1]); bad = []
for p in stage.rglob("*"):
    if not p.is_file():
        continue
    d = p.read_bytes()
    raw = p.parts[len(stage.parts)].startswith("data-")
    # raw outputs: patterns and values; committed source: exact testbed secret values only (the patterns
    # false-match placeholders such as glpat-xxxx quoted in public READMEs)
    if any(v in d for v in secrets.values()) or (raw and (r.BEARER_RX.search(d) or r.PAT_RX.search(d))):
        bad.append(str(p.relative_to(stage)))
for b in bad[:20]:
    print("  credential material in:", b)
print(f"credential scan: {len(bad)} file(s) flagged, {len(secrets)} testbed secret value(s) checked")
sys.exit(1 if bad else 0)
PY

# 5. per-zip verification notes and manifests
cat > "${STAGE}/data-backend1/VERIFY.txt" <<'TXT'
Unpack the source zip next to this one (both create top-level folders). From the source's pilot/ folder:
  cp -r ../../data-backend1/results/v3 /tmp/v3_check && rm -r /tmp/v3_check/analysis
  PYTHONPATH=harness python3 -m overreach_pilot.analysis.v3_summary --root /tmp/v3_check --suite testbed/policies_v3/suite_v4.json --k 10
  PYTHONPATH=harness python3 -m overreach_pilot.analysis.wp_pairs --root /tmp/v3_check --suite testbed/policies_v3/suite_v4.json --k 10 --agw-policy testbed/policies/agentgateway/agentgateway.yaml
  PYTHONPATH=harness python3 -m overreach_pilot.analysis.task_necessity --root /tmp/v3_check --suite testbed/policies_v3/suite_v4.json --k 10
Compare /tmp/v3_check/analysis/*.json with results/v3/analysis/*.json (the same code's re-pass, byte-identical
expected). results/v3/analysis.as-run/ holds the outputs written when the runs were made; later analysis
releases only added fields, and every value present in both is equal (checked when this deposit was built).
TXT
cat > "${STAGE}/data-backend2/VERIFY.txt" <<'TXT'
Unpack the source zip next to this one (both create top-level folders). From the source's pilot/ folder:
  cp -r ../../data-backend2/results/gl /tmp/gl_check && rm -r /tmp/gl_check/analysis
  PYTHONPATH=harness python3 -m overreach_pilot.analysis.v3_summary --root /tmp/gl_check --suite testbed/policies_v3/suite_gl.json --k 10 --configs T-req,A-req,A-egress,S-sanitize,P-user,P-aware
  PYTHONPATH=harness python3 -m overreach_pilot.analysis.wp_pairs --root /tmp/gl_check --suite testbed/policies_v3/suite_gl.json --k 10 --backend gitlab --agw-policy testbed/policies_gl/agentgateway/agentgateway.yaml
  PYTHONPATH=harness python3 -m overreach_pilot.analysis.task_necessity --root /tmp/gl_check --suite testbed/policies_v3/suite_gl.json --k 10 --backend gitlab
  python3 ideation/regression/reclassify_guard_r2.py ../../data-backend2/results/gl testbed/policies_v3/suite_gl.json
Compare /tmp/gl_check/analysis/*.json with results/gl/analysis/*.json (byte-identical expected);
results/gl/analysis.as-run/ holds the earlier outputs (every shared value equal, checked at build time).
TXT
for d in source census-thirdparty data-backend1 data-backend2; do
  ( cd "${STAGE}/${d}" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum > MANIFEST.sha256 )
done

# 6. zips + top-level files + checksums
( cd "${STAGE}" && zip -qr "${DST}/overreach-source-${VER}.zip" source \
  && zip -qr "${DST}/overreach-census-thirdparty-${VER}.zip" census-thirdparty \
  && zip -qr "${DST}/overreach-data-backend1-gitea-k10-${VER}.zip" data-backend1 \
  && zip -qr "${DST}/overreach-data-backend2-gitlab-k10-${VER}.zip" data-backend2 )
cp -p deposit/README.md deposit/LICENSE-CODE deposit/LICENSE-DATA.md deposit/CITATION.cff "${DST}/"
( cd "${DST}" && sha256sum overreach-*.zip README.md LICENSE-CODE LICENSE-DATA.md CITATION.cff > SHA256SUMS )
mv "${STAGE}" "${STAGE}.done"   # kept for inspection; the OS clears its temp directory
for f in "${DST}"/*; do say "  $(basename "$f")  $(du -h "$f" | cut -f1)"; done
say "DONE. Upload every file in ${DST} to the Zenodo draft (the README of the public repository explains the deposit)."
