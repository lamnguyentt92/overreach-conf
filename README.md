# OverReach: artifact

Code, frozen pre-registrations, analysis outputs and the paper-number pipeline for the paper

> **OverReach: Permitted MCP Tool Calls That Reach Beyond the Grant**
> Nguyen Tran Thanh Lam. Preprint: [arXiv link added on posting].

Raw measurement records that are too large for a Git repository are deposited on Zenodo:
[doi:10.5281/zenodo.24422177](https://doi.org/10.5281/zenodo.24422177).

## What the paper measures

An MCP gateway authorizes each tool call by the tool name and its arguments, for example
`issue_read(method=get_blocked_by)` pinned to issue `u/journal#1`. The backend then decides which related objects
the permitted call returns or changes: the blocker of the issue in another user's private repository, or a
cross-reference that a comment appends to an issue outside the grant. We call such a permitted call an
*over-reach*. This repository holds everything needed to check how the paper's results were produced:

- the measurement harness and the self-hosted testbeds (Gitea, GitLab CE, Nextcloud; ToolHive with Cedar and
  agentgateway with CEL; images pinned by digest);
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

Paths in the table are relative to `pilot/`.

## Checks that need no testbed (about 10 minutes)

Requirements: Python 3.10 or later and `pytest`. The harness and the analyses use the standard library only.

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
```

`make_paper_macros.py` asserts every derived statement the paper makes (for example that both gateways made the
same decisions in E8), so a changed input stops it with an assertion rather than printing a different number.

`G8_FREEZE.sha256` also lists the E3 run ledger, which is part of the data deposit rather than this repository.

### In the anonymized copy for double-blind review

During double-blind review this repository is shown through an anonymized mirror (anonymous.4open.science), which
replaces the author's name, affiliation, ORCID, the repository owner and the data-deposit identifier with `XXXX-n`.
In the mirror, use its download button (a zip of the anonymized files) instead of `git clone`, and reach the data
deposit through the anonymized link in the paper.

Eight frozen files name the author in sign-off records or comments, so the mirror changes their bytes:
`ideation/PILOT_K2.md`, `pilot/prereg/FREEZE.md`, `pilot/prereg/OPEN_DECISIONS.md`,
`pilot/prereg/claim_inventory.template.md`, `pilot/prereg/obligation_P.md`, `pilot/ideation/MAIN_RUN_PLAN_v3.md`,
`pilot/ideation/CENSUS3_PLAN.md` and `pilot/harness/overreach_pilot/classifier.py` (in its docstring). In the mirror,
the FREEZE.lock check in step 1 therefore reports `CHANGED` for exactly these eight files, and one harness test
(`test_frozen_gate_refuses_without_the_g7_freeze_or_the_digest`, which first asserts that this check passes) fails, so
step 2 gives 605 passed and 1 failed. Every other check gives the result shown above: the G3, G4, G7, G10 and G11
freezes verify, the macros are identical and the mock-stack run completes. The original files pass every check.

## Re-running the experiments

We ran every experiment on one Linux virtual machine with Docker Engine and Compose v2. Copy `pilot/env.example`
to `pilot/.env` and fill in local values; the template documents each one, and the seed scripts create the
synthetic users and objects. Experiments E3, E6 and E8 also call LLM APIs: put your own keys in `~/.secrets/anthropic_key` and
`~/.secrets/gemini_key` (mode 600). Model outputs vary between runs and model versions, so a re-run reproduces
the procedure, not the exact counts; the deterministic calls of E1, E2, E4 and E5 should give the same verdicts.

Before a counted run, the operator scripts of E1 to E8 check that the working tree is clean and that the frozen files are
unchanged, and they bundle each run's outputs into a zip with its SHA-256. Each script's header gives its commands
and expected output. Operator run guides kept as frozen files (`*_vi.md`) are in Vietnamese;
the script headers and the plans are in English.

## Data deposit

The Zenodo record holds the raw per-run records of E1 on both backends (raw tool responses, the policy decision
points' own decision logs, sanitizer logs and state fingerprints), the third-party census material kept out of
this repository (registry evidence per unit, the packets given to the LLM coders and their raw responses), and a
source archive of this repository. Credentials were redacted from every raw output before packaging, and the
packaged copies were re-scanned. Each backend zip carries a `VERIFY.txt` with the commands that re-run the
analyses over it.

## Safety and ethics

All experiments used self-hosted testbeds with synthetic users, synthetic objects and seeded titles. No
third-party deployment was probed. The census coded public tool definitions only; no server was run or
contacted. The paper's Ethics section describes the disclosure to the affected vendors.

## Licence and citation

Code (files with a programming-language extension, shell scripts, SQL, policies and configuration) is under the
MIT licence (`LICENSE`); the author's data and documentation are under CC BY 4.0 (`LICENSE-DATA.md`).
Third-party content (the MCP Registry snapshot, extracted tool descriptions, outputs of third-party language
models, log lines of third-party software) stays under its owners' terms. Please cite the paper; `CITATION.cff`
gives the metadata.
