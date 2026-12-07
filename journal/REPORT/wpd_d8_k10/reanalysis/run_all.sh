#!/bin/sh
# Re-run the independent re-analysis of WP-D D8 (E14) end to end: stdlib python3 in isolated mode (-I).
#   run_all.sh [GITLAB_COUNTED_ZIP] [GITEA_COUNTED_ZIP] [GITLAB_LATE_ZIP] [GITEA_LATE_ZIP]
# Defaults: the counted and late bundles under journal/results/ of the repository this folder lives in.
# Environment overrides: REPO (the git worktree at 46df7be), VME_CONSOLE, VMC_CONSOLE (the operator's console texts),
# SCRATCH_ROOT (default /tmp/reanalysis_d8). Each zip is unpacked into its own new empty folder under a fresh
# scratch folder, which is removed at the end. The scripts are never run from inside an unpacked bundle.
# Order matters: compare_runner.py is the only step that reads the runner's own outputs.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=${REPO:-$(cd "$HERE/../../../.." && pwd)}
RES="$REPO/journal/results"
GL_ZIP=${1:-$RES/wpd_d8/wpd_d8_20261206T044219Z-counted.zip}
GT_ZIP=${2:-$RES/wpd_d8_gitea/wpd_d8_gitea_20261206T044236Z-counted.zip}
LGL_ZIP=${3:-$RES/wpd_d8_late/wpd_d8_late_gitlab_20261206T080734Z.zip}
LGT_ZIP=${4:-$RES/wpd_d8_late/wpd_d8_late_gitea_20261206T052405Z.zip}
VME_CONSOLE=${VME_CONSOLE:-$RES/wpd_d8/d8_k10_late_vme_console.txt}
VMC_CONSOLE=${VMC_CONSOLE:-$RES/wpd_d8_gitea/d8_k10_late_vmc_console.txt}
SCRATCH_ROOT=${SCRATCH_ROOT:-/tmp/reanalysis_d8}
O="$HERE/out"
mkdir -p "$SCRATCH_ROOT" "$O"
W=$(mktemp -d "$SCRATCH_ROOT/run.XXXXXX")
trap 'rm -rf "$W"' EXIT
unpack() {   # $1 zip, $2 new empty folder; prints the bundle's single top folder
  mkdir "$2"
  (cd "$2" && unzip -q "$1")
  set -- "$2"/*
  [ "$#" -eq 1 ] && [ -d "$1" ] || { echo "unexpected zip layout in $2" >&2; exit 1; }
  echo "$1"
}
GL=$(unpack "$GL_ZIP" "$W/gl")
GT=$(unpack "$GT_ZIP" "$W/gt")
LGL=$(unpack "$LGL_ZIP" "$W/lategl")
LGT=$(unpack "$LGT_ZIP" "$W/lategt")
python3 -I -B "$HERE/integrity.py" "$REPO" "$O" "$GL_ZIP" "$GL" "$GT_ZIP" "$GT" "$LGL_ZIP" "$LGL" "$LGT_ZIP" "$LGT" > "$O/integrity_console.txt"
python3 -I -B "$HERE/reanalyze.py" "$GL" "$GT" "$O" > "$O/console.txt"
python3 -I -B "$HERE/late.py" "$LGL" "$LGT" "$GL" "$GT" "$O" > "$O/late_console.txt"
python3 -I -B "$HERE/render_tables.py" "$O" > /dev/null
python3 -I -B "$HERE/selftest.py" "$GL" "$GT" "$LGL" "$LGT" "$W/selftest" > "$O/selftest.txt"
python3 -I -B "$HERE/compare_runner.py" "$GL" "$GT" "$LGL" "$LGT" "$VME_CONSOLE" "$VMC_CONSOLE" "$O" > "$O/comparison_console.txt"
tail -n 1 "$O/selftest.txt"
grep -E '^(checked|differences)' "$O/comparison_console.txt"
# checksums of the whole folder, paths relative to it (SHA256SUMS itself excluded)
(cd "$HERE" && find . -type f ! -name SHA256SUMS ! -path './__pycache__/*' | sed 's|^\./||' | LC_ALL=C sort | xargs sha256sum > SHA256SUMS)
