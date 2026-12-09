# OverReach: artifact

Code, frozen pre-registrations, analysis outputs and the paper-number pipeline for the paper

> **OverReach: Permitted MCP Tool Calls That Reach Beyond the Grant**
> Nguyen Tran Thanh Lam. Preprint: [arXiv:2612.04826](https://arxiv.org/abs/2612.04826)
> ([doi:10.48550/arXiv.2612.04826](https://doi.org/10.48550/arXiv.2612.04826)).

Raw measurement records that are too large for a Git repository are deposited on Zenodo:
[doi:10.5281/zenodo.24422176](https://doi.org/10.5281/zenodo.24422176) (all versions; version 0.12.0, which matches
tag `v0.12.0` of this repository, is [doi:10.5281/zenodo.25003692](https://doi.org/10.5281/zenodo.25003692), version
0.11.0 is [doi:10.5281/zenodo.24912485](https://doi.org/10.5281/zenodo.24912485), and version
0.10.0 is [doi:10.5281/zenodo.24865754](https://doi.org/10.5281/zenodo.24865754)).
Version 0.12.0 adds experiment E15 (the composed route: E14's request rewrite in front of a placeholder response filter
and the pinned gateway, on GitLab under a shared credential and under the project bot, and on Gitea under a shared
credential), its separate-code recount and cross-family blind sample, and the generator of E15's numbers
(`paper_macros/make_e15_macros.py`); its deposit adds E15's raw records. Version 0.11.0 added experiment E14 (a request
rewrite in front of the gateway, on GitLab and Gitea, with its late-write check and its pilot probes), the post hoc
recounts and cross-family checks of the revised paper, the generator of the revised paper's remaining numbers
(`paper_macros/make_revision_macros.py`) and E14's raw records. Version 0.10.0 added experiment E13b, the live check of
E8's write decisions and the late-write check, and the raw records of E9 and E13b (see "Data deposit").

## What the paper measures

An MCP gateway authorizes each tool call by the tool name and its arguments, for example
`issue_read(method=get_blocked_by)` pinned to issue `u/journal#1`. The backend then decides which related objects
the permitted call returns or changes: the blocker of the issue in another user's private repository, or a
cross-reference that a comment appends to an issue outside the grant. We call such a permitted call an
*over-reach*. This repository holds everything needed to check how the paper's results were produced:

- the measurement harness and the self-hosted testbeds (Gitea, GitLab CE, Stuga, Nextcloud; ToolHive with Cedar and
  agentgateway with CEL; images pinned by digest), and the product controls tested in E11 to E13 (the GitLab MCP
  server's allow-list, agentgateway's guardrails, GitLab project access tokens);
- the blind policies, the briefs given to their authors, and the suites of benign and violating cases;
- every plan, prediction and analysis script, frozen by SHA-256 before the data it governs, with the deviations;
- the analysis outputs behind every table, and the script that regenerates every number in the paper.

All probing ran against testbeds we deployed ourselves, with synthetic users and data.

## Repository layout

| Path | Content |
|---|---|
| `pilot/harness/` | Python package `overreach_pilot` (oracle, witness pairs, replay, classifier, gateway and backend adapters, one module per experiment) and its tests |
| `pilot/testbed/` | Docker Compose stacks, seed scripts, ground-truth oracle SQL, policies per experiment (`policies*/`), version pinning |
| `pilot/scripts/` | Operator scripts, one per experiment (`replicate_*.sh`, `run_exp3.sh`), result collection, secret scan |
| `pilot/prereg/` | The pre-registration of the main runs and `FREEZE.lock` (SHA-256 of every frozen file) |
| `pilot/ideation/` | Frozen plans (`*_PLAN.md`), freeze manifests (`*_FREEZE*.sha256`), deviations, result reports (`08_*_RESULTS.md`), analysis outputs (`*_results/`), adjudication and re-analysis records, blind policy briefs (`blind/`), and `make_paper_macros.py` |
| `pilot/exp2/`, `pilot/exp3/` | Predictions and helpers of experiments E2 and E3 |
| `pilot/census3/` | The MCP Registry census: codebook, draw, coding sheets, validation, outputs, scripts and tests |
| `pilot/evidence/` | Version evidence, PDP decision-log captures, analysis outputs of the main runs |
| `paper_macros/` | The macro files used by the paper, for comparison with a fresh regeneration |
| `ideation/PILOT_K2.md` | The original pilot protocol (frozen) |
| `journal/` | Experiments E9 to E13 and E13b, added for the USENIX Security version (see below) |
| `journal/prereg/` | Frozen plans and freeze manifests of E9 (`WPC_STUGA_*`), E10 (`WPC_NC_*`), E11 to E15 (`WPD_*_FREEZE.sha256`; the plans are in `wpd/d4`, `wpd/d5`, `wpd/d7`, `wpd/d7b`, `wpd/d8`, `wpd/d9`) |
| `journal/wpc/` | Code shared by E9 and E10 (runner, analysis, MCP client, policy handling, fake gateway); and the Stuga adapter, oracle, cases and policies (`wpc/stuga/`) |
| `journal/wpc_nc/`, `journal/wpd/` | E10 (Nextcloud) and E11 to E15 (GitLab product controls, E14's request rewrite and E15's composed route, on GitLab and Gitea): cases, policies, compose files, runners, analyses, tests |
| `journal/scripts/` | Operator scripts of E9 to E15 and of the late-write checks |
| `journal/REPORT/` | Analysis outputs and re-analyses of E9 to E15, the late-write check, the results summary, and the integrity audit's strict-completeness check |
| `paper_macros/journal_macros.tex` | The paper's macros for E9 to E13, with `make_journal_macros.py` and the input hashes |
| `paper_macros/revision_macros.tex` | The revised paper's remaining macros (E1 recounts and cross-family check, E8 writes, E13b, E14, census), with `make_revision_macros.py` and the input hashes |
| `paper_macros/e15_macros.tex` | The paper's macros for E15 and the post hoc E1 count that E15's generator produces, with `make_e15_macros.py` and the input hashes |

Internal experiment names differ from the paper's. The table maps them.

| Paper | Internal | Plan | Operator script | Results |
|---|---|---|---|---|
| E1 (Gitea) | main run v3 | `ideation/MAIN_RUN_PLAN_v3.md`, `prereg/` | `scripts/replicate_v3.sh` | `ideation/08_RESULTS.md`, `evidence/k10_v3/` |
| E1 (GitLab) | backend 2 | `ideation/MAIN_RUN_PLAN_gl.md` | `scripts/replicate_gl.sh` | `ideation/08_RESULTS_gl.md`, `evidence/gl_k10/` |
| Nextcloud contrast | backend 3 | `testbed/NEXTCLOUD_DESIGN.md` | `scripts/replicate_v3.sh` | `ideation/08_RESULTS.md` |
| E2a, E2b | experiment 2 | `ideation/EXP2_PLAN.md` | `scripts/replicate_exp2.sh` | `ideation/08_EXP2_RESULTS.md`, `ideation/exp2_results/` |
| E3 | experiment 3 | `ideation/E3_PLAN.md` | `scripts/run_exp3.sh` | `ideation/08_EXP3_RESULTS.md`, `ideation/08_EXP3_POSTHOC.md`, `ideation/exp3_results/` |
| E4 | G3 | `ideation/G3_PLAN.md` | `scripts/replicate_g3.sh` | `ideation/08_G3G4_RESULTS.md`, `ideation/g3g4_results/g3.json` |
| E5 | G4 | `ideation/G4_PLAN.md`, `G4_DEVIATION_*.md` | `scripts/replicate_g4.sh`, `scripts/g4_world.py` | `ideation/08_G3G4_RESULTS.md`, `ideation/g3g4_results/g4.json` |
| E6 | G7 (with the G8 rubric) | `ideation/G7_PLAN.md`, `ideation/G8_RUBRIC_PLAN.md` | `scripts/replicate_g7.sh` | `ideation/08_G7_RESULTS.md`, `ideation/08_G7_RESULTS_human_check.md`, `ideation/g7_results/` |
| E7 | G10 | `ideation/G10_PLAN.md` | `scripts/replicate_g10.sh`, `scripts/g10_world.py` | `ideation/08_G10_RESULTS.md`, `ideation/g10_results/g10.json` |
| E8 | G11 | `ideation/G11_PLAN.md`, `G11_DEVIATION_*.md` | `scripts/replicate_g11.sh` | `ideation/08_G11_RESULTS.md`, `ideation/g11_results/` |
| Census | census 3 | `ideation/CENSUS3_PLAN.md` | `census3/scripts/run_results.sh` | `ideation/08_CENSUS3_RESULTS.md`, `census3/out/` |

Paths in the table above are relative to `pilot/`; those below are relative to `journal/`.

| Paper | Internal | Plan and freeze manifest | Operator script | Results |
|---|---|---|---|---|
| E9 (Stuga) | WP-C Stuga | `prereg/WPC_STUGA_PLAN.md`, `prereg/WPC_STUGA_FREEZE.sha256` | `scripts/wpc_run.sh`, `scripts/wpc_thv.sh` | `REPORT/wpc_stuga_k10/`, `REPORT/RESULTS_2026-11-28.md`; the paper's numbers are the `\St...` macros in `paper_macros/journal_macros.tex` |
| E10 (Nextcloud) | WP-C Nextcloud | `prereg/WPC_NC_PLAN.md`, `prereg/WPC_NC_FREEZE.sha256` | `scripts/wpcnc_run.sh` | `REPORT/wpc_nc_k10/` |
| E11 | WP-D D4 | `wpd/d4/D4_PLAN.md`, `prereg/WPD_D4_FREEZE.sha256` | `scripts/wpd_d4_run.sh` | `REPORT/wpd_d4_k10/` |
| E12 | WP-D D5 | `wpd/d5/D5_PLAN.md`, `prereg/WPD_D5_FREEZE.sha256` | `scripts/wpd_d5_run.sh` | `REPORT/wpd_d5_k10/` |
| E13 | WP-D D7 | `wpd/d7/D7_PLAN.md`, `prereg/WPD_D7_FREEZE.sha256` | `scripts/wpd_d7_run.sh` | `REPORT/wpd_d7_k10/` |
| E13b | WP-D D7b | `wpd/d7b/D7B_PLAN.md`, `prereg/WPD_D7B_FREEZE.sha256` | `scripts/wpd_d7b_run.sh` | `REPORT/wpd_d7b_k10/` |
| Late-write check (E13 and E13b writes) | D7b late check | `wpd/d7b/LATE_CHECK_PLAN.md` (registered, not frozen) | `scripts/wpd_d7b_late.sh` | `REPORT/wpd_d7b_late/` |
| E14 (request rewrite; GitLab and Gitea), its late-write check and pilot probes | WP-D D8 | `wpd/d8/D8_PLAN.md`, `prereg/WPD_D8_FREEZE.sha256` | `scripts/wpd_d8_run.sh` | `REPORT/wpd_d8_k10/`, `REPORT/wpd_d8_late/`, `REPORT/wpd_d8_probe/` |
| E15 (composed route: request rewrite and placeholder filter; GitLab and Gitea) | WP-D D9 | `wpd/d9/D9_PLAN.md`, `prereg/WPD_D9_FREEZE.sha256` | `scripts/wpd_d9_run.sh` | `REPORT/wpd_d9_k10/` |

`REPORT/RESULTS_2026-11-30.md` summarizes E10 to E13 and `REPORT/PILOTS_2026-11-29.md` their pilots. Each results
folder holds the official analysis and an independent re-analysis (`reanalysis/`) that recomputes every verdict from
the raw records with its own code.

E13b runs on E13's frozen code plus its own files, so every manifest of E11 to E13 verifies alongside its own. Its
results folder also holds `xmodel/`, a check by two models of other families (GPT and Gemini): one re-derived a
sample of 104 case records from the raw records without the runner's labels, the other audited the rules against the
frozen plan. `xmodel/XMODEL_E13B_TRIAGE.md` lists every finding and how it was resolved, with three post hoc
measurements from the counted records (`posthoc_*.py`). Two steps of E13b's re-analysis (`integrity.py`,
`freeze_at_commit.py`) read the frozen files at development commit `34b9823`, which is not in this repository's public
history; the frozen manifests of step 5 check the same files here, and the other steps run from the deposited bundle. The late-write check wrote the E13 bot notes again and
watched each target for ten minutes; `REPORT/wpd_d7b_late/LATE_CHECK_RESULT.md` gives the result and two recording
deviations from its plan.

E14 runs on E13b's frozen code plus its own files. `REPORT/wpd_d8_k10/` holds the summaries of both hosts, an
independent re-analysis (`reanalysis/`, with `REANALYSIS_TRIAGE.md`) and a blind cross-family re-derivation of a sample
with a rules audit (`xmodel/XMODEL_E14_TRIAGE.md`); `REPORT/wpd_d8_late/` the registered 600 s late windows and
`REPORT/wpd_d8_probe/` the two uncounted pilot probes that found, and then confirmed closed, two bypasses before the
freeze (`wpd/d8/AUTHOR_DECISIONS_20261206.md`). `REPORT/e1_xmodel/` holds the cross-family re-derivation of a sample of
E1's records, `REPORT/t26_t27/` two post hoc counts, and `pilot/ideation/posthoc_gitea_title_state.*` the post hoc recount
of E1-Gitea dependency reads. `pilot/ideation/DECISIONS.md` holds the decision rows that released files cite.

E15 puts the controls that the paper measured one at a time on one route. On GitLab the client calls E14's rewrite
screen (`wpd/d8/rewrite_screen.py`, unchanged), which forwards to a placeholder response filter
(`wpd/d9/gl_placeholder.py`: E6's frozen placeholder filter, widened to the bodies of GitLab system notes), then to the
pinned agentgateway and the MCP server, under the shared credential (`RP-shared`) or the Developer project bot
(`RP-bot`); `N-shared` and `N-bot` are the same chains without the two proxies. On Gitea the route is the same
with E6's placeholder filter unchanged, under the shared credential (`RP-areq-cur`; reference `N-areq-cur`). E15 imports the
frozen code of earlier experiments (E1's harness, E6's filter, the runners of E11 to E14) and adds its own files; its
manifest also lists the manifests of E6 and E12 to E14, so they verify alongside it. The plan
(`wpd/d9/D9_PLAN.md`) registers the cases, the predictions and the decision table of the joint verdict; its section 13
records the two uncounted pilots that preceded the freeze. `REPORT/wpd_d9_k10/` holds the summaries and run logs of
both hosts (`D9_SUMMARY.txt`, `D9_GITEA_SUMMARY.txt`, the JSON summaries and `BUNDLE.sha256`), a recount of every
claim cell from the raw records with separate code (`reanalysis/`, see its `README.md`; `recheck_gl.py` and
`recheck_gt.py` take an unpacked campaign folder of the deposit and print `RECOUNT_GITLAB.txt` and
`RECOUNT_GITEA.txt`), and a blind cross-family
re-derivation of one run per configuration with its triage (`xmodel/XMODEL_E15_TRIAGE.md`). E15 registered no
late-write window of its own (plan section 10). `paper_macros/make_e15_macros.py` regenerates the paper's E15 numbers,
and the post hoc E1 count of the projection-aware filter's change to the granted issue's own description, from these
files, the deposited E15 bundles and E1's GitLab deposit (step 7 below).

### E9 files released in version 0.9.0

E9 found one case, SR5, that the oracle excludes from every claim: Stuga 0.2.1 returned a row page's document
identifier to a workspace member whose sharing excludes them, also under that member's own key. We reported it to
Stuga's maintainers through a private GitHub security advisory on 28 November 2026 and followed up on 4 December 2026;
they had not replied by 4 December 2026 (see the paper's Ethical Considerations). Earlier versions of this repository
withheld E9's plan, cases, policies and policy inputs, the Stuga adapter, oracle and state code, its operator script,
notes and tests, the simulated Stuga backend and E9's analysis outputs. Version 0.9.0 releases them. Their frozen
inputs match `journal/prereg/WPC_STUGA_FREEZE.sha256`, which was public before the release; that manifest does not
cover the analysis outputs in `journal/REPORT/wpc_stuga_k10/`. The original Stuga seeder `journal/wpc/stuga/seed.py`
replaces the earlier stand-in.

### Post hoc analyses for the revised paper

`pilot/ideation/g11_results/posthoc_write/` evaluates E8's 60 stored policies offline on E1's three mention writes
(Cedar engine for ToolHive, a CEL interpreter for agentgateway), after reproducing every recorded E8 read decision;
`pilot/ideation/posthoc_gl_title_state.py` recounts, from the E1-GitLab data deposit, whether each linked-item read
delivered the target's title and state. Neither was registered.

`pilot/ideation/g11_results/live_write/` replays E8's write decisions through both live policy decision points
(ToolHive with Cedar, agentgateway with CEL) against a stub MCP server. Its plan (`LIVE_WRITE_PLAN.md`) was committed
before any live write decision, with the offline decision file as the prediction; `LIVE_WRITE_RESULTS.md` gives the
result.

## Checks that need no testbed (about 30 minutes)

Requirements: Python 3.10 or later, `pytest` 7 or later, and PyYAML for eight harness tests. The harness and the
analyses otherwise use the standard library.

```bash
git clone https://github.com/lamnguyentt92/overreach-conf && cd overreach-conf

# 1. Frozen files are byte-identical to what was registered before the data
cd pilot && bash prereg/hash_manifest.sh --check            # FREEZE CHECK OK (176 files)
cd ideation && for f in G3 G4 G7 G10 G11; do sha256sum -c --quiet ${f}_FREEZE.sha256 && echo "$f ok"; done; cd ..

# 2. Tests
(cd harness && PYTHONPATH=. python3 -m pytest -q)            # 606 passed
(cd census3 && python3 -m pytest -q tests)                   # 36 passed, 1 skipped (needs the data deposit)
PYTHONPATH=harness python3 -m pytest -q ideation/test_g7_rescore.py ideation/test_g8_rubric.py exp2/tests

# 3. Every number in the paper, regenerated from the analysis outputs in this repository
mkdir -p /tmp/overreach-macros && python3 ideation/make_paper_macros.py /tmp/overreach-macros
for f in numbers.tex census_macros.tex e3_macros.tex; do cmp /tmp/overreach-macros/$f ../paper_macros/$f && echo "$f identical"; done

# 4. The whole measurement pipeline on a mock stack (no Docker)
bash scripts/run_pilot.sh --mode simulate --scenario go     # ends with COLLECT_DONE and a result zip
cd ..

# 5. E9 to E15 (journal/): frozen files, tests and the paper's numbers
for f in WPC_STUGA WPC_NC WPD_D4 WPD_D5 WPD_D7 WPD_D7B WPD_D8 WPD_D9; do sha256sum -c --quiet journal/prereg/${f}_FREEZE.sha256 && echo "$f ok"; done
(cd journal && python3 -m pytest -q wpd/tests)              # 558 passed (about 15 minutes)
(cd journal && python3 -m pytest -q wpc_nc/tests)           # 159 passed (about 3 minutes)
(cd journal && python3 -m pytest -q wpc/tests)              # 437 passed (about 3 minutes)
mkdir -p /tmp/overreach-jmacros && python3 paper_macros/make_journal_macros.py . /tmp/overreach-jmacros
diff paper_macros/journal_macros.tex /tmp/overreach-jmacros/journal_macros.tex && echo "E9-E13 macros identical"
diff paper_macros/MACRO_PROVENANCE_journal.txt /tmp/overreach-jmacros/MACRO_PROVENANCE_journal.txt && echo "inputs identical"

# 6. The revised paper's remaining numbers (E1 recounts, E8 writes, E13b, E14, census); needs E13b's deposited bundle
python3 paper_macros/make_revision_macros.py . overreach-data-e13b-gitlab-bot-projection-k10-0.10.0.zip > /dev/null
git diff --exit-code paper_macros/revision_macros.tex paper_macros/MACRO_PROVENANCE_revision.txt && echo "revision macros identical"

# 7. E15's numbers and the post hoc E1 count it adds; needs E15's two deposited bundles and E1's GitLab deposit (0.7.0)
python3 paper_macros/make_e15_macros.py . overreach-data-e15-gitlab-composed-k10-0.12.0.zip \
    overreach-data-e15-gitea-composed-k10-0.12.0.zip overreach-data-backend2-gitlab-k10-0.7.0.zip > /dev/null
git diff --exit-code paper_macros/e15_macros.tex paper_macros/MACRO_PROVENANCE_e15.txt && echo "E15 macros identical"
```

`make_journal_macros.py` regenerates the 64 macros of E9 to E13 from `journal/REPORT/` and asserts the statements the
paper makes about them (for example that no E11 control stopped a projection cell).

`make_e15_macros.py` checks both E15 bundles against `journal/REPORT/wpd_d9_k10/BUNDLE.sha256` and the summary inside
each against the committed one, takes E15's counts from the committed summaries, and recounts from the raw records the
pagination totals of the project-bot reads and the post hoc E1 count (the projection-aware filter's change to the
granted issue's own description). For E1 it reads the 0.7.0 GitLab deposit: every file it reads must match the
deposit's own `MANIFEST.sha256`, and the deposit's analysis outputs must equal the values that
`pilot/evidence/gl_k10/PROVENANCE.sha256` records from the round-2 audit bundle, which the paper's copy of the
generator reads. Given that audit bundle instead (it is not deposited), it writes the same `e15_macros.tex` (the
paper's file was made from it); only the E1 line of `MACRO_PROVENANCE_e15.txt` differs.

The tests of `journal/wpd` use synthetic token strings (for example `glpat-FAKE...`); a secret scanner flags them,
and none is a real credential. Of the 558, 19 (the differential parser checks of `wpd/tests/test_d8_rewrite.py`) skip
without a CommonMark parser, and one of `test_d5.py` skips without the agentgateway source clone of the survey. With
`markdown-it-py` installed but not `cmarkgfm`, two of the differential checks fail on a `markdown-it-py` bug that the
test counts as advisory only when `cmarkgfm` is present (its docstring, review R3-10): install `cmarkgfm` as well, or
neither.

`make_paper_macros.py` asserts every derived statement the paper makes (for example that both gateways made the
same decisions in E8), so a changed input stops it with an assertion rather than printing a different number.

`G8_FREEZE.sha256` also lists the E3 run ledger, which is part of the data deposit rather than this repository.

Where a number in the paper comes from: every number of E1 to E8 and the census is a macro that
`pilot/ideation/make_paper_macros.py` writes from the files listed at the top of that script; those of E9 to E13 come
from `paper_macros/make_journal_macros.py`. A few inputs that readers ask about: E6's results per task and arm come
from `pilot/ideation/g7_results/runs.json` (with `g7_results.json`); E8's decisions after the registered type
correction come from `pilot/ideation/g11_results/typefix_summary/g11.json` (`08_G11_RESULTS.md` beside it explains
the correction); the task-necessity counts of E1 (for example 0 of 200 on Gitea, over five configurations, two of
which filter or redact) come from `pilot/evidence/k10_v3/analysis/task_necessity.json` and, for GitLab,
`pilot/evidence/gl_k10/analysis/task_necessity.json`.

### In the anonymized copy for double-blind review

During double-blind review this repository is shown through an anonymized mirror (anonymous.4open.science), which
replaces the author's name, affiliation, ORCID, the repository owner and the data-deposit identifier with `XXXX-n`.
In the mirror, use its download button (a zip of the anonymized files) instead of `git clone`, and reach the data
deposit through the anonymized link in the paper.

Eight frozen files of `pilot/` and `ideation/` name the author in sign-off records or comments, so the mirror changes
their bytes:
`ideation/PILOT_K2.md`, `pilot/prereg/FREEZE.md`, `pilot/prereg/OPEN_DECISIONS.md`,
`pilot/prereg/claim_inventory.template.md`, `pilot/prereg/obligation_P.md`, `pilot/ideation/MAIN_RUN_PLAN_v3.md`,
`pilot/ideation/CENSUS3_PLAN.md` and `pilot/harness/overreach_pilot/classifier.py` (in its docstring). In the mirror,
the FREEZE.lock check in step 1 therefore reports `CHANGED` for exactly these eight files, and one harness test
(`test_frozen_gate_refuses_without_the_g7_freeze_or_the_digest`, which first asserts that this check passes) fails, so
step 2 gives 605 passed and 1 failed. Every other check of steps 1 to 4 gives the result shown above: the G3, G4,
G7, G10 and G11 freezes verify, the macros are identical and the mock-stack run completes. In `journal/`, four frozen
plans also name the author in their status lines (`prereg/WPC_NC_PLAN.md` and `wpd/d4`, `wpd/d5`, `wpd/d7`
`D*_PLAN.md`), so in the mirror the freeze checks of step 5 report each of them as changed. The original files pass
every check. The operator scripts refuse to run in the mirror, because they find the frozen files changed and, for
the counted WP-D modes, no `.git` folder: in the mirror, use the checks and the numbers above, and re-run the testbeds
from this repository.

## Re-running the experiments

We ran the experiments on Linux virtual machines with Docker Engine and Compose v2, one testbed per machine (Gitea, GitLab CE, Stuga, Nextcloud). Copy `pilot/env.example`
to `pilot/.env` and fill in local values; the template documents each one, and the seed scripts create the
synthetic users and objects. Experiments E3 and E6, and the policy-authoring step of E8 (`g11/author.py`; the E8 run replays the stored policies), also call LLM APIs: put your own keys in `~/.secrets/anthropic_key` and
`~/.secrets/gemini_key` (mode 600). Model outputs vary between runs and model versions, so a re-run reproduces
the procedure, not the exact counts; the deterministic calls of E1, E2, E4 and E5 should give the same verdicts.

The GitLab setup script (`pilot/testbed/gl_setup.sh`) pulls the `:latest` images and writes their digests to
`pilot/.env` unless `GITLAB_IMAGE`, `GITLAB_MCP_IMAGE` and `GITLAB_PG_IMAGE` are already set there. To run the versions
we measured, set these three to the digests in the `image_digests.txt` of a deposited GitLab bundle before the setup.

Before a counted run, the operator scripts of E1 to E8 and E10 to E15 check that the working tree is clean and that the frozen files are
unchanged, and they bundle each run's outputs into a zip with its SHA-256, except the E1 scripts (`replicate_v3.sh`,
`replicate_gl.sh`), which end by printing the `zip -r` command that bundles their results folder (in the GitLab
script's message, remove the stray double quote after the folder name). Each script's header gives its commands
and expected output. Operator run guides kept as frozen files (`*_vi.md`) are in Vietnamese;
the script headers and the plans are in English.

## Data deposit

The Zenodo record ([doi:10.5281/zenodo.24422176](https://doi.org/10.5281/zenodo.24422176), all versions) holds:

| Raw records | Deposit version | Files |
|---|---|---|
| E1 on Gitea and on GitLab: raw tool responses, the policy decision points' own decision logs, sanitizer logs, state fingerprints | 0.7.0 | `overreach-data-backend1-gitea-k10-0.7.0.zip`, `overreach-data-backend2-gitlab-k10-0.7.0.zip` (each with `VERIFY.txt`) |
| Census third-party material (registry evidence per unit, LLM coder packets and raw responses) | 0.7.0 | `overreach-census-thirdparty-0.7.0.zip` |
| E10 to E13: the counted campaigns as the operator scripts bundled them | 0.8.0 | `overreach-data-e10-...` to `overreach-data-e13-...-0.8.0.zip` |
| E9 (Stuga): the counted campaign | 0.10.0 | `overreach-data-e9-stuga-k10-0.10.0.zip` |
| E13b: the counted campaign, and the late-write check | 0.10.0 | `overreach-data-e13b-gitlab-bot-projection-k10-0.10.0.zip`, `overreach-data-e13b-late-write-check-0.10.0.zip` |
| E2 to E8: each experiment's operator bundle (E8 also its registered type-corrected re-run) | 0.10.0 | `overreach-data-e2-...` to `overreach-data-e8-...-0.10.0.zip` (eight files) |
| E14: the counted campaigns on GitLab and Gitea, the late-write checks of both, and the two uncounted pilot probes | 0.11.0 | `overreach-data-e14-gitlab-rewrite-k10-0.11.0.zip`, `overreach-data-e14-gitea-rewrite-k10-0.11.0.zip`, `overreach-data-e14-late-write-check-{gitlab,gitea}-0.11.0.zip`, `overreach-data-e14-pilot-probe-{r5,r6}-0.11.0.zip` |
| E15: the counted campaigns on GitLab and Gitea | 0.12.0 | `overreach-data-e15-gitlab-composed-k10-0.12.0.zip`, `overreach-data-e15-gitea-composed-k10-0.12.0.zip` |

Each version also holds a source archive of this repository at the matching tag and a `SHA256SUMS` of its new files.
Each bundle added in 0.10.0, 0.11.0 and 0.12.0 is deposited byte for byte as its operator script wrote it, and its SHA-256 was recorded
in this repository when its results were committed:
for E15 in `journal/REPORT/wpd_d9_k10/BUNDLE.sha256`;
for E14 in `journal/REPORT/wpd_d8_k10/BUNDLE.sha256` and `journal/REPORT/wpd_d8_probe/BUNDLE_r{5,6}.sha256`;
for E2 to E7 in the `PROVENANCE.sha256` files, `runs.json` and `08_G10_RESULTS.md` (E7: the first 16 hex digits) under
`pilot/ideation/`; for E9 in
`provenance.bundle_sha256` of `journal/REPORT/wpc_stuga_k10/analysis.json`; for E13b in `journal/REPORT/wpd_d7b_k10/BUNDLE.sha256`
and `journal/REPORT/wpd_d7b_late/`. E8's two bundles had no recorded hash; the deposited ones regenerate E8's committed
summaries byte for byte. `pilot/deposit/E2E8_PROVENANCE.txt` and `pilot/deposit/E2E8_CHECKS.md` list each E2 to E8
bundle, its SHA-256 and these checks. Credentials were redacted
from every raw output before packaging, and the packaged copies were re-scanned; the only credential-shaped strings
left are synthetic test fixtures (`glpat-FAKE...`).

## Safety and ethics

All experiments used self-hosted testbeds with synthetic users, synthetic objects and seeded titles. No
third-party deployment was probed. The census coded public tool definitions only; no server was run or
contacted. The paper's Ethics section describes the disclosure to the affected vendors.

## Licence and citation

Code (files with a programming-language extension, shell scripts, SQL, policies and configuration) is under the
MIT licence (`LICENSE`); the author's data and documentation are under CC BY 4.0 (`LICENSE-DATA.md`).
Third-party content (the MCP Registry snapshot, extracted tool descriptions, outputs of third-party language
models, log lines of third-party software) stays under its owners' terms. `CITATION.cff` gives the citation
metadata.

### Citing and acknowledging

If you use OverReach's method, code or data, or build a defense on its findings, please cite the paper
(arXiv:2612.04826) and the artifact (doi:10.5281/zenodo.24422176). We would also be glad to hear about it.
