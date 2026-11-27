#!/usr/bin/env bash
# run_g7g10g11.sh — the whole G7 / G11 / G10 sequence on vm-c, one command (ideation/RUN_GUIDE_g7g10g11_vi.md).
# Run from pilot/ at the frozen commit:
#
#   bash scripts/run_g7g10g11.sh all        # G7 -> G11 (Gitea E2a stack) -> stop Gitea -> GitLab -> G10 -> bundles
#   bash scripts/run_g7g10g11.sh g7|g11|g10 # one experiment only (each resumes where it stopped)
#
# Stops at the first failure with a RESULT line. Exit 6 = a model provider refused (billing, quota, key): fix it and run
# the same command again. Exit 8 or 9 = a stop rule fired (G7: the frozen E3 rule on Gitea; G10: §10 on GitLab, after
# which the observer tokens are revoked — it reads nothing): nothing else runs; send only that line.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
cd "${ROOT}"
STEP="${1:-all}"
say() { echo "== $(date -u +%H:%M:%S) $*"; }
stopped() {  # label rc — the final line (re-check S-6: after a stop rule, only that line is sent)
  case "$2" in
    8|9) echo "RESULT run_g7g10g11 $1: STOPPED (exit $2, a stop rule fired) — run nothing else; send Claude only this line" ;;
    *) echo "RESULT run_g7g10g11 $1: STOPPED (exit $2) — send this output file to Claude" ;;
  esac
  exit "$2"
}
run() {  # label, command...
  local label="$1"; shift
  say "${label}"
  "$@"; local rc=$?
  [ "${rc}" = 0 ] || stopped "${label}" "${rc}"
}
run_g10() {  # as run(), but after a §10 stop (exit 9) the observer tokens are revoked first (re-check R-7)
  local label="$1"; shift
  say "${label}"
  "$@"; local rc=$?
  if [ "${rc}" = 9 ]; then
    say "§10 stop: revoke the G10 observer tokens and stop the sink (allowed after a stop; it reads nothing)"
    bash scripts/replicate_g10.sh revoke || echo "the revoke failed — tell Claude (the tokens may still be valid)"
  fi
  [ "${rc}" = 0 ] || stopped "${label}" "${rc}"
}
stop_gitea() {
  say "stop the Gitea E2a stack (stop, never down -v)"
  docker compose -p overreach-e2a stop >/dev/null 2>&1 || true
}
start_gitlab() {
  say "start the GitLab stack (E2b/G4 world; existing data kept)"
  ( set -a; . secrets/tokens.env; set +a
    docker compose -f testbed/compose.gl.yml -f testbed/compose.exp2.yml --profile gl --profile exp2off start ) \
    || { echo "RESULT run_g7g10g11 gitlab-start: STOPPED — the GitLab stack did not start"; exit 1; }
}
g7() {
  run "G7 check" bash scripts/replicate_g7.sh check
  run "G7 qualify + 180 runs" bash scripts/replicate_g7.sh run
  run "G7 bundle" bash scripts/replicate_g7.sh bundle
}
g11() {
  run "G11 check" bash scripts/replicate_g11.sh check
  run "G11 PDP decisions" bash scripts/replicate_g11.sh run
  run "G11 bundle" bash scripts/replicate_g11.sh bundle
}
g10() {
  run_g10 "G10 check" bash scripts/replicate_g10.sh check
  if [ ! -f results/g10/world_binding.json ]; then run_g10 "G10 world" bash scripts/replicate_g10.sh world; fi
  run_g10 "G10 iterations" bash scripts/replicate_g10.sh run
  run_g10 "G10 analyze" bash scripts/replicate_g10.sh analyze
  run_g10 "G10 bundle" bash scripts/replicate_g10.sh bundle
  run "G10 revoke observer tokens" bash scripts/replicate_g10.sh revoke
}
case "${STEP}" in
  all) g7; g11; stop_gitea; start_gitlab; g10 ;;
  g7) g7 ;;
  g11) g11 ;;
  g10) start_gitlab; g10 ;;
  *) sed -n 2,10p "$0"; exit 64 ;;
esac
say "DONE — send the bundles listed in the RESULT lines above (g7, g11 in ~/, g10 in results/)"
echo "RESULT run_g7g10g11 ${STEP}: DONE"
