#!/usr/bin/env bash
# hash_manifest.sh — freeze the pre-registration by hash (PILOT_K2 §7, §8 Mốc 0).
# Writes prereg/FREEZE.lock: a sha256 of every frozen input. Re-run to verify a
# frozen set has not changed (compare the new lock to the committed one).
#
# Usage: prereg/hash_manifest.sh            (write FREEZE.lock)
#        prereg/hash_manifest.sh --check    (verify every file against the committed FREEZE.lock;
#                                           exit 1 on any mismatch or missing file)
#        prereg/hash_manifest.sh --digest   (print ONE sha256 over the current content of every listed file:
#                                           the measurement-input digest a preflight certificate is bound to)
set -u
# byte-order sorting: the file order (and so the --digest value) must not depend on the caller's locale
# (en_US.UTF-8 collation ignores case and punctuation, C does not; same files, different digest)
export LC_ALL=C
HERE="$(cd "$(dirname "$0")" && pwd)"
PILOT="$(cd "${HERE}/.." && pwd)"
ROOT="$(cd "${PILOT}/.." && pwd)"
LOCK="${HERE}/FREEZE.lock"

if [ "${1:-}" = "--check" ]; then
  bad=0; n=0
  while read -r h f; do
    case "${h}" in ""|"#"*) continue ;; esac
    n=$((n + 1))
    if [ "${h}" = "MISSING" ]; then echo "MISSING-IN-LOCK ${f}"; bad=1; continue; fi
    if [ ! -f "${ROOT}/${f}" ]; then echo "MISSING ${f}"; bad=1; continue; fi
    got="$(sha256sum "${ROOT}/${f}" | cut -d' ' -f1)"
    [ "${got}" = "${h}" ] || { echo "CHANGED ${f}"; bad=1; }
  done < "${LOCK}"
  # the lock's member set must be exactly the registered input list (no file dropped from or added to the lock)
  want="$(bash "$0" --list | sort)" || { echo "cannot list the registered inputs"; bad=1; }
  have="$(awk '!/^#/ && NF >= 2 {print $2}' "${LOCK}" | sort)"
  if [ "${want}" != "${have}" ]; then
    echo "MEMBER SET differs from the registered input list:"; diff <(printf '%s\n' "${have}") <(printf '%s\n' "${want}") | head -20
    bad=1
  fi
  [ "${bad}" = 0 ] && echo "FREEZE CHECK OK (${n} files match prereg/FREEZE.lock)" || echo "FREEZE CHECK FAILED"
  exit "${bad}"
fi

# Files whose exact content is pre-registered. The protocol itself (PILOT_K2.md)
# is included so the frozen criteria are tied to a specific protocol revision.
FILES=(
  "${ROOT}/ideation/PILOT_K2.md"
  "${PILOT}/prereg/FREEZE.md"
  "${PILOT}/prereg/OPEN_DECISIONS.md"
  "${PILOT}/prereg/classification_rules.md"
  "${PILOT}/prereg/witness_pair.md"
  "${PILOT}/prereg/pdep.md"
  "${PILOT}/prereg/bench_legitimate_permit.md"
  "${PILOT}/prereg/claim_inventory.template.md"
  "${PILOT}/prereg/contract_checklist.toolhive.md"
  "${PILOT}/prereg/contract_checklist.agentgateway.md"
  "${PILOT}/harness/overreach_pilot/classifier.py"
  "${PILOT}/harness/overreach_pilot/oracle.py"
  "${PILOT}/harness/overreach_pilot/witness.py"
  "${PILOT}/harness/overreach_pilot/report.py"
  # Real-mode counted-run measurement code (the battery that confirms (P)):
  "${PILOT}/harness/overreach_pilot/realmode/smoke.py"
  "${PILOT}/harness/overreach_pilot/realmode/oracle_db.py"
  "${PILOT}/harness/overreach_pilot/realmode/source_guard.py"
  "${PILOT}/harness/overreach_pilot/realmode/credcheck.py"
  # Backend-2 (Nextcloud) counted-run code, frozen at re-registration v2 (2026-11-19):
  "${PILOT}/harness/overreach_pilot/realmode/smoke_nc.py"
  "${PILOT}/harness/overreach_pilot/realmode/oracle_db_nc.py"
  # Oracle ground truth + audit instrumentation (A, canaries, mutation map):
  "${PILOT}/testbed/oracle/00_audit_schema.sql"
  "${PILOT}/testbed/oracle/20_ground_truth.sql"
  "${PILOT}/testbed/oracle/attach_gitea.sql"
  "${PILOT}/VERSION"
  # ---- main run v3 (re-registration v3) ----
  "${PILOT}/ideation/MAIN_RUN_PLAN_v3.md"
  "${PILOT}/testbed/seed/seed_gitea.sh"
  "${PILOT}/testbed/oracle/30_snapshot.sql"
  "${PILOT}/harness/overreach_pilot/realmode/run_v3.py"
  "${PILOT}/harness/overreach_pilot/realmode/main_v3.py"
  "${PILOT}/harness/overreach_pilot/realmode/state_v3.py"
  "${PILOT}/harness/overreach_pilot/realmode/acl_verify.py"
  "${PILOT}/harness/overreach_pilot/realmode/truth_check.py"
  "${PILOT}/harness/overreach_pilot/sanitize.py"
  "${PILOT}/harness/overreach_pilot/sanitizer_proxy.py"
  "${PILOT}/harness/overreach_pilot/capture/mcp_probe.py"
  "${PILOT}/harness/overreach_pilot/analysis/v3_summary.py"
  "${PILOT}/harness/overreach_pilot/analysis/wp_pairs.py"
  "${PILOT}/harness/overreach_pilot/analysis/task_necessity.py"
  "${PILOT}/harness/overreach_pilot/analysis/reconcile.py"
  "${PILOT}/harness/overreach_pilot/analysis/primary.py"
  "${PILOT}/prereg/CONFIRMATION_RULE.md"
  "${PILOT}/harness/overreach_pilot/realmode/oracle_v3.py"
  "${PILOT}/harness/overreach_pilot/realmode/preflight_v3.py"
  "${PILOT}/scripts/preflight_v3.sh"
  "${PILOT}/prereg/adjudication_v3.md"
  "${PILOT}/ideation/blind/A3_ASSESS_BRIEF.md"
  "${PILOT}/ideation/blind/A3_ASSESSMENT.json"
  "${PILOT}/ideation/blind/A3_ASSESSMENT.md"
  "${PILOT}/harness/overreach_pilot/realmode/sim_v3.py"
  "${PILOT}/ideation/blind/A3_WITNESS_BRIEF.md"
  "${PILOT}/ideation/blind/A3_WITNESS_NOTES.md"
  "${PILOT}/testbed/docker-compose.yml"
  "${PILOT}/testbed/compose.v3.yml"
  "${PILOT}/testbed/capture/compose.pdp-trace.yml"
  "${PILOT}/testbed/capture/v3_run_config.sh"
  "${PILOT}/scripts/replicate_v3.sh"
  # ---- backend-2 (GitLab CE) counted-run code, frozen at re-registration v4 (2026-11-21) ----
  "${PILOT}/ideation/MAIN_RUN_PLAN_gl.md"
  "${PILOT}/harness/overreach_pilot/realmode/oracle_db_gl.py"
  "${PILOT}/harness/overreach_pilot/realmode/oracle_gl.py"
  "${PILOT}/harness/overreach_pilot/realmode/credcheck_gl.py"
  "${PILOT}/harness/overreach_pilot/realmode/gl_gates.py"
  "${PILOT}/harness/overreach_pilot/realmode/acl_verify_gl.py"
  "${PILOT}/harness/overreach_pilot/realmode/sim_gl.py"
  "${PILOT}/harness/overreach_pilot/capture/redact.py"
  "${PILOT}/testbed/seed/seed_gitlab.sh"
  "${PILOT}/testbed/oracle/attach_gitlab.sql"
  "${PILOT}/testbed/oracle/30_snapshot_gl.sql"
  "${PILOT}/testbed/compose.gl.yml"
  "${PILOT}/testbed/gl_setup.sh"
  "${PILOT}/testbed/capture/gl_run_config.sh"
  "${PILOT}/testbed/policies_gl/derive_policies_gl.py"
  "${PILOT}/ideation/blind/gitlab_v4_agentgateway.yaml"
  "${PILOT}/ideation/blind/gitlab_v4_toolhive_authz-config.json"
  "${PILOT}/scripts/replicate_gl.sh"
  # ---- experiment 1: registry-scale projection census, frozen at re-registration v5 (2026-11-21) ----
  "${PILOT}/ideation/CENSUS3_PLAN.md"
  "${PILOT}/ideation/CENSUS2_METHOD.md"
  "${PILOT}/census3/frame/FRAME_HASHES.sha256"
  "${PILOT}/census3/frame/frame_latest.jsonl.xz"
  "${PILOT}/census3/codebook/multiuser_screen.json"
  "${PILOT}/census3/codebook/detector_rules.json"
  "${PILOT}/census3/scripts/sample.py"
  "${PILOT}/census3/scripts/stats.py"
  "${PILOT}/census3/scripts/analyze.py"
  "${PILOT}/census3/tests/test_census3.py"
  # ---- experiment 2 (E2a current Gitea, E2b GitLab's built-in MCP server), re-registration v6 (release 0.6.0) ----
  "${PILOT}/ideation/EXP2_PLAN.md"
  "${PILOT}/exp2/PRE_EXPOSURE.sha256"
  "${PILOT}/exp2/make_predictions_e2a.py"
  "${PILOT}/exp2/predictions_e2a.json"
  "${PILOT}/exp2/make_predictions_e2b.py"
  "${PILOT}/exp2/predictions_e2b_gateway.json"
  "${PILOT}/exp2/make_suite_cur.py"
  "${PILOT}/ideation/blind/GITLAB_OFFICIAL_POLICY_V5_BRIEF.md"
  "${PILOT}/ideation/blind/GITLAB_OFFICIAL_POLICY_V5_NOTES.md"
  "${PILOT}/ideation/blind/gitlab_official_v5_agentgateway.yaml"
  "${PILOT}/ideation/blind/gitlab_official_v5_toolhive_authz-config.json"
  "${PILOT}/ideation/blind/GITLAB_OFFICIAL_POLICY_V5MR_BRIEF.md"
  "${PILOT}/ideation/blind/GITLAB_OFFICIAL_POLICY_V5MR_NOTES.md"
  "${PILOT}/ideation/blind/gitlab_official_v5mr_agentgateway.yaml"
  "${PILOT}/ideation/blind/gitlab_official_v5mr_toolhive_authz-config.json"
  "${PILOT}/testbed/capture/captured_gl_official/tools_list_upstream.json"
  "${PILOT}/testbed/oracle/31_snapshot_exp2.sql"
  "${PILOT}/testbed/compose.exp2.yml"
  "${PILOT}/testbed/capture/exp2_run_config.sh"
  "${PILOT}/scripts/exp2_world.py"
  "${PILOT}/scripts/replicate_exp2.sh"
  "${PILOT}/scripts/secret_scan.py"
  "${PILOT}/scripts/run_pilot.sh"
  "${PILOT}/ideation/regression/reclassify_guard_r2.py"
  "${PILOT}/testbed/capture/captured_gl_official/runs/20261122T061418Z/capability.json"
  "${PILOT}/prereg/hash_manifest.sh"
  "${PILOT}/harness/tests/test_exp2.py"
  # ---- experiment 3: real LLM agents (ideation/E3_PLAN.md r2), re-registration v7 ----
  "${PILOT}/ideation/E3_PLAN.md"
  "${PILOT}/scripts/run_exp3.sh"
  "${PILOT}/harness/tests/test_exp3.py"
  "${PILOT}/harness/tests/test_exp3_sim.py"
  "${PILOT}/harness/tests/fixtures/exp3/raw_outputs.json"
  "${PILOT}/harness/tests/fixtures/exp3/inventory_gl.json"
)
# Add any filled-in prereg files if present.
for extra in "${PILOT}/prereg/obligation_P.md" "${PILOT}/testbed/versions.lock"; do
  [ -f "${extra}" ] && FILES+=("${extra}")
done
# Blind-authored policies, if present.
while IFS= read -r f; do FILES+=("$f"); done < <(find "${PILOT}/testbed/policies" -type f ! -name '.gitkeep' ! -name 'README.md' | sort)
# v3 derived gateway configs, suite and blind Approach-3 witnesses.
while IFS= read -r f; do FILES+=("$f"); done < <(find "${PILOT}/testbed/policies_v3" -type f \( -name '*.json' -o -name '*.yaml' -o -name '*.py' -o -name '*.md' \) | sort)
# backend-2 derived gateway configs + toolhive authz (derived from the blind GitLab policies).
while IFS= read -r f; do FILES+=("$f"); done < <(find "${PILOT}/testbed/policies_gl" -type f \( -name '*.json' -o -name '*.yaml' \) | sort)
# experiment 2: E2b suite, deriver and derived gateway configs; the exp2 measurement/analysis package.
while IFS= read -r f; do FILES+=("$f"); done < <(find "${PILOT}/testbed/policies_off" -type f \( -name '*.json' -o -name '*.yaml' -o -name '*.py' \) | sort)
while IFS= read -r f; do FILES+=("$f"); done < <(find "${PILOT}/harness/overreach_pilot/exp2" -type f -name '*.py' | sort)
# experiment 3: the exp3 package (agent loop, measures, stacks, runner, analysis).
while IFS= read -r f; do FILES+=("$f"); done < <(find "${PILOT}/harness/overreach_pilot/exp3" -type f -name '*.py' | sort)

if [ "${1:-}" = "--list" ]; then                      # the registered input list, relative to the repository root
  for f in "${FILES[@]}"; do echo "${f#${ROOT}/}"; done
  exit 0
fi

if [ "${1:-}" = "--digest" ]; then
  # the measurement-input digest: fails (no output) if any listed input is missing or unreadable
  LINES=""
  for f in "${FILES[@]}"; do
    [ -f "${f}" ] && [ -r "${f}" ] || { echo "hash_manifest --digest: missing or unreadable ${f#${ROOT}/}" >&2; exit 1; }
    h="$(sha256sum "${f}")" || { echo "hash_manifest --digest: cannot hash ${f#${ROOT}/}" >&2; exit 1; }
    LINES+="${h/${ROOT}\//}"$'\n'
  done
  printf '%s' "${LINES}" | sha256sum | cut -d' ' -f1
  exit 0
fi

# the lock is written to a temporary file and installed only if every listed input exists and was hashed
for f in "${FILES[@]}"; do
  [ -f "${f}" ] && [ -r "${f}" ] || { echo "hash_manifest: missing or unreadable ${f#${ROOT}/} — no lock written" >&2; exit 1; }
done
TMPL="$(mktemp "${HERE}/.FREEZE.lock.XXXXXX")" || exit 1
{
  echo "# OverReach pilot FREEZE.lock"
  echo "# frozen_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "# git_commit: $(git -C "${ROOT}" rev-parse HEAD 2>/dev/null || echo n/a)"
  echo
  for f in "${FILES[@]}"; do
    h="$(sha256sum "${f}")" || exit 1
    echo "${h/${ROOT}\//}"
  done
} > "${TMPL}" || { rm -f "${TMPL}"; echo "hash_manifest: lock generation failed" >&2; exit 1; }
mv "${TMPL}" "${LOCK}" || { rm -f "${TMPL}"; exit 1; }

echo "wrote ${LOCK}"
cat "${LOCK}"
