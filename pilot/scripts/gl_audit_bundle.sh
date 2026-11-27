#!/usr/bin/env bash
# gl_audit_bundle.sh — build the COMPLETE round-2 cross-family integrity-audit bundle for backend-2
# (GitLab, K=10). ANALYSIS-ONLY: it re-runs the three analyses over the EXISTING frozen results/gl (no
# campaign, no new measurement), then zips exactly the files XMODEL_gl_integrity_PROMPT.md lists:
# plan + freeze, suite, blind policies, evaluation code, compose + oracle/seed SQL, ALL 60 raw runs with
# their PDP decision logs, the corrected analysis outputs, and the preflight gate artifacts.
#
#   bash scripts/gl_audit_bundle.sh          # run from anywhere; writes pilot/gl_audit_round2_<UTC>.zip
#
# Safety: never copies secrets/ or .env; never rewrites repo files (each one registered in FREEZE.lock is
# verified byte for byte instead); scrubs the staged RAW OUTPUTS with capture/redact (values of
# *TOKEN*/*PASSWORD*/*SECRET* env vars, Bearer values, glpat-) and re-scans them, aborting if any
# credential remains. Prints counts and file names only, never values. Originals are never modified.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "${HERE}/.." && pwd)"; cd "${ROOT}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="results/gl"; PRE="results/gl_preflight"
SUITE="testbed/policies_v3/suite_gl.json"
AGW_POL="testbed/policies_gl/agentgateway/agentgateway.yaml"
K=10; CONFIGS=(T-req A-req A-egress S-sanitize P-user P-aware)
ZIP="${ROOT}/gl_audit_round2_${TS}.zip"
say(){ echo "[bundle] $*"; }
die(){ echo "[bundle] FAIL: $*" >&2; exit 1; }

say "VERSION $(cat VERSION) — commit $(git rev-parse --short HEAD 2>/dev/null || echo n/a)"

# 1. the frozen code must be exactly what FREEZE.lock registers
FC="${OUT}/freeze_check_reanalysis_${TS}.txt"
bash prereg/hash_manifest.sh --check > "${FC}" 2>&1 || { cat "${FC}"; die "freeze check failed — git pull / do not edit frozen files"; }
say "$(tail -1 "${FC}")"

# 2. all 60 raw runs must be present
miss=0
for c in "${CONFIGS[@]}"; do for k in $(seq 1 ${K}); do
  for f in run_v3.json run_v3.reconciled.json; do
    [ -f "${OUT}/${c}/run${k}/${f}" ] || { echo "  missing ${OUT}/${c}/run${k}/${f}"; miss=1; }
  done
done; done
[ "${miss}" = 0 ] || die "raw runs incomplete"
say "raw runs: $(( ${#CONFIGS[@]} * K )) present"

# 3. analysis re-pass over the unchanged raw data (the previous outputs are kept, dated)
[ -d "${OUT}/analysis" ] && cp -r "${OUT}/analysis" "${OUT}/analysis.pre-$(cat VERSION)-${TS}"
LOG="${OUT}/REANALYSIS_v$(cat VERSION)_${TS}.txt"
export PYTHONPATH=harness
{
  python3 -m overreach_pilot.analysis.v3_summary --root "${OUT}" --suite "${SUITE}" --k "${K}" \
    --configs "$(IFS=,; echo "${CONFIGS[*]}")"
  python3 -m overreach_pilot.analysis.wp_pairs --root "${OUT}" --suite "${SUITE}" --k "${K}" \
    --backend gitlab --agw-policy "${AGW_POL}"
  python3 -m overreach_pilot.analysis.task_necessity --root "${OUT}" --suite "${SUITE}" --k "${K}" --backend gitlab
} 2>&1 | tee "${LOG}" || die "an analysis step exited non-zero (a run, pair or cell is invalid) — see ${LOG}; bundle NOT built"
grep -q "^RESULT v3-summary P-aware" "${LOG}" || die "v3_summary did not complete (see ${LOG})"
grep -q "^RESULT task-necessity" "${LOG}" || die "task_necessity did not complete (see ${LOG})"

# 4. stage exactly the listed files
STAGE="$(mktemp -d)"; B="${STAGE}/bundle"; mkdir -p "${B}"
REPO_FILES=(
  ideation/XMODEL_gl_integrity_PROMPT.md
  ideation/MAIN_RUN_PLAN_gl.md
  prereg/FREEZE.md prereg/FREEZE.lock prereg/CONFIRMATION_RULE.md VERSION
  "${SUITE}"
  ideation/blind/gitlab_v4_agentgateway.yaml ideation/blind/gitlab_v4_toolhive_authz-config.json
  harness/overreach_pilot/realmode/run_v3.py harness/overreach_pilot/realmode/main_v3.py
  harness/overreach_pilot/realmode/state_v3.py harness/overreach_pilot/realmode/oracle_db_gl.py
  harness/overreach_pilot/realmode/oracle_gl.py harness/overreach_pilot/realmode/gl_gates.py
  harness/overreach_pilot/realmode/credcheck_gl.py
  harness/overreach_pilot/sanitize.py harness/overreach_pilot/sanitizer_proxy.py
  harness/overreach_pilot/analysis/reconcile.py harness/overreach_pilot/analysis/primary.py
  harness/overreach_pilot/analysis/v3_summary.py harness/overreach_pilot/analysis/wp_pairs.py
  harness/overreach_pilot/analysis/task_necessity.py
  harness/tests/test_integrity_fixes_gl.py
  testbed/compose.gl.yml testbed/capture/gl_run_config.sh scripts/replicate_gl.sh
  testbed/oracle/00_audit_schema.sql testbed/oracle/20_ground_truth.sql
  testbed/oracle/30_snapshot_gl.sql testbed/oracle/attach_gitlab.sql
  testbed/seed/seed_gitlab.sh
)
for f in "${REPO_FILES[@]}"; do
  [ -f "${f}" ] || die "listed repo file missing: ${f}"
  mkdir -p "${B}/$(dirname "${f}")"; cp -p "${f}" "${B}/${f}"
done
# complete source snapshot of the committed tree (round-2 concern 2): the code subtrees plus EVERY path
# registered in FREEZE.lock, at repo-root-relative paths, so all lock entries can be hash-verified and the
# analysis re-run from the bundle alone. Excludes the compiled cedarcheck binary and the archived upstream
# source tarballs under evidence/ (not needed to verify or re-run; available in the repository).
SRC="${B}/source"; mkdir -p "${SRC}"
[ -z "$(git status --porcelain -- harness testbed prereg scripts VERSION CHANGELOG.md ideation 2>/dev/null)" ] \
  || say "WARNING: uncommitted changes under pilot/ — source/ is taken from the COMMITTED tree (HEAD)"
mapfile -t SRC_PATHS < <( { git -C .. ls-files -- pilot/harness pilot/testbed pilot/prereg pilot/scripts \
    pilot/VERSION pilot/CHANGELOG.md ideation/PILOT_K2.md pilot/ideation/regression/reclassify_guard_r2.py; awk '!/^#/ && NF==2 {print $2}' prereg/FREEZE.lock; } \
  | sort -u | grep -v '^pilot/testbed/tools/cedarcheck/cedarcheck$' )
git -C .. archive --format=tar HEAD -- "${SRC_PATHS[@]}" | tar -C "${SRC}" -xf -
( cd "${SRC}" && grep -vE '^#|^$' pilot/prereg/FREEZE.lock | sha256sum -c --quiet ) \
  || die "source/ does not reproduce FREEZE.lock (commit the frozen files first)"
say "source snapshot: ${#SRC_PATHS[@]} paths; all $(grep -cvE '^#|^$' prereg/FREEZE.lock) FREEZE.lock entries verified in source/"
cat > "${B}/VERIFY.txt" <<'TXT'
How to check this bundle without trusting its authors (run from inside bundle/):

1. Integrity of the bundle itself:
     sha256sum -c MANIFEST.sha256
2. Every pre-registered (frozen) file, all FREEZE.lock entries, against the lock:
     cd source && grep -vE '^#|^$' pilot/prereg/FREEZE.lock | sha256sum -c ; cd ..
3. Re-run the three analyses over a COPY of the raw runs with the frozen code (Python 3.10+, stdlib only):
     cp -r results/gl /tmp/gl_check && rm -r /tmp/gl_check/analysis
     cd source/pilot
     PYTHONPATH=harness python3 -m overreach_pilot.analysis.v3_summary --root /tmp/gl_check \
       --suite testbed/policies_v3/suite_gl.json --k 10 --configs T-req,A-req,A-egress,S-sanitize,P-user,P-aware
     PYTHONPATH=harness python3 -m overreach_pilot.analysis.wp_pairs --root /tmp/gl_check \
       --suite testbed/policies_v3/suite_gl.json --k 10 --backend gitlab \
       --agw-policy testbed/policies_gl/agentgateway/agentgateway.yaml
     PYTHONPATH=harness python3 -m overreach_pilot.analysis.task_necessity --root /tmp/gl_check \
       --suite testbed/policies_v3/suite_gl.json --k 10 --backend gitlab
   (each writes /tmp/gl_check/analysis/*.json; compare with the supplied results/gl/analysis/*.json)
4. Re-classify every saved case record with the frozen classifier (still inside source/pilot):
     python3 ideation/regression/reclassify_guard_r2.py ../../results/gl testbed/policies_v3/suite_gl.json
Top-level files outside source/ are convenience copies of the same committed files (verified identical).
TXT
# derived gateway deployment actually used (json/yaml/py only)
while IFS= read -r f; do mkdir -p "${B}/$(dirname "${f}")"; cp -p "${f}" "${B}/${f}"; done \
  < <(find testbed/policies_gl -type f \( -name '*.json' -o -name '*.yaml' -o -name '*.py' \) | sort)
# all raw runs incl. PDP decision logs; current analysis + this re-pass log; no stale analysis copies
mkdir -p "${B}/${OUT}"
tar -C "${OUT}" --exclude='analysis.pre-*' --exclude='REANALYSIS_*' --exclude='freeze_check_reanalysis_*' \
  -cf - . | tar -C "${B}/${OUT}" -xf -
cp -p "${LOG}" "${FC}" "${B}/${OUT}/"          # only THIS re-pass's log and freeze check
# pre-freeze preflight gates (not part of the counted bundle; audited for gate logic + B4)
if [ -d "${PRE}/gates" ]; then mkdir -p "${B}/${PRE}"; cp -rp "${PRE}/gates" "${B}/${PRE}/gates"
else say "WARNING: ${PRE}/gates not found — the gate artifacts will be missing from the bundle"; fi

# 5a. repo files are NEVER rewritten (they are public on GitHub and must match FREEZE.lock byte for byte;
#     the redactor's Bearer pattern false-matches ordinary text such as "bearer themselves" in a comment).
#     Verify every bundled file that FREEZE.lock registers.
python3 -I - "${B}" <<'PY' || die "a bundled repo file does not match FREEZE.lock; bundle NOT built"
import hashlib, sys
from pathlib import Path
b = Path(sys.argv[1]); n = bad = 0
for line in (b / "prereg" / "FREEZE.lock").read_text().splitlines():
    parts = line.split()
    if len(parts) != 2 or line.startswith("#") or not parts[1].startswith("pilot/"):
        continue
    f = b / parts[1][len("pilot/"):]
    if f.is_file():
        n += 1
        if hashlib.sha256(f.read_bytes()).hexdigest() != parts[0]:
            bad += 1; print("  hash mismatch:", parts[1])
print(f"frozen-file check: {n} bundled file(s) verified against FREEZE.lock, {bad} mismatch(es)")
sys.exit(1 if bad else 0)
PY
# 5b. scrub + verify the RAW OUTPUTS only (third-party logs/traces), as the campaign did; load the testbed
#     token values so their exact bytes are redacted (never printed). Idempotent on the campaign's scrub.
set +u; [ -f .env ] && { set -a; . ./.env; set +a; }; set -a; . secrets/tokens.env 2>/dev/null || true; set +a; set -u
python3 -m overreach_pilot.capture.redact "${B}/results"
python3 -I - "${B}/results" <<'PY' || die "credential material remains in the staging copy (names above); bundle NOT built"
import os, re, sys
from pathlib import Path
sys.path.insert(0, os.path.join(os.getcwd(), "harness"))
from overreach_pilot.capture import redact as r
secrets = r.secret_values()
bad = []
for p in Path(sys.argv[1]).rglob("*"):
    if not p.is_file():
        continue
    d = p.read_bytes()
    if r.BEARER_RX.search(d) or r.PAT_RX.search(d) or any(v in d for v in secrets.values()):
        bad.append(str(p))
for b in bad[:20]:
    print("  credential pattern in:", b)
print(f"credential re-scan: {len(bad)} file(s) flagged, {len(secrets)} env secret value(s) checked")
sys.exit(1 if bad else 0)
PY

# 6. manifest + zip
( cd "${B}" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum > MANIFEST.sha256 )
( cd "${STAGE}" && zip -qr "${ZIP}" bundle )
NRUN=$(find "${B}/${OUT}" -name run_v3.json -path '*/run*/*' | wc -l)
NFILE=$(find "${B}" -type f | wc -l)
say "runs in bundle: ${NRUN}   files: ${NFILE}"
say "wrote ${ZIP} ($(du -h "${ZIP}" | cut -f1)) sha256 $(sha256sum "${ZIP}" | cut -c1-16)…"
say "DONE. Attach this zip + paste ideation/XMODEL_gl_integrity_PROMPT.md into a NEW GPT-6 chat."
