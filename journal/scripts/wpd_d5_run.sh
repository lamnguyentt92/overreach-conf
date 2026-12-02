#!/usr/bin/env bash
# wpd_d5_run.sh — WP-D item D5: agentgateway 1.7.0's native response-phase guardrails (mcpGuardrails: reject or
# rewrite) against the NDSS egress filter, on the NDSS GitLab suite. Plan: journal/wpd/d5/D5_PLAN.md.
# Guide: journal/wpd/d5/RUN_GUIDE_vi.md.
#
#   bash journal/scripts/wpd_d5_run.sh --simulate | --pilot | --k 10   [--resume DIR] [--budget-min N]
#   stop:  kill -TERM "$(cat journal/results/wpd_d5/.lock/pid)"
#
# Runs on the testbed VM (vm-b) AFTER the D4 campaign; the driver refuses to start while D4, D7 or an NDSS run
# uses the same GitLab. Everything is done by the shared driver journal/wpd/d7/wpd_driver.sh.
exec bash "$(cd "$(dirname "$0")" && pwd)/../wpd/d7/wpd_driver.sh" d5 "$@"
