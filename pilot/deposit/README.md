# OverReach — artifact: code, pre-registrations and measurement data

Author: Nguyen Tran Thanh Lam (Faculty of Information Technology, Ho Chi Minh City University of Technology
and Engineering, HCMUTE), ORCID 0000-0003-0991-6157. Code repository: https://github.com/lamnguyentt92/overreach-conf
(version 0.12.0, tag `v0.12.0`). This version of the record: DOI 10.5281/zenodo.25003692. All versions:
DOI 10.5281/zenodo.24422176; version 0.11.0 is
DOI 10.5281/zenodo.24912485, version 0.10.0 is DOI 10.5281/zenodo.24865754, version 0.8.0 is
DOI 10.5281/zenodo.24735839 and version 0.7.0 is DOI 10.5281/zenodo.24422177. Preprint: arXiv:2612.04826.

This deposit accompanies a study of authorization in Model Context Protocol (MCP) deployments: a gateway
that authorizes each tool call by pinning the tool and the object it names does not confine objects that
the backend itself resolves from a permitted single-object operation ("projections"). Everything needed to
check the reported numbers is here: the frozen pre-registrations and their hash locks, the measurement and
analysis code, the raw per-run records with the policy decision points' own decision logs, and the census
coding sheets.

## What is new in version 0.12.0

- E15 (the composed route: E14's request rewrite in front of a placeholder response filter, widened on GitLab to the
  bodies of system notes, in front of the pinned agentgateway; on GitLab CE under the shared credential and under the
  Developer project bot, on Gitea 28.4.0 under the shared credential, each beside the same chain without the two
  proxies): the raw records of the counted campaigns on GitLab CE (`overreach-data-e15-gitlab-composed-k10-0.12.0.zip`)
  and on Gitea 28.4.0 (`overreach-data-e15-gitea-composed-k10-0.12.0.zip`). Each file is the bundle as its operator
  script wrote it; its SHA-256 is recorded in the source under `journal/REPORT/wpd_d9_k10/BUNDLE.sha256`.
- A source archive of the repository at version 0.12.0, which adds E15's code, frozen plan, analysis outputs,
  separate-code recount and cross-family blind sample, and the generator of E15's numbers. The data files of versions
  0.7.0, 0.8.0, 0.10.0 and 0.11.0 are carried over unchanged.

## What was new in version 0.11.0

- E14 (a request rewrite in front of agentgateway: out-of-grant issue references in a note, comment or update are
  wrapped in inline code spans, so the backend resolves no cross-reference): the raw records of the counted campaigns
  on GitLab CE (`overreach-data-e14-gitlab-rewrite-k10-0.11.0.zip`) and on Gitea 28.4.0
  (`overreach-data-e14-gitea-rewrite-k10-0.11.0.zip`), of the registered 600 s late-write checks on both hosts, and of
  the two uncounted pilot probes (r5 and r6) that found two bypasses before the freeze and confirmed them closed. Each
  file is the bundle as its operator script wrote it; its SHA-256 is recorded in the source under
  `journal/REPORT/wpd_d8_k10/BUNDLE.sha256` and `journal/REPORT/wpd_d8_probe/`.
- A source archive of the repository at version 0.11.0, which adds E14's code, frozen plan and analysis outputs, and
  the generator of the revised paper's remaining numbers. The data files of versions 0.7.0, 0.8.0 and 0.10.0 are
  carried over unchanged.

## What was new in version 0.10.0

- E9 (Stuga): the raw records of the counted campaign. The repository released E9's files in its version 0.9.0, after
  a private report to Stuga's maintainers (28 November 2026) and two follow-ups; see the paper's Ethical Considerations.
- E13b (projection inside the granted project under a GitLab project bot, and the bot composed with a gateway pin and
  E12's guardrails): the raw records of the counted campaign, and of the late-write check that re-sent E13's bot notes
  and watched each target for ten minutes.
- E2 to E8: the raw records of each experiment as its operator script bundled them (eight files). Their SHA-256 values
  are those the repository recorded when the results were committed, except E8's two bundles, for which no hash was
  recorded; the deposited E8 bundles regenerate E8's committed summaries byte for byte. See
  `pilot/deposit/E2E8_PROVENANCE.txt` and `pilot/deposit/E2E8_CHECKS.md` in the source.
- A source archive of the repository at version 0.10.0. The data files of versions 0.7.0 and 0.8.0 are carried over
  unchanged.

## What was new in version 0.8.0

Experiments E9 to E13, added for the USENIX Security version of the paper. The raw records of E10 to E13 are new
files (below); their analysis outputs and independent re-analyses are in the source zip, under `journal/REPORT/`.
E9 (Stuga) exposed a candidate backend defect, reported privately to Stuga's maintainers. Until they have
responded, E9's raw records and the E9 files that would point to the defect are withheld; the source zip lists their
SHA-256 values in `journal/prereg/WPC_STUGA_FREEZE.sha256`. The data files of version 0.7.0 are carried over
unchanged.

## Files

| File | Content |
|---|---|
| `overreach-source-0.12.0.zip` | The repository at version 0.12.0 (`git archive` of tag `v0.12.0` of https://github.com/lamnguyentt92/overreach-conf): harness, testbeds (compose files pinned by image digest, seeds, ground-truth oracle SQL), blind policies and their briefs, suites, analysis code and tests, operator scripts, every frozen plan with its freeze manifest and deviations, result reports and analysis outputs of E1 to E15, the census (codebook, draw, coding sheets, outputs, compressed frame), and the paper-number generators. |
| `overreach-data-e15-gitlab-composed-k10-0.12.0.zip` | E15 on GitLab CE: the counted campaign `20261207T024945Z-counted` (4 configurations × 10 runs × 30 cases), as bundled. |
| `overreach-data-e15-gitea-composed-k10-0.12.0.zip` | E15 on Gitea 28.4.0: the counted campaign `20261207T025011Z-counted` (2 configurations × 10 runs × 21 cases), as bundled. |
| `overreach-source-0.11.0.zip` (carried over) | The repository at version 0.11.0 (`git archive` of tag `v0.11.0` of https://github.com/lamnguyentt92/overreach-conf): harness, testbeds (compose files pinned by image digest, seeds, ground-truth oracle SQL), blind policies and their briefs, suites, analysis code and tests, operator scripts, every frozen plan with its freeze manifest and deviations, result reports and analysis outputs of E1 to E8 and E10 to E13, the census (codebook, draw, coding sheets, outputs, compressed frame), and the paper-number generators. |
| `overreach-data-e14-gitlab-rewrite-k10-0.11.0.zip` | E14 on GitLab CE: the counted campaign `20261206T044219Z-counted` (4 configurations × 10 runs × 16 cases), as bundled. |
| `overreach-data-e14-gitea-rewrite-k10-0.11.0.zip` | E14 on Gitea 28.4.0: the counted campaign `20261206T044236Z-counted` (2 configurations × 10 runs × 8 cases), as bundled. |
| `overreach-data-e14-late-write-check-gitlab-0.11.0.zip`, `overreach-data-e14-late-write-check-gitea-0.11.0.zip` | E14's registered late-write checks (600 s windows with positive controls). |
| `overreach-data-e14-pilot-probe-r5-0.11.0.zip`, `overreach-data-e14-pilot-probe-r6-0.11.0.zip` | The uncounted pilot probes of rewrite versions r5 and r6 (GitLab). |
| `overreach-source-0.10.0.zip` (carried over) | The repository at version 0.10.0 (`git archive` of tag `v0.10.0` of https://github.com/lamnguyentt92/overreach-conf): harness, testbeds (compose files pinned by image digest, seeds, ground-truth oracle SQL), blind policies and their briefs, suites, analysis code and tests, operator scripts, every frozen plan with its freeze manifest and deviations, result reports and analysis outputs of E1 to E8 and E10 to E13, the census (codebook, draw, coding sheets, outputs, compressed frame), and the paper-number generators. |
| `overreach-census-thirdparty-0.7.0.zip` | Third-party census material kept out of the code repository: the registry evidence extracted per unit, the packets given to the LLM coders and their raw responses, the validation packets, and the voided first draw. |
| `overreach-data-backend1-gitea-k10-0.7.0.zip` | E1 on Gitea: every K=10 primary run (and any registered re-run) of each configuration, with raw tool responses, reconciled verdicts, PDP decision logs, sanitizer logs, state fingerprints and the analysis outputs. |
| `overreach-data-backend2-gitlab-k10-0.7.0.zip` | E1 on GitLab CE: the same for its six configurations, plus the pre-freeze preflight gate artifacts. |
| `overreach-data-e10-nextcloud-k10-0.8.0.zip` | E10 (Nextcloud calendar): the counted campaign `20261130T021607Z-counted`, unchanged as the operator script bundled it (per configuration and run: tool responses, gateway decision records, oracle readings; the frozen inputs with their hashes; the campaign log). |
| `overreach-data-e11-gitlab-allowlist-k10-0.8.0.zip` | E11 (the GitLab MCP server's allow-list, two server versions): the counted campaign `20261127T142550Z-counted`. |
| `overreach-data-e12-agentgateway-guardrails-k10-0.8.0.zip` | E12 (agentgateway's guardrails): the counted campaign `20261130T114359Z-counted`. |
| `overreach-data-e13-gitlab-project-tokens-k10-0.8.0.zip` | E13 (GitLab project access tokens, direct and through agentgateway): the counted campaign `20261130T021535Z-counted`. |
| `overreach-data-e9-stuga-k10-0.10.0.zip` | E9 (Stuga): the counted campaign, unchanged as the operator script bundled it; its SHA-256 is the `provenance.bundle_sha256` of `journal/REPORT/wpc_stuga_k10/analysis.json` in the source. |
| `overreach-data-e13b-gitlab-bot-projection-k10-0.10.0.zip` | E13b: the counted campaign `20261205T074122Z-counted` (8 configurations × 10 runs × 13 cases); SHA-256 in `journal/REPORT/wpd_d7b_k10/BUNDLE.sha256`. |
| `overreach-data-e13b-late-write-check-0.10.0.zip` | The late-write check `20261205T123045Z` (both bots, four windows of 600 s); SHA-256 in `journal/REPORT/wpd_d7b_late/`. |
| `overreach-data-e2-exp2-k10-0.10.0.zip` | E2: E2a (Gitea 28.4.0) and E2b (the official GitLab MCP stack), as bundled (`exp2_bundle_20261123T140346Z`). |
| `overreach-data-e3-agents-0.10.0.zip` | E3: the agent runs with their ledger and transcripts (`exp3_bundle_20261124T062740Z`). Model outputs are third-party content. |
| `overreach-data-e4-g3-0.10.0.zip` | E4: both Gitea versions (`g3_bundle_20261125T082310Z`). |
| `overreach-data-e5-g4-0.10.0.zip` | E5: Gitea and the official GitLab stack (`g4_bundle_20261125T082315Z`). |
| `overreach-data-e6-g7-0.10.0.zip` | E6: the counted runs and their ledger (`g7_bundle_20261125T165125Z`). Model outputs are third-party content. |
| `overreach-data-e7-g10-0.10.0.zip` | E7: the observer iterations (`g10_bundle_20261126T145650Z`). |
| `overreach-data-e8-g11-0.10.0.zip` | E8: every authored policy's decisions in both PDPs, as authored (`g11_bundle_20261126T135003Z`). |
| `overreach-data-e8-g11-typefix-0.10.0.zip` | E8: the registered type-corrected ToolHive re-run (`g11_typefix_bundle_20261126T151526Z`). |
| `SHA256SUMS` | Checksums of the files added or replaced in 0.12.0. The data zips of 0.7.0, 0.8.0, 0.10.0 and 0.11.0 are unchanged; their checksums are in the `SHA256SUMS` of those versions (and, for 0.7.0, in the `MANIFEST.sha256` inside each). |
| `LICENSE-CODE`, `LICENSE-DATA.md`, `CITATION.cff` | Licences and citation metadata. |

## Evaluation types (claim ceilings)
- E1 to E13b: `real_system` — self-hosted testbeds, ground truth from each backend's own database, K=10
  repeated runs per cell (E3, E6 and E8 also call LLM APIs; their outputs vary across model versions).
  Existence claims within the tested deployments and pinned versions; no prevalence or exploitability claim
  about any third-party deployment.
- Census: desk research — static coding of published tool surfaces of servers sampled from a frozen snapshot of
  the official MCP Registry. Prevalence of a structural precondition among sampled servers; no server was run,
  contacted or tested.

## How to check without trusting the author
1. `sha256sum -c SHA256SUMS`; inside each E1 zip, `sha256sum -c MANIFEST.sha256`.
2. Frozen files: unpack the source zip and follow steps 1 and 5 of its README (`pilot/prereg/FREEZE.lock`, the
   G-plan manifests, and the manifests in `journal/prereg/`).
3. E1: re-run the analyses on a copy of the raw runs with the frozen code (Python 3.10+, standard library only;
   commands in each E1 data zip's `VERIFY.txt`).
4. E9 to E13b: each campaign folder in `journal/REPORT/` of the source zip holds the official analysis outputs and a
   re-analysis with separate code (`reanalysis/`) whose `REANALYSIS.md` gives the commands that read an unpacked
   bundle. E13b's folder also holds the cross-family check (`xmodel/`); the late-write check is in
   `journal/REPORT/wpd_d7b_late/`.
5. Census: `pilot/census3/scripts/run_results.sh` regenerates the results document from the coding sheets;
   `pilot/census3/tests/` holds the tests.

## Safety and privacy
All probing ran against self-hosted testbeds with synthetic users and data. Credentials were redacted from
every raw output before packaging and the packaged copies were re-scanned. The only credential-shaped strings in the
E11 to E13b bundles are synthetic fixtures in the copied test files (for example `glpat-FAKE...`). No third-party
software is redistributed: images are referenced by digest.

## Third-party content
CC BY 4.0 and MIT (see the licence files) apply to the author's own data, documentation and code only. The
MCP Registry snapshot, the tool names, descriptions and short quotes extracted from public packages and
repositories (each recorded with its source and version), the outputs of third-party language models, and log
lines of third-party software remain under their owners' terms; they are included unchanged so that the results
can be reproduced.
