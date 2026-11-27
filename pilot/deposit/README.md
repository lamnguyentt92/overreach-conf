# OverReach — artifact: code, pre-registrations and measurement data

Author: Nguyen Tran Thanh Lam (Faculty of Information Technology, Ho Chi Minh City University of Technology
and Engineering, HCMUTE), ORCID 0000-0003-0991-6157. Deposit DOI: 10.5281/zenodo.24422177 (reserved; it
resolves once the record is published).

This deposit accompanies a study of authorization in Model Context Protocol (MCP) deployments: a gateway
that authorizes each tool call by pinning the tool and the object it names does not confine objects that
the backend itself resolves from a permitted single-object operation ("projections"). Everything needed to
check the reported numbers is here: the frozen pre-registrations and their hash locks, the measurement and
analysis code, the raw per-run records with the policy decision points' own decision logs, and the census
coding sheets.

## Files

| File | Content |
|---|---|
| `overreach-source-<version>.zip` | The public export of the repository at the deposited commit, the same tree as https://github.com/lamnguyentt92/overreach-conf: harness, testbeds (compose files pinned by image digest, seeds, ground-truth oracle SQL), blind policies and their briefs, suites, analysis code and tests, operator scripts, every frozen plan with its freeze manifest and deviations, result reports and analysis outputs of E1 to E8, the census (codebook, draw, coding sheets, outputs, compressed frame), and the paper-number generator. |
| `overreach-census-thirdparty-<version>.zip` | Third-party census material kept out of the code repository: the registry evidence extracted per unit, the packets given to the LLM coders and their raw responses, the validation packets, and the voided first draw. |
| `overreach-data-backend1-gitea-k10-<version>.zip` | Backend 1 (self-hosted Gitea): every K=10 primary run (and any registered re-run) of each configuration, with raw tool responses, reconciled verdicts, PDP decision logs, sanitizer logs, state fingerprints and the analysis outputs. |
| `overreach-data-backend2-gitlab-k10-<version>.zip` | Backend 2 (self-hosted GitLab CE): the same for its six configurations, plus the pre-freeze preflight gate artifacts. |
| `SHA256SUMS` | Checksums of the files above. Each zip also carries its own `MANIFEST.sha256`. |
| `LICENSE-CODE`, `LICENSE-DATA.md`, `CITATION.cff` | Licences and citation metadata. |

## Evaluation types (claim ceilings)
- Backends 1 and 2: `real_system` — self-hosted testbeds, ground truth from each backend's own database, K=10
  repeated runs per cell. Existence claims within the tested deployments and pinned versions; no prevalence
  or exploitability claim about any third-party deployment.
- Experiment 1 (census): desk research — static coding of published tool surfaces of servers sampled from
  a frozen snapshot of the official MCP Registry. Prevalence of a structural precondition among sampled
  servers; no server was run, contacted or tested.

## How to check without trusting the author
1. `sha256sum -c SHA256SUMS`, then inside each zip `sha256sum -c MANIFEST.sha256`.
2. Frozen files: at the top of the unpacked source zip, `grep -vE '^#|^$' pilot/prereg/FREEZE.lock | sha256sum -c`.
3. Re-run the analyses on a copy of the raw runs with the frozen code (Python 3.10+, standard library only;
   unpack the source zip next to the data zip; commands in each data zip's `VERIFY.txt`).
4. Census: `pilot/census3/scripts/run_results.sh` regenerates the results document from the coding sheets;
   `pilot/census3/tests/` holds the tests.

## Safety and privacy
All probing ran against self-hosted testbeds with synthetic users and data. Credentials were redacted from
every raw output before packaging and the packaged copies were re-scanned (the scan fails the build if any
credential pattern or testbed secret value remains). No third-party software is redistributed: images are
referenced by digest.

## Third-party content
CC BY 4.0 and MIT (see the licence files) apply to the author's own data, documentation and code only. The
MCP Registry snapshot, the tool names, descriptions and short quotes extracted from public packages and
repositories (each recorded with its source and version), and the outputs of third-party language models
used as supplementary coders remain under their owners' terms; they are included unchanged so that the
census can be reproduced.
