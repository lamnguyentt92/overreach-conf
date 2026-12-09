#!/usr/bin/env bash
# wpd_d9_run.sh — WP-D item D9 (paper E15): the composed defense on one route — E14's request rewrite, a placeholder
# response filter and the pin, under the Developer project bot or the shared credential — measured on GitLab (vm-e, the
# E13b/E14 host) and on Gitea 28.4.0 (vm-c, the E2a stack). Plan: journal/wpd/d9/D9_PLAN.md. Guide:
# journal/wpd/d9/RUN_GUIDE_vi.md.
#
#   bash journal/scripts/wpd_d9_run.sh vm-e simulate | preflight | pilot | counted   [--resume DIR] [--budget-min N]
#   bash journal/scripts/wpd_d9_run.sh vm-c simulate | preflight | pilot | counted   [--resume DIR]
#   stop (vm-e):  kill -TERM "$(cat journal/results/wpd_d9/.lock/pid)"
#   stop (vm-c):  kill -TERM "$(cat journal/results/wpd_d9_gitea/.lock/pid)"
#
# simulate   no Docker: the whole pipeline on a toy testbed (never evidence)
# preflight  every check of a campaign (locks, freeze manifests, the stack, the seed world), a preflight folder and its
#            bundle; starts no run and mints nothing. On vm-c it is NOT free of side effects: as E14's driver it STOPS
#            vm-c's GitLab stack and STARTS the three E2a services (Gitea, gitea-mcp, agentgateway), and leaves them so,
#            also when the preflight fails
# pilot      K=1 of every configuration, NOT counted
# counted    the registered K (read from the registration); needs the D9 freeze manifest and a clean tree
# A campaign that was interrupted continues with `--resume DIR` (finished runs are skipped; an invalid run gets its one
# rerun). The driver stops by itself when the seed is not restored, the campaign baseline changed, another campaign
# starts on the same backend, or the item session cannot be opened or closed; every ending writes a bundle (zip +
# sha256), also an abort and a failed preflight. The flags of the drivers (--simulate, --preflight, --pilot, --k N) are
# accepted too (the resume command a driver prints uses them).
# vm-e: journal/wpd/d9/wpd_driver.sh (the D9 copy of the shared WP-D driver). vm-c: journal/wpd/d9/gitea_driver.sh.
# Run from the d9 worktree (every tracked file of every earlier freeze manifest verifies there).
D="$(cd "$(dirname "$0")" && pwd)/../wpd/d9"
# the proxy containers write their logs into the run folders as the operator's own user
export D9_UID="${D9_UID:-$(id -u)}" D9_GID="${D9_GID:-$(id -g)}"
HOST="${1:-}"; shift || true
usage() { sed -n '2,25p' "$0" | sed 's/^# \{0,1\}//'; exit 64; }
case "${HOST}" in
  vm-e) REG="${D}/cases_d9.json" ;;
  vm-c) REG="${D}/cases_d9_gitea.json" ;;
  *) usage ;;
esac
MODE="${1:-}"; shift || true
case "${MODE}" in
  simulate|--simulate) ARGS=(--simulate) ;;
  preflight|--preflight) ARGS=(--preflight) ;;
  pilot|--pilot) ARGS=(--pilot) ;;
  counted) K="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["K"])' "${REG}")" || exit 1
           ARGS=(--k "${K}") ;;
  --k) ARGS=(--k "${1:-}"); shift || true ;;
  *) usage ;;
esac
case "${HOST}" in
  vm-e) exec bash "${D}/wpd_driver.sh" d9 "${ARGS[@]}" "$@" ;;
  vm-c) exec bash "${D}/gitea_driver.sh" "${ARGS[@]}" "$@" ;;
esac
