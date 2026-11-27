#!/usr/bin/env bash
# replicate_k10.sh — prereg §14 stability: run each COUNTED family K=10 times and
# aggregate the per-run verdict counts, to confirm the registered 10/10 stability.
#
# Counted families:
#   gitea     : witness-toolhive, witness-agentgateway  (P) must be candidate_p each run
#               witness-source                          (P) must DISAPPEAR each run
#   nextcloud : nc-witness-toolhive, nc-witness-agentgateway  (P)-negative: 0 candidate_p
#
# Seeds gitea + nextcloud ONCE, then loops. Each run goes to results/k10/<mode>/run<i>/;
# an aggregate lands in results/k10/K10_SUMMARY.txt plus per-mode <mode>.cpsets (the
# candidate_p set per run, for the stability count). Benign; frozen inputs; VERSION pinned.
#
# Usage (on vm-c):  bash scripts/replicate_k10.sh      (override count with K=<n>)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
cd "${ROOT}"
K="${K:-10}"
OUT="${ROOT}/results/k10"; mkdir -p "${OUT}"
SUMMARY="${OUT}/K10_SUMMARY.txt"; : > "${SUMMARY}"
GITEA_MODES="witness-toolhive witness-agentgateway witness-source"
NC_MODES="nc-witness-toolhive nc-witness-agentgateway"

log(){ echo "$*" | tee -a "${SUMMARY}"; }

log "# OverReach K2' pilot — k=${K} replication ($(date -u +%FT%TZ))"
log "# gitea counted    : ${GITEA_MODES}"
log "# nextcloud counted: ${NC_MODES}"
log ""
log "== seed gitea + nextcloud once =="
bash scripts/run_pilot.sh --mode seed    >/dev/null 2>&1 && log "  gitea seed ok"     || log "  gitea seed FAILED"
bash scripts/run_pilot.sh --mode nc-seed >/dev/null 2>&1 && log "  nextcloud seed ok"  || log "  nextcloud seed FAILED"
# Evidence (v0.2.2): record the exact builds this campaign runs on, once, before the
# runs (images, digests, binary sha256, embedded Go module info, thv). Non-fatal.
python3 testbed/capture/capture_versions.py --out "${OUT}/versions" >"${OUT}/versions.log" 2>&1 \
  && log "  $(grep '^RESULT versions' "${OUT}/versions/VERSIONS.txt" 2>/dev/null | tail -1)" \
  || log "  versions capture FAILED (non-fatal; see ${OUT}/versions.log)"
log ""

run_mode(){
  mode="$1"
  log "== ${mode} =="
  : > "${OUT}/${mode}.cpsets"
  for i in $(seq 1 "${K}"); do
    rd="${OUT}/${mode}/run${i}"; mkdir -p "${rd}"
    PILOT_RESULTS_DIR="${rd}" bash scripts/run_pilot.sh --mode "${mode}" >/dev/null 2>&1
    js="$(ls -1 "${rd}"/smoke/smoke_*.json 2>/dev/null | head -1)"
    if [ -z "${js}" ]; then
      log "  run${i}: NO SUMMARY (run failed)"
      echo "ERR" >> "${OUT}/${mode}.cpsets"
      continue
    fi
    line="$(python3 - "${js}" "${mode}" "${i}" "${OUT}" <<'PY'
import json,sys,os
js,mode,i,out=sys.argv[1:5]
d=json.load(open(js)); s=d.get("summary",d)
c=s.get("counts",{}); cp=sorted(s.get("candidate_P_cases",[]))
print(f"  run{i}: counts={json.dumps(c,sort_keys=True)} candidate_p={cp or '-'} credcheck={s.get('credcheck','?')}")
open(os.path.join(out,f"{mode}.cpsets"),"a").write((",".join(cp) if cp else "-")+"\n")
PY
)"
    log "${line}"
  done
  uniq="$(sort -u "${OUT}/${mode}.cpsets" | sed '/^$/d' | wc -l | tr -d ' ')"
  log "  STABILITY ${mode}: distinct candidate_p sets across ${K} runs = ${uniq}  (1 = perfectly stable 10/10)"
  log ""
}

for m in ${GITEA_MODES} ${NC_MODES}; do run_mode "${m}"; done
log "== DONE k=${K}. Per-run results under results/k10/<mode>/run<i>/ =="
echo "K10_DONE summary=${SUMMARY}"
