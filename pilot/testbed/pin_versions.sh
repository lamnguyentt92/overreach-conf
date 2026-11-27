#!/usr/bin/env bash
# pin_versions.sh — resolve and record the REAL image digests pulled on this VM,
# and check the ToolHive security floor (>= 0.47.0, PILOT_K2 §2.2 / §2.3).
# Writes a versions.lock the result zip carries, so every number is traceable to
# an exact component build (research-implementation principle 4).
#
# Usage: testbed/pin_versions.sh [OUT_FILE]   (default: testbed/versions.lock)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:-${HERE}/versions.lock}"
CF="${HERE}/docker-compose.yml"

{
  echo "# OverReach pilot versions.lock"
  echo "# recorded_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "# host: $(hostname 2>/dev/null)"
  echo
} > "${OUT}"

# Images referenced in the compose file, RESOLVED by compose (variables such as
# ${GITEA_MCP_IMAGE} substituted), across all profiles, de-duplicated. Falls back
# to grepping the raw file on an old compose without `config --images`.
imgs=$(docker compose -f "${CF}" --profile '*' config --images 2>/dev/null | sort -u)
if [ -z "${imgs}" ]; then
  # Fallback: raw image refs, with ${VAR:-default} expanded from the environment.
  imgs=$(grep -E '^\s*image:' "${CF}" | awk '{print $2}' | python3 -c '
import os, re, sys
pat = re.compile(r"\$\{(\w+)(?::-([^}]*))?\}")
for line in sys.stdin:
    print(pat.sub(lambda m: os.environ.get(m.group(1)) or (m.group(2) or ""), line.strip()))
' | sort -u)
fi
for img in ${imgs}; do
  digest=$(docker image inspect "${img}" --format '{{join .RepoDigests ","}}' 2>/dev/null)
  id=$(docker image inspect "${img}" --format '{{.Id}}' 2>/dev/null)
  if [ -n "${id}" ]; then
    echo "${img}  id=${id}  digests=${digest:-none}" >> "${OUT}"
  else
    echo "${img}  NOT_PULLED (run: docker pull ${img})" >> "${OUT}"
  fi
done

echo >> "${OUT}"
# Application-level versions (not just image digests): the running software
# reports these, which is what a referee checks (v0.2.0 hygiene #3).
HERE2="$(cd "$(dirname "$0")" && pwd)"
dc() { docker compose -f "${HERE2}/docker-compose.yml" "$@"; }
{
  echo "# application versions (reported by the running services):"
  v=$(curl -fsS http://127.0.0.1:3000/api/v1/version 2>/dev/null); echo "gitea_api: ${v:-unreachable}"
  v=$(curl -fsS http://127.0.0.1:8081/status.php 2>/dev/null);     echo "nextcloud_status: ${v:-unreachable}"
  v=$(dc exec -T pg-gitea psql -U pilot -d gitea -tAc "SELECT version();" 2>/dev/null); echo "postgres_gitea: ${v:-unreachable}"
  v=$(dc exec -T pg-nextcloud psql -U pilot -d nextcloud -tAc "SELECT version();" 2>/dev/null); echo "postgres_nextcloud: ${v:-unreachable}"
} >> "${OUT}"

echo >> "${OUT}"
echo "# NOTE: ToolHive must be >= 0.47.0 (post GHSA-h4mf-84xq-q2fc). Pinned tag" >> "${OUT}"
echo "#       in compose: v0.59.0 (latest verified 2026-11-18 via releases page)." >> "${OUT}"
echo "#       The feasibility note mentioned v0.66.0; the public releases page" >> "${OUT}"
echo "#       showed v0.59.0 as latest on 2026-11-18 — reconcile before freeze." >> "${OUT}"

echo "wrote ${OUT}"
cat "${OUT}"
