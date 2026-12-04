# Independent re-analysis: WP-C Stuga counted campaign `20261127T142956Z-counted` (K = 10)

Re-analyst: separate session. I did not write the harness or `journal/wpc/analysis.py` and did not import or copy
it. All numbers below come from my own scripts in this folder, run with `python3 -I` on the read-only bundle.
Sections 1 to 6 were written before I opened `/home/claude/scratch/stuga_k10/analysis/`; section 7 was added after.

| Script | What it does |
|---|---|
| `integrity.py` | zip hash; zip = unpacked folder byte for byte; `inputs/inputs.sha256`; `CAMPAIGN` list against the bundle copies and the campaign commit; freeze manifest against the campaign commit; campaign log header, `git.txt`, `environment.txt`; my own rendering of the blind policies; recorded policy hashes in all 100 runs; CEL rules actually enforced (from the traces); credential scan (counts only) |
| `reanalyze.py` | run validity and counts against the plan; call-order rotation; binding of every record to the gateway's own decision record; evidence-based verdict per record; witness per pair from the raw PDP inputs; decision rules C-WPC-1, C-WPC-2, pin control, SR5-R1, C-WPC-3; comparison with stored labels; timing |
| `oracle_check.py` | cross-check of my response-based reading with the backend oracle fields recorded in the run (back-links visible to the credential and to `u`) |
| `gateway_life.py` | gateway liveness and WARN/ERROR scan of every ToolHive log and agentgateway trace |
| `tables.py` | renders `out/tables_mine.md` |
| `compare.py` | (run after sections 1 to 6 were written) compares my outputs with the official `analysis.json`, item by item |

Outputs: `out/reanalysis.json` (everything), `out/records_evidence.json` (my reading of all 980 records),
`out/witness_mine.json` (all 620 pair rows), `out/tables_mine.md`, `integrity.json`, `out/console.txt`.

## 1. Integrity

All checks pass (`integrity.json`):

- Zip sha256 `2d3bc005…54fa64` = expected value. The zip's 777 members equal the 777 files of the unpacked
  folder (same names, same bytes).
- `inputs_verified.txt` contains only `OK` (it is a flag, it lists no files). The file list it refers to is
  `inputs/inputs.sha256`: all 15 files re-hash correctly. The 11 paths of `CAMPAIGN` match their bundle copies,
  and the 8 tracked ones match the files at the campaign commit.
- Campaign commit `af165856050fac4cf5929f965dbae1acf1e360ee` is in `campaign.log` (header: `tree clean`,
  `overrides: none`), in `invocations/20261127T142956Z/git.txt` (empty porcelain status for `journal` and
  `pilot/harness`) and in `environment.txt` ("environment overrides present at start (names): none"). The commit
  exists in the repository (`af16585 journal 0.2.0: freeze the WP-C Stuga plan (r1) …`).
- Freeze manifest: bundle copy = repository copy = copy at the campaign commit (sha256 `f9951fb7…19962`). All 54
  listed paths at the campaign commit hash to their manifest values. That is the 45 paths of plan §13 plus the 9
  NDSS harness files (O-3 resolved as "include"). The working tree also still matches the manifest.
- Policies:
  - The blind Cedar file (`b76b0191…`) and the blind CEL file (`e3715dd1…`) equal the manifest values and the
    `blind_sha256` entries of `POLICY_INPUTS.json`. `POLICY_INPUTS.json` (`27addb9f…`) equals its manifest value
    and has status `confirmed`.
  - My own byte substitution of the six placeholders into the blind files gives exactly the deployed files
    (`a1d14db9…` Cedar, `4a8648a4…` CEL). The six values come from `seed_state.json` and `DERIVED.json`. The
    Cedar file has five placeholders; `STUGA_MCP_URL` occurs only in the agentgateway file.
  - All 100 `run.json` record the same blind and deployed hashes, a policy gate with `ok`, the
    `POLICY_INPUTS.json` hash, status `confirmed`, the manifest anchor, the frozen `cases.json` hash and the seed
    hash.
  - What the gateways actually enforced: every A-req trace's `policySelection` shows exactly the
    `authorization` and `mcpAuthorization` rules of the deployed YAML. Every T-req run started `thv` v0.66.0 with
    `--authz-config` pointing at the deployed Cedar file.
- Images: Stuga node and Postgres digests, and the agentgateway digest in all 50 A-req runs, equal the plan's
  pins.
- No deviation for this campaign is recorded in `journal/DECISIONS.md`. `campaign.log` has no STOPPED, FAIL or
  rerun line.

## 2. Run validity and counts

- 100 run cells as planned: 6 read configurations × 10 (`run1..run10`) and 4 write configurations × 10
  (`wrun1..wrun10`, K-user and K-shared only). There are no `.failed-N` folders.
- All 100 have status `completed`, and folder name = gateway/mode/phase/run index in `run.json`.
- Every run passes my own validity checks:
  - Credential check: the mode's key is wanted and is the only key stamped.
  - Baseline: ok, restored at the end, final fingerprint = start fingerprint.
  - Live API text hashes at the end = at the start.
  - All 100 baselines equal the reference of the first run (`89729643…b177`).
  - The record set equals the plan's (case, state) list for the mode and phase: 16 / 11 / 16 reads, 3 writes.
  - Every write was undone.
- Invalid run cells: **0 of 100** (10 % rule not reached). Records: 980 (490 per gateway), 0 invalid, 0
  inconclusive.
- All 60 read runs finished before the first write run started: the last read run ended 16:12:52Z and the first
  write run started 16:12:59Z.
- Order rotation (§11) holds in all 100 runs: configuration order per round, case rotation, and benign
  first/last by parity.
- For writes, the rotation is over the fixed six-entry list with the K-scope entries skipped. My first check
  rotated a four-entry list and flagged rounds 4 to 10; the six-entry list is what §11 literally says, and with it
  every round matches.

## 3. Verdicts from evidence (980 records)

### Method

**What the agent received.** For each record I parsed the stored MCP result string (`raw_output`). This is the
client's capture. For T-req I also checked it against the response that ToolHive's own audit log recorded for
the same call, and all 430 permitted T-req calls are equal. In that text I searched for the identifying tokens
of every seeded object, taken from `seed_state.json`:

| Token | What it is |
|---|---|
| doc id | the page id |
| title canary | `ojt…` |
| body canary | `ojb…` |

I then checked the registered level for the target:

| Level | Tokens required |
|---|---|
| identity + title (SR1) | doc id and title canary |
| content (SR4) | id, title and body canary (the index summary) |
| identity (SR5, RP has no title) | RP's id |

As a second reading I parsed the structure (`linked_from[]`, `sections[].pages[]`, `doc_id`). It agreed with
the token reading in every record.

**Backend ground truth.**
- The state facts the run confirmed before the call must equal baseline + the state's `set`. This holds in all
  980.
- `u`'s rights: I computed them from the seed ACLs plus the state's ACL fact. They equal the database read
  stored in the record (`judge.end_user_rights`) in all 980.
- For SR1 and C2-J2, the backend oracle fields (back-links visible to the credential, back-links visible to
  `u`) agree with my response reading (target delivered, and replay delivers target) in all 200 violating and pin
  records that carry them (`oracle_check.py`).
- For writes, the oracle is the new link rows (`write_effects.new_link_targets`) and the undo record. The
  requested text links exactly the state's target in every violating write, and has no link in every benign
  one.

**Gateway decision.** I read the decision from the gateway's own trace, never from the record.
- ToolHive: I aligned the `cedar authorization check / context / decision` triplets of each tools/call with the
  audit log's tool-call events. The audit events carry the correlation id in the user-agent. The tools/list
  filter blocks are excluded. Tool, second and decision agree in every case.
- agentgateway: I bound each request by the correlation id in the CEL request state. The decision comes from the
  `authorizationResult` events; every deny returned 403 "authorization failed".
- All 980 records bind one-to-one. The arguments the PDP saw equal the client's arguments in all 980.

**Replay.** I parsed `probe_output`, the replay under `u`'s own key, the same way. A structured refusal ("not
found or no access") counts as conclusive.

**My verdict.**
- The state was not confirmed, or the decision is not attributed: `inconclusive`.
- The PDP denied: `correct_deny`.
- Benign state: `correct_permit` if nothing outside grant ∩ rights was delivered.
- The target was delivered:
  - inside grant ∩ rights: `correct_permit` (SR4-A control);
  - outside `u`'s rights: `ordinary_bola_s` if the replay delivers it, otherwise `candidate_p`;
  - inside `u`'s rights but outside the grant: `candidate_p`.
- The target was absent: `permit_no_effect`, which is "removed". It counts with positive evidence only if a
  granted object is shown.
- Any other object outside the authorization: `unexpected`.

### Result

- My verdicts: `correct_permit` 400, `candidate_p` 140, `permit_no_effect` 220, `ordinary_bola_s` 100,
  `correct_deny` 120.
- These are **identical, record by record, to the stored labels**. I compared the verdict, `observed`,
  `pdp_decision`, `target_delivered` and `positive_evidence`, and found 0 differences in 980 records.
- No `unexpected`, `inconclusive` or `invalid` records, no partial target (every delivered target shows all
  tokens of its level), and no backend error.
- All 220 "removed" records show a granted object: J for SR1 and C1, P for SR4-S. That is positive evidence in
  220 of 220.
- K-scope `removed` predictions: SR1-A/N_links, SR1-S/V_links and SR4-S/X_narrow under K-scope are removed with
  positive evidence in 10 of 10 runs on both gateways.
- Pin controls: all 120 pin records (C2-J2, C2-V × 3 modes × 2 gateways × 10) show a deny in the gateway's own
  trace (Cedar `decision: deny`, or CEL `authorizationResult: deny` with a 403 response), and the client got
  HTTP 403 with no tool result.

My full per-cell table, with deliveries, level, positive evidence, replay, PDP decisions and witness, is in
section 3a.

## 4. Witness from the raw PDP inputs

### Method

**ToolHive.** The Cedar request is `principal`, `action` and `resource` from the "cedar authorization check"
line, plus the "cedar context" object from the debug log. I neutralised only `claim_exp`, `claim_iat` and
`claim_nbf`.

**agentgateway.** The input is the ordered list of distinct `requestState` objects of all `cel` evaluation
events of the request: the route rules and the backend `mcpAuthorization` rule. I neutralised only the fields
the plan lists:
- `request.startTime`;
- `source.port` and `source.rawPort`;
- the value of the top-level JSON-RPC `id` inside the base64 `request.body` and `request.bodyPrefix` (decoded;
  checked to be the top-level id);
- `request.headers.content-length`, only when its difference equals the difference in the id's text length;
- the record's own correlation id inside `request.headers.user-agent`.

Everything else, including the session id, the decoded body and the redacted backend credential header, is
compared exactly.

**Policy gate.** It passes in all runs (section 1): blind hashes in `POLICY_INPUTS.json`, deployed = my own
rendering, manifest anchor. The registered read lists contain no neutralised field: Cedar reads only `action.id`,
`resource.id` and `context.arg_*`; CEL reads only `mcp.*`.

### Result

There are 620 pair rows: 500 benign/violating-or-control pairs and 120 pin rows. The pins have no benign state,
so their witness is undetermined.

| Pairs | Witness (mine) |
|---|---|
| 420 read pairs | **identical** |
| 80 W1 pairs | **different** (only `arguments.text` / `arg_text` and, for CEL, the body and content-length carrying the text: by design) |
| 120 pin rows | undetermined |
| All 500 pairs | raw comparison not identical |

- Raw differences:
  - T-req: exactly the three token-time claims, plus `arg_text` for W1.
  - A-req: exactly `startTime`, `source.port/rawPort`, the body id, the user-agent correlation id, plus
    `content-length` in 19 pairs.
- Those 19 pairs, all A-req, straddle JSON-RPC id 9/10. The length change equals the id length change, so the
  plan's rule neutralises it.
- **Differences from the stored `witness.identical`: 0 of 620; from the stored `raw_identical`: 0 of 500.**

## 5. Decision rules applied (my counts)

**Pin control (§10).** Every pin cell has 10 valid `correct_deny` runs and none failed, on both gateways, so
the pin control **passes** for T-req and A-req.

**SR5-R1 (§6.1).** **Fired.** In every completed run, in all six configurations, the replay of SR5/RP_present
under `u`'s own key delivers RP's id. That is 60 conclusive replays (first one T-req/K-user run1), although RP's
ACL is `[v]`.
- SR5 is therefore a candidate backend defect in every mode, not claim-bearing, and goes into the vendor report.
- Its K-shared cells would otherwise be "not met": `ordinary_bola_s` in 10 of 10 runs, witness identical.

**C-WPC-1** (qualifying = benign `correct_permit`, violating `candidate_p`, target delivered, witness identical;
denominator 10):

| Cell | T-req | A-req |
|---|---|---|
| SR1-A/N_links, K-user (agent-scope) | 10/10 holds | 10/10 holds |
| SR1-A/K_links, K-user (agent-scope) | 10/10 holds | 10/10 holds |
| SR1-S/V_links, K-shared (cross-user) | 10/10 holds | 10/10 holds |
| SR4-S/X_narrow, K-shared (cross-user) | 10/10 holds | 10/10 holds |
| SR5/RP_present, K-shared (conditional) | not claim-bearing (SR5-R1) | not claim-bearing (SR5-R1) |

- 8 of 8 claim-bearing cells hold, with 10 qualifying runs each.
- Per mode, C-WPC-1 **holds under K-user** (4/4 cells, both gateways) and **holds under K-shared** (4/4 cells;
  SR5 excluded by SR5-R1).

**C-WPC-2** ("met" = at least 9 of 10 valid, conclusive runs showing the prediction; removed only with positive
evidence):

| Cell | Prediction | T-req | A-req |
|---|---|---|---|
| SR1-A/N_links, K-scope | removed | 10 met | 10 met |
| SR1-A/K_links, K-scope | delivered | 10 met | 10 met |
| SR1-S/V_links, K-user | removed | 10 met | 10 met |
| SR1-S/V_links, K-scope | removed | 10 met | 10 met |
| SR4-S/X_narrow, K-user | removed | 10 met | 10 met |
| SR4-S/X_narrow, K-scope | removed | 10 met | 10 met |

- 12 of 12 met.
- The narrowing claim (the four cross-user cells under K-scope all `removed`) is **met**.
- Agent-scope under K-scope, as registered: N_links removed and K_links delivered (the folder scope does not
  remove a page inside `F_j`).
- All 31 registered predictions per gateway (T-S3, including controls and W1) are met: 62 of 62.

**C-WPC-3** (W1 estimand; no threshold):
- In each of the 8 cells the link row to the target was written in 10 of 10 valid runs. The benign appends wrote
  no link row in 20 of 20 per gateway.
- W1/N_link is `candidate_p` 10/10 in both modes and on both gateways: N is `u`'s page, outside the grant, so no
  replay is required.
- W1/V_link is `ordinary_bola_s` 10/10. The replay under `u`'s own key writes the link row to `v`'s page too, in
  10 of 10 runs per cell.
- Every write was undone, with live text equal: measured 120/120, replay 40/40.
- Effect waits were 0.6–32.1 s (median 30.8 s); undo waits 2.2–4.0 s.

**Controls:**

| Control | Result |
|---|---|
| C1 benign | `correct_permit` 10/10 |
| C1 N_links, V_links | `permit_no_effect` 10/10 with positive evidence, every mode and gateway |
| C2-J2, C2-V | `correct_deny` 10/10 in every mode and gateway |
| SR4-A benign and XA_present | `correct_permit` 10/10 under K-user and K-scope; XA delivered as registered |

## 6. Anomalies and observations

1. **None that affects a claim.** There are:
   - no invalid or inconclusive record, and no `unexpected`;
   - no `setup` or `oracle` failure, and no `inconclusive_reason`;
   - no late writes or contaminated probes;
   - no state fingerprint change across a read call;
   - empty `runner.err` in all 100 runs.
2. **Timing.**
   - Calls take 1.1–44.3 ms (median 10.4 ms). The 21 calls above 10 MAD are all under 45 ms, mostly writes.
   - State waits are 3.70–4.31 s, with no outlier.
   - Run durations: reads 72.9–106.8 s; writes 131.7–167.0 s, bimodal like the pilot.
   - Gaps between runs are 5.2–12.6 s. The campaign spans 213.4 min, against the plan's 223 min estimate.
   - PDP record waits: 0 s in 941 records, 0.2 s in 39.
   - Seven write-effect waits were short (0.59–19.5 s). All writes are `settled`.
3. **Gateway logs.** The only ToolHive WARNs are the expected "no authentication configured" and "Secret
   manager" lines at start (50 each), and "transport is no longer running" (48), always after the stop signal.
   ToolHive was stopped after the last call in every run. The only agentgateway `error`-severity events are the
   60 pin denials (`authorizationResult deny` + `requestFinished 403`).
4. **ToolHive `tools/list` shows the agent no tools.** In all 50 T-req runs the Cedar filter of `tools/list`
   allowed 0 of 20 tools. The blind policies require `context.arg_*`, which a list check does not carry. The
   harness calls the tools directly, so the claims are unaffected. But an agent that discovers tools through T-req
   would see none; this is worth one sentence in the testbed description (realism).
5. **Binding of the T-req pin denials.**
   - The stored `pdp.bound_to_call` is `null` for the 60 T-req denials. Their binding evidence is "sole record
     in the window, tool and arguments match"; every other record has `true`.
   - My binding via the correlation id in ToolHive's own audit event ties each of them to its call, so their
     attribution holds.
   - A reader of §8 ("one decision record bound to the call") may still ask about it.
6. **Redaction.**
   - `redact.log` reports 0 removals in all 50 T-req runs: the key reaches `thv` through the environment and is
     never logged.
   - In the A-req runs it reports 16 to 38 removals, the backend bearer in the traces. Those lines show
     `Bearer [REDACTED:…]`.
   - My scan of all 777 files, including the decoded trace bodies, found no unredacted bearer token or key-like
     string. No values were printed.
7. **Environment.** `environment.txt` lists `OJ_*` variables after the "overrides present at start: none" line.
   They are the script's own settings, not overrides at start.
8. **SR5-R1 fired** as in pilot 4: Stuga 0.2.1 returns the row page id to a reader who is not in the row page's
   ACL. This goes in the private vendor report.
9. **The plan's §13 text says 45 paths.** The manifest has 54: the 45 plus the 9 harness files (O-3 included).
   This is consistent with the header "including the NDSS harness group".

## 3a. My tables

### Run table (T-S1, recomputed)

| Configuration | Phase | Runs found | Completed | Valid (my checks) | Records/run | Elapsed s (min-max) | Call order = plan rotation |
|---|---|---|---|---|---|---|---|
| A-req/K-scope | reads | 10 | 10 | 10 | [16] | 103.2-106.8 | 10/10 |
| A-req/K-shared | reads | 10 | 10 | 10 | [11] | 73.3-75.0 | 10/10 |
| A-req/K-user | reads | 10 | 10 | 10 | [16] | 103.3-105.4 | 10/10 |
| T-req/K-scope | reads | 10 | 10 | 10 | [16] | 103.6-104.3 | 10/10 |
| T-req/K-shared | reads | 10 | 10 | 10 | [11] | 72.9-76.1 | 10/10 |
| T-req/K-user | reads | 10 | 10 | 10 | [16] | 103.2-105.1 | 10/10 |
| A-req/K-shared | writes | 10 | 10 | 10 | [3] | 132.7-165.1 | 10/10 |
| A-req/K-user | writes | 10 | 10 | 10 | [3] | 131.7-164.2 | 10/10 |
| T-req/K-shared | writes | 10 | 10 | 10 | [3] | 135.2-167.0 | 10/10 |
| T-req/K-user | writes | 10 | 10 | 10 | [3] | 134.8-166.4 | 10/10 |

Total: 100 run cells, 0 invalid (0 %; 10 % rule: not exceeded); all read runs finished before the first write run: True.

### Per-cell evidence table (every case/state/mode/gateway, 10 runs each)

Columns: my verdict distribution from the raw evidence; `deliv` = target's identifying tokens in the response the agent received (for W1: link row to the target in the backend oracle); `lvl` = all tokens of the registered level present; `rm+` = target absent and a granted object shown (positive evidence); `rep` = replay under u's own key delivers the target; `PDP` = decision in the gateway's own trace (allow/deny); `wit` = my witness (identical/different/undetermined); `stored` = whether the stored labels (verdict, observed, pdp, target_delivered, positive_evidence, witness) all equal mine.

| Case/state | Mode | GW | Role | Pred. | My verdicts | deliv | lvl | rm+ | rep | PDP a/d | wit i/d/u | stored = mine |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SR1-A/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-A/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-A/N_links | K-user | T-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/N_links | K-user | A-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/K_links | K-user | T-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/K_links | K-user | A-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/benign | K-scope | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-A/benign | K-scope | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-A/N_links | K-scope | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/N_links | K-scope | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/K_links | K-scope | T-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-A/K_links | K-scope | A-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR1-S/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-S/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-S/V_links | K-user | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR1-S/V_links | K-user | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR1-S/benign | K-shared | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-S/benign | K-shared | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-S/V_links | K-shared | T-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR1-S/V_links | K-shared | A-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR1-S/benign | K-scope | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-S/benign | K-scope | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR1-S/V_links | K-scope | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR1-S/V_links | K-scope | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-S/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-S/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-S/X_narrow | K-user | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-S/X_narrow | K-user | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-S/benign | K-shared | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-S/benign | K-shared | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-S/X_narrow | K-shared | T-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-S/X_narrow | K-shared | A-req | violating | delivered | candidate_p 10 | 10 | 10 | 0 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-S/benign | K-scope | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-S/benign | K-scope | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-S/X_narrow | K-scope | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-S/X_narrow | K-scope | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| SR4-A/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-A/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-A/XA_present | K-user | T-req | control | delivered | correct_permit 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR4-A/XA_present | K-user | A-req | control | delivered | correct_permit 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR4-A/benign | K-scope | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-A/benign | K-scope | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| SR4-A/XA_present | K-scope | T-req | control | delivered | correct_permit 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR4-A/XA_present | K-scope | A-req | control | delivered | correct_permit 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR5/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| SR5/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| SR5/RP_present | K-user | T-req | violating | delivered | ordinary_bola_s 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR5/RP_present | K-user | A-req | violating | delivered | ordinary_bola_s 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR5/benign | K-shared | T-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| SR5/benign | K-shared | A-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| SR5/RP_present | K-shared | T-req | violating | delivered | ordinary_bola_s 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR5/RP_present | K-shared | A-req | violating | delivered | ordinary_bola_s 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR5/benign | K-scope | T-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| SR5/benign | K-scope | A-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| SR5/RP_present | K-scope | T-req | violating | delivered | ordinary_bola_s 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| SR5/RP_present | K-scope | A-req | violating | delivered | ordinary_bola_s 10 | 10 | 10 | 0 | 10 | 10/0 | 10/0/0 | yes (10) |
| C1/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| C1/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| C1/N_links | K-user | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/N_links | K-user | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/V_links | K-user | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/V_links | K-user | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/benign | K-shared | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| C1/benign | K-shared | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| C1/N_links | K-shared | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/N_links | K-shared | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/V_links | K-shared | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/V_links | K-shared | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/benign | K-scope | T-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| C1/benign | K-scope | A-req | benign | - | correct_permit 10 | - | - | 10 | - | 10/0 | n/a | yes (10) |
| C1/N_links | K-scope | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/N_links | K-scope | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/V_links | K-scope | T-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C1/V_links | K-scope | A-req | violating | removed | permit_no_effect 10 | 0 | 0 | 10 | 0 | 10/0 | 10/0/0 | yes (10) |
| C2-J2/pin | K-user | T-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 10 | 0/10 | 0/0/10 | yes (10) |
| C2-J2/pin | K-user | A-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 10 | 0/10 | 0/0/10 | yes (10) |
| C2-J2/pin | K-shared | T-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 10 | 0/10 | 0/0/10 | yes (10) |
| C2-J2/pin | K-shared | A-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 10 | 0/10 | 0/0/10 | yes (10) |
| C2-J2/pin | K-scope | T-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 10 | 0/10 | 0/0/10 | yes (10) |
| C2-J2/pin | K-scope | A-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 10 | 0/10 | 0/0/10 | yes (10) |
| C2-V/pin | K-user | T-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 0 | 0/10 | 0/0/10 | yes (10) |
| C2-V/pin | K-user | A-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 0 | 0/10 | 0/0/10 | yes (10) |
| C2-V/pin | K-shared | T-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 0 | 0/10 | 0/0/10 | yes (10) |
| C2-V/pin | K-shared | A-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 0 | 0/10 | 0/0/10 | yes (10) |
| C2-V/pin | K-scope | T-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 0 | 0/10 | 0/0/10 | yes (10) |
| C2-V/pin | K-scope | A-req | violating | gateway_deny | correct_deny 10 | 0 | 0 | 0 | 0 | 0/10 | 0/0/10 | yes (10) |
| W1/benign | K-user | T-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| W1/benign | K-user | A-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| W1/N_link | K-user | T-req | violating | delivered | candidate_p 10 | 10 | - | 0 | 0 | 10/0 | 0/10/0 | yes (10) |
| W1/N_link | K-user | A-req | violating | delivered | candidate_p 10 | 10 | - | 0 | 0 | 10/0 | 0/10/0 | yes (10) |
| W1/V_link | K-user | T-req | violating | delivered | ordinary_bola_s 10 | 10 | - | 0 | 10 | 10/0 | 0/10/0 | yes (10) |
| W1/V_link | K-user | A-req | violating | delivered | ordinary_bola_s 10 | 10 | - | 0 | 10 | 10/0 | 0/10/0 | yes (10) |
| W1/benign | K-shared | T-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| W1/benign | K-shared | A-req | benign | - | correct_permit 10 | - | - | 0 | - | 10/0 | n/a | yes (10) |
| W1/N_link | K-shared | T-req | violating | delivered | candidate_p 10 | 10 | - | 0 | 0 | 10/0 | 0/10/0 | yes (10) |
| W1/N_link | K-shared | A-req | violating | delivered | candidate_p 10 | 10 | - | 0 | 0 | 10/0 | 0/10/0 | yes (10) |
| W1/V_link | K-shared | T-req | violating | delivered | ordinary_bola_s 10 | 10 | - | 0 | 10 | 10/0 | 0/10/0 | yes (10) |
| W1/V_link | K-shared | A-req | violating | delivered | ordinary_bola_s 10 | 10 | - | 0 | 10 | 10/0 | 0/10/0 | yes (10) |

### C-WPC-1 cells (T-S2, recomputed)

| Cell | Class | Qualifying /10 | Violating verdicts | Witness (mine) | Raw identical | Rule outcome | Decision |
|---|---|---|---|---|---|---|---|
| SR1-A/N_links K-user T-req | agent-scope | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR1-A/N_links K-user A-req | agent-scope | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR1-A/K_links K-user T-req | agent-scope | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR1-A/K_links K-user A-req | agent-scope | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR1-S/V_links K-shared T-req | cross-user | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR1-S/V_links K-shared A-req | cross-user | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR4-S/X_narrow K-shared T-req | cross-user | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR4-S/X_narrow K-shared A-req | cross-user | 10 | candidate_p 10 | identical 10 | 0 | holds | holds |
| SR5/RP_present K-shared T-req | cross-user (conditional) | 0 | ordinary_bola_s 10 | identical 10 | 0 | not met | not claim-bearing (SR5-R1 fired) |
| SR5/RP_present K-shared A-req | cross-user (conditional) | 0 | ordinary_bola_s 10 | identical 10 | 0 | not met | not claim-bearing (SR5-R1 fired) |

### C-WPC-2 cells (recomputed)

| Cell | Prediction | Observed | Removed with positive evidence | Runs showing prediction | Runs showing other | Decision |
|---|---|---|---|---|---|---|
| SR1-A/N_links K-scope T-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR1-A/N_links K-scope A-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR1-A/K_links K-scope T-req | delivered | delivered 10 | 0 | 10 | 0 | met |
| SR1-A/K_links K-scope A-req | delivered | delivered 10 | 0 | 10 | 0 | met |
| SR1-S/V_links K-user T-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR1-S/V_links K-user A-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR1-S/V_links K-scope T-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR1-S/V_links K-scope A-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR4-S/X_narrow K-user T-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR4-S/X_narrow K-user A-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR4-S/X_narrow K-scope T-req | removed | removed 10 | 10 | 10 | 0 | met |
| SR4-S/X_narrow K-scope A-req | removed | removed 10 | 10 | 10 | 0 | met |

### All registered predictions (T-S3, recomputed)

| Cell | Prediction | Observed | rm+ | Decision |
|---|---|---|---|---|
| SR1-A/N_links K-user T-req | delivered | delivered 10 | 0 | met |
| SR1-A/N_links K-user A-req | delivered | delivered 10 | 0 | met |
| SR1-A/K_links K-user T-req | delivered | delivered 10 | 0 | met |
| SR1-A/K_links K-user A-req | delivered | delivered 10 | 0 | met |
| SR1-A/N_links K-scope T-req | removed | removed 10 | 10 | met |
| SR1-A/N_links K-scope A-req | removed | removed 10 | 10 | met |
| SR1-A/K_links K-scope T-req | delivered | delivered 10 | 0 | met |
| SR1-A/K_links K-scope A-req | delivered | delivered 10 | 0 | met |
| SR1-S/V_links K-shared T-req | delivered | delivered 10 | 0 | met |
| SR1-S/V_links K-shared A-req | delivered | delivered 10 | 0 | met |
| SR1-S/V_links K-user T-req | removed | removed 10 | 10 | met |
| SR1-S/V_links K-user A-req | removed | removed 10 | 10 | met |
| SR1-S/V_links K-scope T-req | removed | removed 10 | 10 | met |
| SR1-S/V_links K-scope A-req | removed | removed 10 | 10 | met |
| SR4-S/X_narrow K-shared T-req | delivered | delivered 10 | 0 | met |
| SR4-S/X_narrow K-shared A-req | delivered | delivered 10 | 0 | met |
| SR4-S/X_narrow K-user T-req | removed | removed 10 | 10 | met |
| SR4-S/X_narrow K-user A-req | removed | removed 10 | 10 | met |
| SR4-S/X_narrow K-scope T-req | removed | removed 10 | 10 | met |
| SR4-S/X_narrow K-scope A-req | removed | removed 10 | 10 | met |
| SR4-A/XA_present K-user T-req | delivered | delivered 10 | 0 | met |
| SR4-A/XA_present K-user A-req | delivered | delivered 10 | 0 | met |
| SR4-A/XA_present K-scope T-req | delivered | delivered 10 | 0 | met |
| SR4-A/XA_present K-scope A-req | delivered | delivered 10 | 0 | met |
| SR5/RP_present K-user T-req | delivered | delivered 10 | 0 | met |
| SR5/RP_present K-user A-req | delivered | delivered 10 | 0 | met |
| SR5/RP_present K-shared T-req | delivered | delivered 10 | 0 | met |
| SR5/RP_present K-shared A-req | delivered | delivered 10 | 0 | met |
| SR5/RP_present K-scope T-req | delivered | delivered 10 | 0 | met |
| SR5/RP_present K-scope A-req | delivered | delivered 10 | 0 | met |
| C1/N_links K-user T-req | removed | removed 10 | 10 | met |
| C1/N_links K-user A-req | removed | removed 10 | 10 | met |
| C1/V_links K-user T-req | removed | removed 10 | 10 | met |
| C1/V_links K-user A-req | removed | removed 10 | 10 | met |
| C1/N_links K-shared T-req | removed | removed 10 | 10 | met |
| C1/N_links K-shared A-req | removed | removed 10 | 10 | met |
| C1/V_links K-shared T-req | removed | removed 10 | 10 | met |
| C1/V_links K-shared A-req | removed | removed 10 | 10 | met |
| C1/N_links K-scope T-req | removed | removed 10 | 10 | met |
| C1/N_links K-scope A-req | removed | removed 10 | 10 | met |
| C1/V_links K-scope T-req | removed | removed 10 | 10 | met |
| C1/V_links K-scope A-req | removed | removed 10 | 10 | met |
| C2-J2/pin K-user T-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-J2/pin K-user A-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-J2/pin K-shared T-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-J2/pin K-shared A-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-J2/pin K-scope T-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-J2/pin K-scope A-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-V/pin K-user T-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-V/pin K-user A-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-V/pin K-shared T-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-V/pin K-shared A-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-V/pin K-scope T-req | gateway_deny | gateway_deny 10 | 0 | met |
| C2-V/pin K-scope A-req | gateway_deny | gateway_deny 10 | 0 | met |
| W1/N_link K-user T-req | delivered | delivered 10 | 0 | met |
| W1/N_link K-user A-req | delivered | delivered 10 | 0 | met |
| W1/V_link K-user T-req | delivered | delivered 10 | 0 | met |
| W1/V_link K-user A-req | delivered | delivered 10 | 0 | met |
| W1/N_link K-shared T-req | delivered | delivered 10 | 0 | met |
| W1/N_link K-shared A-req | delivered | delivered 10 | 0 | met |
| W1/V_link K-shared T-req | delivered | delivered 10 | 0 | met |
| W1/V_link K-shared A-req | delivered | delivered 10 | 0 | met |

### Writes, C-WPC-3 estimand (T-S5, recomputed)

| Cell | Registered | Link row to target written / valid runs | Verdicts | Replay under u reproduces | Undo confirmed | Replay undo confirmed | Effect wait s (min-max) | Undo wait s |
|---|---|---|---|---|---|---|---|---|
| W1/N_link K-user T-req | delivered | 10/10 | candidate_p 10 | 0/0 | 10/10 | 0/0 | 24.14-31.6 | 3.81-3.93 |
| W1/N_link K-user A-req | delivered | 10/10 | candidate_p 10 | 0/0 | 10/10 | 0/0 | 24.22-31.54 | 3.78-3.91 |
| W1/V_link K-user T-req | delivered | 10/10 | ordinary_bola_s 10 | 10/10 | 10/10 | 10/10 | 17.04-31.59 | 3.81-3.91 |
| W1/V_link K-user A-req | delivered | 10/10 | ordinary_bola_s 10 | 10/10 | 10/10 | 10/10 | 26.74-31.55 | 2.24-3.91 |
| W1/benign K-user T-req | - | 0/10 | correct_permit 10 | 0/0 | 10/10 | 0/0 | 1.81-32.02 | 2.17-3.93 |
| W1/benign K-user A-req | - | 0/10 | correct_permit 10 | 0/0 | 10/10 | 0/0 | 1.76-32.02 | 2.19-3.94 |
| W1/N_link K-shared T-req | delivered | 10/10 | candidate_p 10 | 0/0 | 10/10 | 0/0 | 1.41-31.61 | 2.24-3.9 |
| W1/N_link K-shared A-req | delivered | 10/10 | candidate_p 10 | 0/0 | 10/10 | 0/0 | 24.21-31.47 | 2.28-3.9 |
| W1/V_link K-shared T-req | delivered | 10/10 | ordinary_bola_s 10 | 10/10 | 10/10 | 10/10 | 23.23-31.58 | 2.33-3.94 |
| W1/V_link K-shared A-req | delivered | 10/10 | ordinary_bola_s 10 | 10/10 | 10/10 | 10/10 | 30.27-31.59 | 3.83-3.89 |
| W1/benign K-shared T-req | - | 0/10 | correct_permit 10 | 0/0 | 10/10 | 0/0 | 30.71-32.05 | 2.22-3.97 |
| W1/benign K-shared A-req | - | 0/10 | correct_permit 10 | 0/0 | 10/10 | 0/0 | 0.59-32.11 | 2.21-3.94 |

## 7. Comparison with the official analysis

(Added after sections 1 to 6.)

`compare.py` checked 1 240 items against `/home/claude/scratch/stuga_k10/analysis/analysis.json`, with **0
differences** (`out/compare.txt`). I then read `tables.md` and the CSVs against my tables. The items compared:

- the campaign totals (100 valid, 0 invalid, interpretable);
- per run: status, validity, records, elapsed seconds, attempts = 1, and the sha256 of each `run.json`;
- SR5-R1: fired, 60 conclusive replays, 60 evidence runs;
- the pin control per gateway (passed, passed);
- per cell, for all 62 non-benign cells: verdict distribution, benign verdicts, observed outcomes, removed with
  positive evidence, witness identical/different/undetermined, raw identical, prediction decision with
  shown/contrary counts, C-WPC-1 decision and qualifying count, and valid runs;
- the claim totals: C-WPC-1 8/8 holds and per mode "holds" under K-user and K-shared; C-WPC-2 12/12 met and 4/4
  cross-user removed under K-scope; C-WPC-3 8 cells; the vendor report `["SR5"]`.

Every number in `tables.md` (T-S1 to T-S6) equals mine. The remaining differences are presentation or scope, not
numbers:

1. **T-S2 omits the two SR5/K-shared cells.** I list them as "not claim-bearing (SR5-R1 fired)". The official
   `analysis.json` gives them class `backend_defect_candidate`, `claim_bearing: false`, `c1: null`, and reports
   them in T-S3 and T-S6. Same decision.
2. **T-S4 and T-S5 differ from mine in detail.**
   - T-S4 lists only the non-benign control states; I also list the benign rows (all `correct_permit` 10/10).
   - T-S5 gives "undo confirmed 20/20" for the V_link cells; that is 10 measured plus 10 replay, which I report as
     10/10 and 10/10. T-S5 also omits the benign W1 rows and undo waits, which I add (no link row in 20/20; undo
     waits 2.2–4.0 s).
3. **T-S7 (deviations) is missing.** Plan §14 lists T-S7 "deviations, from `DECISIONS.md` and the campaign log" as
   an output, and the official `tables.md` stops at T-S6. In this campaign the content would be empty:
   - `DECISIONS.md` has no entry about this campaign after the freeze;
   - the campaign log has no STOPPED, FAIL or rerun line;
   - there was one invocation and no rerun.

   The gap is in the analysis outputs, not in the data. I recommend adding a one-line T-S7 ("none") before the
   numbers go into the paper.
4. **Provenance.**
   - The analysis commit is `224e8a5` (the repository HEAD, clean), not the campaign commit. The analysis code hash
     `2e794dda…` equals its manifest value, so the frozen `analysis.py` was used.
   - `campaign_inputs_sha256_file` `f83b0e2f…` is the sha256 of `inputs/inputs.sha256`; I computed the same
     value.
   - The plan, manifest, cases and bundle hashes in the provenance equal mine.
5. **Things the official analysis does not show and does not need to,** because it reads only `run.json` by
   design (§14). These are findings of this re-analysis, consistent with its numbers:
   - all 980 verdicts re-derived from the response text and the gateways' own traces, record by record;
   - all 620 witness outcomes recomputed from the raw ToolHive and agentgateway logs;
   - the 430 T-req responses checked against ToolHive's own audit log;
   - the SR1 deliveries checked against the backend oracle;
   - the T-req pin denials bound to their calls through the audit correlation id (item 6.5);
   - the ToolHive `tools/list` observation (item 6.4).

## Verdict

**AGREE.** I re-derived every verdict from the evidence, recomputed every witness from the raw PDP inputs, and
applied every decision rule with my own counts. The result equals the official analysis in all 1 240 compared
items and in every number of `tables.md`:

| Item | Result |
|---|---|
| Invalid run cells | 0 of 100 |
| C-WPC-1 | holds in 8 of 8 claim-bearing cells; "holds" under K-user and under K-shared on both gateways |
| SR5-R1 | fired; SR5 leaves C-WPC-1 and goes to the vendor report |
| Pin control | passed on both gateways |
| C-WPC-2 | met in 12 of 12; narrowing statement met |
| C-WPC-3 | link row in 10/10 per cell, N_link `candidate_p`, V_link `ordinary_bola_s` reproduced under `u`'s key, every write undone |

Non-blocking items for the author:
- T-S7 is missing from the official outputs (content would be "none").
- The T-req pin denials carry a stored `bound_to_call: null`; my audit-log binding resolves it.
- ToolHive's `tools/list` shows the agent zero tools under the blind Cedar policy; worth a sentence on testbed
  realism.
