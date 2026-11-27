#!/usr/bin/env bash
# Census-3 results pipeline (CENSUS3_PLAN §6). Run from anywhere; outputs are timestamped, nothing is overwritten.
#
#   scripts/run_results.sh pre     # after coder 2 finishes: kappa (frozen analyze.py), LLM agreement, disagreement sheet
#   scripts/run_results.sh final   # after validation/adjudication.jsonl is filled: adjudicated gold, full results, macros
set -euo pipefail
C3="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$C3/out"; TS="$(date -u +%Y%m%dT%H%M%SZ)"; PY="python3 -I"
mkdir -p "$OUT"
cd "$C3"
V=validation/validation_coder2.jsonl
analyze() { $PY scripts/analyze.py "$1" "$V" coding/recall.jsonl coding/auto.jsonl draw/population_summary.json "$2" > /dev/null; }

case "${1:-}" in
  pre)
    [ -s "$V" ] || { echo "missing $V (coder 2 has not finished)"; exit 1; }
    analyze coding/coding.jsonl "$OUT/analysis_pre_$TS.json"
    $PY scripts/llm_agreement.py "$OUT/agreement_pre_$TS.json" > /dev/null
    $PY scripts/report.py pre --pre "$OUT/analysis_pre_$TS.json" --out "$OUT/reliability_pre_$TS.md" \
        --sheet "$OUT/disagreements_$TS.jsonl"
    echo "kappa and disagreements: $OUT/reliability_pre_$TS.md"
    echo "adjudication sheet:      $OUT/disagreements_$TS.jsonl  (copy to validation/adjudication.jsonl, fill final + reason)"
    ;;
  final)
    PRE="$(ls "$OUT"/analysis_pre_*.json 2>/dev/null | sort | tail -1)"
    [ -n "$PRE" ] || { echo "run 'pre' first"; exit 1; }
    [ -e validation/adjudication.jsonl ] || { echo "missing validation/adjudication.jsonl (empty if the sheet was empty)"; exit 1; }
    $PY scripts/apply_adjudication.py coding/coding.jsonl validation/adjudication.jsonl "$OUT/coding_adjudicated_$TS.jsonl"
    analyze "$OUT/coding_adjudicated_$TS.jsonl" "$OUT/analysis_final_$TS.json"
    $PY scripts/llm_agreement.py "$OUT/agreement_final_$TS.json" > /dev/null
    DOC="$C3/../ideation/08_CENSUS3_RESULTS.md"
    [ -e "$DOC" ] && cp "$DOC" "$OUT/08_CENSUS3_RESULTS.before_$TS.md"
    $PY scripts/report.py final --pre "$PRE" --final "$OUT/analysis_final_$TS.json" \
        --agreement "$OUT/agreement_final_$TS.json" --out "$DOC" --macros "$OUT/census3_macros_$TS.tex"
    echo "results: $DOC (from $(basename "$PRE") and analysis_final_$TS.json)"
    ;;
  *) sed -n 2,6p "$0"; exit 2 ;;
esac
