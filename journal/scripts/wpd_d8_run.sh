#!/usr/bin/env bash
# wpd_d8_run.sh — WP-D item D8 (paper E14): a request rewrite that wraps every out-of-grant reference of a write's free
# text in an inline code span (journal/wpd/d8/rewrite_screen.py), measured on GitLab (vm-e, the E13b host) and on Gitea
# 28.4.0 (vm-c, the E2a stack). Plan: journal/wpd/d8/D8_PLAN.md. Guide: journal/wpd/d8/RUN_GUIDE_vi.md.
#
#   bash journal/scripts/wpd_d8_run.sh vm-e --simulate | --pilot | --k 10   [--resume DIR] [--budget-min N]
#   bash journal/scripts/wpd_d8_run.sh vm-e --probe                         (pilot phase: UNCOUNTED probes, no claim)
#   bash journal/scripts/wpd_d8_run.sh vm-e --late                          (after the counted GitLab campaign)
#   bash journal/scripts/wpd_d8_run.sh vm-c --simulate | --pilot | --k 10   [--resume DIR]
#   bash journal/scripts/wpd_d8_run.sh vm-c --late                          (after the counted Gitea campaign)
#   stop (vm-e):  kill -TERM "$(cat journal/results/wpd_d8/.lock/pid)"
#   stop (vm-c):  kill -TERM "$(cat journal/results/wpd_d8_gitea/.lock/pid)"
#
# vm-e: the D8 copy of the shared WP-D driver (journal/wpd/d8/wpd_driver.sh); the late window: journal/wpd/d8/late_gl.sh.
# vm-e: --probe runs the uncounted probes (journal/wpd/d8/late_gl.sh --probe).
# vm-c: journal/wpd/d8/gitea_driver.sh. Run from the d8 worktree (every frozen manifest verifies there).
D="$(cd "$(dirname "$0")" && pwd)/../wpd/d8"
# the screen containers write their logs into the run folders as the operator's own user (review R1-14)
export D8_UID="${D8_UID:-$(id -u)}" D8_GID="${D8_GID:-$(id -g)}"
HOST="${1:-}"; shift || true
case "${HOST}" in
  vm-e) if [ "${1:-}" = "--late" ]; then shift; exec bash "${D}/late_gl.sh" "$@"; fi
        if [ "${1:-}" = "--probe" ]; then shift; exec bash "${D}/late_gl.sh" --probe "$@"; fi
        exec bash "${D}/wpd_driver.sh" d8 "$@" ;;
  vm-c) exec bash "${D}/gitea_driver.sh" "$@" ;;
  *) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 64 ;;
esac
