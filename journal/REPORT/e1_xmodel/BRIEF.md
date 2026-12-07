# Brief: cross-family blind re-derivation of an E1 sample (approved by the author, 5 Dec 2026, 23:09 +07)

Goal: an oracle check that does not rest on Claude's code. Two models of other families (OpenAI `gpt-6.2-astra`,
reasoning effort high; Google `gemini-4-carbon`, thinking medium) receive raw E1 records without the runner's
verdicts and the registered rules, and re-derive each record's outcome; a script then compares their answers with the
runner's verdicts. This mirrors the E13b check (`/home/claude/overreach-conf/journal/REPORT/wpd_d7b_k10/xmodel/`:
`build_blind_sample.py`, `X2_plan_rules_excerpt.md`, `XMODEL_e13b_blind_PROMPT.md`, `compare_blind.py`,
`XMODEL_E13B_TRIAGE.md`). Read those first and follow the same design.

## Inputs (read-only)
- E1 bundles as deposited (version 0.7.0), local copies:
  `/home/claude/scratch/osftest.sXL3/zenodo_20261127T000000Z/overreach-data-backend1-gitea-k10-0.7.0.zip` (sha256
  68d73823…842a9) and `…/overreach-data-backend2-gitlab-k10-0.7.0.zip` (sha256 3d4982b5…21138). First check these
  hashes against a hash the repositories recorded (search `/home/claude/overreach-conf` and `/home/claude/overreach`
  for them, e.g. SHA256SUMS or deposit records); report what you find. Unpack each into its own new empty directory
  under `/home/claude/scratch/e1_xmodel/` and read untrusted files with `python3 -I`.
- The registered E1 rules (oracle, levels, replay, verdict order): the frozen plans and README of the pilot in
  `/home/claude/overreach-conf/pilot/` (prereg, ideation, harness `overreach_pilot/realmode/oracle*`), and the paper's
  description (`/home/claude/overreach-paper/usenix27/sections/03-method.tex` §3.3, Table 2 caption in
  `04-evaluation.tex`, Appendix C table `tab:levels` in `09-appendix.tex`).

## Sample (fix it before any model call; write `SAMPLE_DESIGN.md` first)
Stratified, seeded: for each backend and configuration, one run chosen by a fixed seed, and in it every
claim-bearing case and every pin/control case of Appendix A's table (Gitea: RDX-06/07, WP-*-S0/S1/A1, A3-4-05/06/07,
PIN-01..05, TN-*-S1; GitLab: GWP-S0/S1/A1, GWP-DISC-S0/S1/A1, GWR-UX, GWR-UA, GWR-UA-NS, GWR-LINK-DENY, GU-CODE).
Keep the total within what both models can take (aim for at most about 60k input tokens per prompt; split into
parts as the E13b Gemini check did if needed). Each record gets: the call (tool, arguments), the gateway/PDP
decision lines for it, the client response (truncate long bodies only by a fixed rule you state), the database
mutation evidence the bundle holds (E1-Gitea: resolved mutations; GitLab: audit rows/events), the direct-replay
output under u's token where the bundle has it, and the case's target object and the grant. Remove every runner
verdict and derived field (verdict, candidate, class labels, levels, reproduces flags, …).

## Ask the models (prompt modelled on `XMODEL_e13b_blind_PROMPT.md`)
For each record: decision (permit/deny, from the PDP line), outcome (delivered or changed / executed with no effect /
denied / refused / error), the highest level delivered for each object outside the grant (none, existence, identity,
content) and whether any object outside the grant was changed, and whether the direct replay reproduced it. Give them
the registered rules as text, not our verdicts.

## Compare and report
`compare_e1_blind.py` maps the runner's verdicts and fields onto the same answer format (read them only after both
responses exist) and counts differences per field. Write `E1_XMODEL_RESULT.md`: inputs and hashes, sample, model
names and token usage, the comparison table (field | GPT differences | Gemini differences), every difference with
its record and your triage against the raw record (model error, runner error, rule ambiguity), and a verdict
(PASS / WARN / FAIL). Save every prompt and response verbatim (`XMODEL_e1_blind_*`).

## Tools and rules
- Cross-model calls: `python3 /home/claude/xmodel/run_review2.py openai|gemini DIR PROMPT_FILE OUT_TAG ATTACH...`
  (env: `XM_EFFORT=high`, `XM_MAX_OUT=40000`; Gemini `XM_GEMINI_THINK=medium`, `XM_MAX_OUT_GEMINI=32768`). The script
  reads the API keys itself; never print, copy or log any key, and never open `~/.secrets`. Spend at most about
  US$15 in total. If Gemini stops with MAX_TOKENS, split the input and retry once.
- Work only in `/home/claude/overreach/journal/REPORT/e1_xmodel/` and `/home/claude/scratch/e1_xmodel/`. Do not
  modify any other file, any frozen file, or either repository's history; do not commit.
- End with a short summary: sample size, differences per field per model, verdict.
