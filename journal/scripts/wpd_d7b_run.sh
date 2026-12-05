#!/usr/bin/env bash
# wpd_d7b_run.sh — WP-D item D7b (paper E13b): projection inside the granted project under the per-agent principal
# of D7 (a GitLab project access token), and the composed defense bot + pin + D5's two guardrail processors (rule
# sets G1, G2). Plan: journal/wpd/d7b/D7B_PLAN.md. Guide: journal/wpd/d7b/RUN_GUIDE_vi.md.
#
#   bash journal/scripts/wpd_d7b_run.sh --simulate | --pilot | --k 10   [--resume DIR] [--budget-min N]
#   stop:  kill -TERM "$(cat journal/results/wpd_d7b/.lock/pid)"
#
# Runs on the testbed VM; the driver refuses to start while D4, D5, D7 or an NDSS run uses the same GitLab.
# Everything is done by the D7b copy of the shared driver, journal/wpd/d7b/wpd_driver.sh.
exec bash "$(cd "$(dirname "$0")" && pwd)/../wpd/d7b/wpd_driver.sh" d7b "$@"
