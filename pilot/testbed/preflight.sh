#!/usr/bin/env bash
# preflight.sh — check a VM can host the testbed before bring-up (PILOT_K2 §2.6).
# Fails (non-zero) only on hard blockers; ports already in use are warnings
# (they are expected when re-running against an already-running testbed).
set -u
ok=0; warn=0; fail=0
say() { printf '  %-34s %s\n' "$1" "$2"; }
pass() { say "$1" "PASS"; ok=$((ok + 1)); }
bad()  { say "$1" "FAIL  -> $2"; fail=$((fail + 1)); }
soft() { say "$1" "WARN  -> $2"; warn=$((warn + 1)); }

echo "== OverReach pilot preflight"
if command -v docker >/dev/null 2>&1; then
  pass "docker installed"
  if docker info >/dev/null 2>&1; then pass "docker daemon reachable"
  elif [ "$(id -u)" = "0" ]; then bad "docker daemon reachable" "systemctl enable --now docker"
  else bad "docker daemon reachable" "sudo systemctl enable --now docker; sudo usermod -aG docker $USER; log out/in"; fi
  docker compose version >/dev/null 2>&1 && pass "docker compose v2" \
    || bad "docker compose v2" "apt install -y docker-compose-plugin"
else
  bad "docker installed" "curl -fsSL https://get.docker.com | sh   (RUNBOOK §0)"
fi
command -v python3 >/dev/null 2>&1 && pass "python3" || bad "python3" "sudo apt install -y python3"
command -v curl >/dev/null 2>&1 && pass "curl" || bad "curl" "sudo apt install -y curl"
command -v zip >/dev/null 2>&1 && pass "zip" || soft "zip" "missing; collect falls back to Python zipfile"

if command -v free >/dev/null 2>&1; then
  memtot=$(free -m | awk '/^Mem:/{print $2}')
  [ "${memtot:-0}" -ge 7000 ] && pass "RAM >= 7GB (${memtot}MB)" || soft "RAM (${memtot}MB)" "below 7GB; run fewer profiles per VM"
fi
freeg=$(df -BG --output=avail / 2>/dev/null | tail -1 | tr -dc '0-9')
if [ -n "${freeg}" ]; then
  [ "${freeg}" -ge 20 ] && pass "disk free >= 20GB (${freeg}GB)" || bad "disk free (${freeg}GB)" "free space for images/volumes"
fi

for p in 3000 5432 5433 8081 8080 8082 9000 9100 8088 8181; do
  if command -v ss >/dev/null 2>&1 && ss -ltn 2>/dev/null | grep -q ":${p} "; then
    soft "port ${p}" "in use (ok if the testbed is already up)"
  fi
done

echo "-- preflight: pass=${ok} warn=${warn} fail=${fail}"
[ "${fail}" -eq 0 ]
