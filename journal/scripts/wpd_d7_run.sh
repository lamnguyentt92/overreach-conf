#!/usr/bin/env bash
# wpd_d7_run.sh — WP-D item D7: a per-agent backend principal (GitLab project access token) as the community
# GitLab MCP server's credential, measured on the NDSS GitLab suite through the direct route and through
# agentgateway. Plan: journal/wpd/d7/D7_PLAN.md. Guide: journal/wpd/d7/RUN_GUIDE_vi.md.
#
#   bash journal/scripts/wpd_d7_run.sh --simulate | --pilot | --k 10   [--resume DIR] [--budget-min N]
#   stop:  kill -TERM "$(cat journal/results/wpd_d7/.lock/pid)"
#
# Runs on the testbed VM (vm-b) AFTER the D4 campaign; the driver refuses to start while D4, D5 or an NDSS run
# uses the same GitLab. Everything is done by the shared driver journal/wpd/d7/wpd_driver.sh.
exec bash "$(cd "$(dirname "$0")" && pwd)/../wpd/d7/wpd_driver.sh" d7 "$@"
