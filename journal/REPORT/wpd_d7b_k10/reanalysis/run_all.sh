#!/bin/sh
# Re-run the independent re-analysis of the D7b counted campaign end to end (stdlib python3, isolated mode).
# Order matters: compare_runner.py is the only step that reads the runner's own summaries.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
B=${1:-/home/claude/bundles/d7b_counted_20261205/20261205T074122Z-counted}
Z=${2:-/home/claude/bundles/d7b_counted_20261205/wpd_d7b_20261205T074122Z-counted.zip}
R=${3:-/home/claude/overreach-e13b}
O="$HERE/out"
mkdir -p "$O"
python3 -I "$HERE/integrity.py" "$B" "$Z" "$R" "$O" > "$O/integrity_console.txt"
python3 -I "$HERE/freeze_at_commit.py" "$R" "$O/freeze_at_commit.json" > /dev/null
python3 -I "$HERE/reanalyze.py" "$B" "$O" > "$O/console.txt"
python3 -I "$HERE/render_tables.py" "$O" > /dev/null
python3 -I "$HERE/selftest.py" "$B" > "$O/selftest.txt"
python3 -I "$HERE/compare_runner.py" "$B" "$O" > "$O/comparison_console.txt"
tail -n 2 "$O/comparison_console.txt"
