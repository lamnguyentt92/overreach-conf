#!/usr/bin/env bash
# compose.sh — thin wrapper around docker compose for the pilot testbed.
# Usage: testbed/compose.sh up|down|logs|ps|pull [extra docker-compose args...]
#
# Profiles are controlled by PILOT_PROFILES (space-separated; default "backends").
# v0.1.1 calibrates backend + oracle only, so keep the default. The mcp / gateways /
# opa profiles are wired in v0.2.0.
#   PILOT_PROFILES="backends mcp gateways" testbed/compose.sh up
#
# The profiles are exported as COMPOSE_PROFILES so that every docker compose call
# (up, exec, ps, logs) sees the same services.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
CF="${HERE}/docker-compose.yml"
PROFILES="${PILOT_PROFILES:-backends}"
export COMPOSE_PROFILES="$(echo ${PROFILES} | tr ' ' ',')"

cmd="${1:-up}"; shift || true
case "${cmd}" in
  up)   docker compose -f "${CF}" up -d --pull missing "$@"; rc=$?
        docker compose -f "${CF}" ps
        exit "${rc}";;
  down) exec docker compose -f "${CF}" down "$@";;
  logs) exec docker compose -f "${CF}" logs "$@";;
  ps)   exec docker compose -f "${CF}" ps "$@";;
  pull) exec docker compose -f "${CF}" pull "$@";;
  *)    echo "usage: compose.sh up|down|logs|ps|pull"; exit 64;;
esac
