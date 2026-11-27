#!/usr/bin/env bash
# monitor.sh — realtime pilot + system status, so you know WHEN the run is done.
#
# Usage:
#   scripts/monitor.sh              # live watch every 3s; exits when state is done/failed
#   scripts/monitor.sh --once       # one snapshot and exit
#   scripts/monitor.sh --interval 10
#
# Shows: run state/phase/progress from results/STATUS.json, host load + memory +
# disk, and (real mode) the testbed containers' state. Exit code: 0 = done,
# 1 = failed (a zip is still produced), 2 = not started, 3 = still running (--once).
# Chain example:  scripts/monitor.sh && ls -1 overreach-pilot_*.zip

set -u
PILOT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# Results now live under results/<mode>/. Follow PILOT_RESULTS_DIR if set,
# else watch the most recently updated STATUS.json under results/.
if [ -n "${PILOT_RESULTS_DIR:-}" ]; then
  STATUS="${PILOT_RESULTS_DIR}/STATUS.json"
else
  STATUS="$(find "${PILOT_ROOT}/results" -name STATUS.json -printf '%T@ %p\n' 2>/dev/null \
            | sort -rn | head -1 | cut -d' ' -f2-)"
  [ -z "${STATUS}" ] && STATUS="${PILOT_ROOT}/results/STATUS.json"
fi
INTERVAL=3
ONCE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --once) ONCE=1; shift;;
    --interval) INTERVAL="$2"; shift 2;;
    *) echo "unknown arg: $1"; exit 64;;
  esac
done

snapshot() {
  if [ ! -f "${STATUS}" ]; then
    echo "[$(date +%H:%M:%S)] no STATUS.json yet at ${STATUS} (run not started?)"
    return 2
  fi
  python3 - "${STATUS}" <<'PY'
import json, sys, time
try:
    d = json.load(open(sys.argv[1]))
except Exception as e:
    print("STATUS.json unreadable (being rewritten?):", e); sys.exit(3)
age = int(time.time() - d.get("epoch", time.time()))
line = (f"[{time.strftime('%H:%M:%S')}] state={d.get('state','?')} "
        f"step={d.get('phase','?')} {d.get('done','?')}/{d.get('total','?')} "
        f"({d.get('pct','?')}%) last-update={age}s ago")
if "decision" in d:
    line += f" decision={d['decision']}"
print(line)
sys.exit(0 if d.get("state") == "done" else (1 if d.get("state") == "failed" else 3))
PY
}

system_line() {
  local load mem disk
  load="$(cut -d' ' -f1-3 /proc/loadavg 2>/dev/null)"
  mem="$(free -m 2>/dev/null | awk '/^Mem:/{printf "%d/%dMB used", $3, $2}')"
  disk="$(df -h / 2>/dev/null | awk 'NR==2{print $5" used"}')"
  echo "    host: load ${load} | mem ${mem} | disk ${disk}"
}

docker_line() {
  command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1 || return 0
  local s
  s="$(docker ps -a --filter label=com.docker.compose.project=overreach-pilot \
        --format '{{.Names}}={{.Status}}' 2>/dev/null \
        | sed 's/^overreach-pilot-//; s/-1=/=/' | tr '\n' ' ')"
  [ -n "${s}" ] && echo "    testbed: ${s}"
}

wait_for_zip() {  # the zip is written by run_pilot's EXIT trap just AFTER the final status
  local t=0 z=""
  while [ "${t}" -lt 120 ]; do
    z="$(find "${PILOT_ROOT}" -maxdepth 1 -name 'overreach-pilot_*.zip' -newer "${STATUS}" 2>/dev/null \
          | sort | tail -1)"
    [ -n "${z}" ] && { echo "    zip: ${z}"; return 0; }
    sleep 2; t=$((t + 2))
  done
  echo "    zip: not found yet — run: bash scripts/collect_results.sh"
}

if [ "${ONCE}" = "1" ]; then
  snapshot; rc=$?; system_line; docker_line; exit "${rc}"
fi

echo "watching ${STATUS} every ${INTERVAL}s (Ctrl-C stops watching; the run continues)"
while true; do
  snapshot; rc=$?
  system_line; docker_line
  if [ "${rc}" = "0" ]; then echo ">> RUN DONE."; wait_for_zip; exit 0; fi
  if [ "${rc}" = "1" ]; then echo ">> RUN FAILED — send the zip anyway."; wait_for_zip; exit 1; fi
  sleep "${INTERVAL}"
done
