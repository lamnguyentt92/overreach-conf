# Second recheck of the pilot-1 fixes (WP-C Stuga)

Scope: `git diff 89f8c42 ec81242 -- journal/` (exact witness comparison, policy check, redactor, thv helper).
It answers R-01 to R-12 of `RECHECK_PILOT1_FIXES.md`.
Verifier: fresh, did not write the code. No repository file was edited; this file is the only one written.
Date: 2026-11-27.

## Verdict: FAIL

One part fails; the rest passes.

- **Pilot evidence: confirmed.** My own strict diff of the stored PDP inputs (nothing dropped, bodies decoded)
  finds only the listed per-request fields in all 37 pairs with a benign state. `rewitness` gives 8/8, 8/8,
  8/8, 5/5, 8/8 identical, 0 different, 0 undetermined, with a policy text whose hash equals the hash each run
  recorded. The delivered policies read only `mcp.*` (agentgateway) and `context.arg_*`, `action ==`,
  `resource ==` (ToolHive); I read them.
- **Exactness (item 2): passes.** 79 of my 88 pair mutations ask for `identical: false`. 76 give it (one of
  them after I corrected a mutation that changed nothing). One was my own wrong expectation (see "Exactness"
  below). Two do not: the correlation-id case (N-07) and the text-format context (N-08); neither is reachable
  with the pilot's records. The other 9 are no-context and neutralised-only cases (N-06).
- **Conservatism (item 3): fails.** The notes say that anything the policy check does not positively
  recognise makes the witness undetermined. That is not true. A valid agentgateway config whose rule reads
  `source.port` gives `identical: true` when the rule is written as a YAML flow sequence. So do 13 other valid
  YAML layouts, 2 block-scalar forms and 6 expression forms. Thirteen Cedar forms that read unlogged entity
  data also pass. None of
  these occurs in the delivered policies, so no pilot number changes; but the check does not yet protect a
  later policy revision (N-01 to N-04).
- **Redaction, input integrity, helper ownership (items 4, 5): pass, with low-severity gaps** (N-09 to N-12).

## Coverage of R-01 to R-12

| R-ID | Status | Evidence |
|---|---|---|
| R-01 | fixed | `pdp.py:347-354`, `:396-405`, `:429-444`; `runner.py:360-363`. `None`, `""`, `"oops"`, `"{}"`, `"[]"`, `mcp: [unterminated`, bytes, Cedar policies as one string, an empty list, a blank policy, a config without `type`: all `identical: null` on real pilot records. The stand-in passes only with `stand_in_policy=True`, which only `sim/harness.py:102` sets. |
| R-02 | fixed | `pdp.py:61-67`, `:617`, `:640`. Changed Cedar principal id and type, action id, resource id, added keys `id`, `time`, `nonce`, `ts`, an argument named `id` (top level, `mcp.tool.arguments`, body): all `identical: false`. Residue: N-07. |
| R-03 | partly | `pdp.py:347-393`. In block style, 62 of my 69 expressions that should be refused are refused, including every form R-03 listed (one of the 7 others only uses an unbound name and reads no input). Not refused: macro variable named `source` / `request` (N-03), a block scalar that starts and ends with a quote (N-02), and every rule the indentation reader does not see (N-01). Cedar: `context["claim\u{5f}nbf"]` and `context == {...}` are refused. |
| R-04 | fixed | `runner.py:761-786`, `:624-650`, `:652-670`. `rewitness` refuses the bundle's altered `agentgateway.yaml` (found `e4e0a5f5…`, recorded `6fde847d…`) and rebuilds the text; an explicit `--policy` with another hash, a missing file and a run without a recorded hash all give 8 undetermined. `redact` left `inputs/` byte-identical; `Bearer` no longer matches across a line break. Residue: N-09, N-10. |
| R-05 | partly | `pdp.py:416-419`. `resource.x`, `resource["x"]`, `resource has x`, `principal in`, `principal is`, `action in [...]` are refused. Not refused: the same reads behind a trailing comment, parentheses, a record or `if`, or through an entity literal such as `Tool::"docs".readOnlyHint` (N-04). |
| R-06 | fixed | `pdp.py:447-516`, `:552-569`. Whitespace, trailing space, key order, duplicate `params`, a second `id`, a nested `id`, an escaped `"id"` key, a body changed in `body` only or in `bodyPrefix` only, a truncated or missing body: all `identical: false`. `content-length` +1 with an equal body: `false`. |
| R-07 | partly | `pdp.py:584-589`, `:625-627`. `cel_states: []` and `cedar_context: null` on both sides: undetermined. Still `identical: true`: `cel_states` of `[null, null, null]`, `[{}]`, states without the `mcp` key, a Cedar check line without principal, action and resource (N-06). |
| R-08 | fixed | `wpc_thv.sh:20-22`; `wpc_run.sh:24`. With `THV_PID`, `THV_NAME`, `THV_START`, `THV_SEQ`, `THV_PREFIX`, `THV_EXIT_WAIT_S` exported, sourcing resets all six; `thv_stop` left the foreign process alive and issued no `thv` call. `THV_*` names are in `OVERRIDES`. |
| R-09 | fixed | `wpc_thv.sh:24-32`, `:46-48`, `:55`; `runner.py:717-731`. Same pid with another start time: not alive, not signalled (bash and Python). A zombie and a reaped child are not alive. Side effect: N-12. |
| R-10 | partly | `wpc_run.sh:304-314`. The folder is set aside when `invalidate` fails, so a resume no longer skips it. But `summarize_dir` (`runner.py:530`) reads every `run.json` below the campaign, the set-aside folder included: a copy of a completed run named `run1.failed-1` was counted `completed_runs=1` (N-11). |
| R-11 | fixed | `IMPLEMENTATION_NOTES.md:292`. My diff agrees: `content-length` differs in 2 pairs of A-req/K-shared, by the id's length change. |
| R-12 | fixed | `wpc_thv.sh:22`, `:37-41`, `:64`. Prefix is UTC time plus 3 random bytes, differs on each sourcing; name length 50; `thv stop` / `thv rm` only for a name that starts with the prefix and a dash (a look-alike without the dash got no call). |

## New findings

Severity as in the first recheck: HIGH = false `identical: true` under plausible conditions; MED = needs an
unusual policy or operator state; LOW = robustness or documentation. All were reproduced unless marked.

| ID | Sev | File:line | Failure scenario | Suggested fix |
|---|---|---|---|---|
| N-01 | HIGH | `journal/wpc/pdp.py:311` (`_cel_rules`), `:352-354` | A rule is read only under a line that is exactly `<indent>rules:`. Valid YAML that hides a rule from the check while another block-style `rules:` passes: flow sequence on one line or several, flow mapping item or parent, quoted key (`"rules":`, `'rules':`), `rules :`, an anchor or tag after the colon, an alias (`rules: *r`), a merge key, a complex key (`? rules`), `- rules:` on a dash line. PyYAML confirms each is valid and holds the rule in a `rules` list. Strongest case: the delivered config with the `authorization` rules rewritten as a flow sequence and `\|\| source.port > 0` added to R7 gives `policy_check ok`, `identical: true`; the checker saw 1 of 9 rules. The same rule in block style is refused. Not verified: agentgateway 1.7.0 was not run. | Do not guess the structure. Either vendor a small strict YAML subset reader that refuses flow collections, anchors, aliases, tags, quoted or complex keys and multiple documents, or refuse the config unless every non-comment line is accounted for (a known structural key, or part of an extracted rule) and the count of the word `rules` outside rule text equals the blocks read. Also pin: accept `ok` only for a deployed text rendered from a blind policy whose hash is in the freeze manifest. |
| N-02 | MED | `pdp.py:319`, `:337-341` | (a) Inside a `>-` or `\|` block scalar a line that starts with `#` is content, but the reader drops it. `mcp.tool.name == "` / `# " \|\| source.port > 0 \|\| mcp.tool.name == "` / `# "` folds to a valid CEL rule that reads `source.port`; the check sees `mcp.tool.name == "` and passes. (b) A block-scalar rule that begins and ends with a quote is unquoted as if it were a YAML quoted scalar: `'' != string(source.port) + '' \|\| '1' == '1'` (and the `"` form) passes. | Track whether the item is a block scalar: then keep every line and never unquote. Refuse a rule with an unbalanced quote. |
| N-03 | MED | `pdp.py:370`, `:374` | Macro variables are collected for the whole rule and then skipped everywhere in it. `[1].exists(source, true) && source.port == 53884`, `mcp.tool.arguments.all(source, true) && source.port > 50000` and `[1].all(request, true) && request.body.contains(...)` pass: `port` and `body` are not in the keyword list. Not verified: that agentgateway's CEL accepts a macro variable with these names (standard CEL does). | Refuse a macro variable named `request`, `source`, `mcp` or any other state root; or check `request` / `source` uses before the bound-name skip. |
| N-04 | MED | `pdp.py:408`, `:417-419` | Cedar reads of unlogged entity data that pass: `resource // c` + newline + `.readOnlyHint`, the same for `principal` with `.roles`, `in`, `has` (only lines that start with `//` are removed); `(resource).readOnlyHint`; `(if true then resource else resource).x`; `{r: resource}.r.x`; entity literals `Tool::"docs".readOnlyHint`, `Tool::"docs" has x`, `Client::"root".roles`, `Client::"root" in Group::"admins"`. ToolHive puts upstream tool annotations and group parents into those entities (`pkg/authz/authorizers/cedar/core.go:1087-1111`). Also passes: a string that contains a line starting with `//` (not verified that Cedar accepts a line break inside a string). | Strip `//` comments to end of line outside strings first. Then refuse any `principal`, `resource` or `action` that is not directly followed by `==`, `!=`, `,` or `)` in the scope, any `.`, `[`, `has`, `in`, `is` after `)` or `}`, and any entity literal followed by `.`, `[`, `has`, `in`. |
| N-05 | LOW | `pdp.py:347-354`, `:401-405` | Only `rules:` lists and `cedar.policies` are looked at. Passing unchanged: an agentgateway config with an added `extAuthz:` policy or a `transformations:` entry whose value is `string(source.port)`; a ToolHive config with non-empty `entities_json`; a JSON config with two `cedar` keys, the first reading `claim_exp` (Python keeps the last; not verified which one ToolHive keeps). Not verified: that agentgateway 1.7.0 accepts these keys at that place. | Allowlist the config structure: refuse any policy key other than `backendAuth`, `mcpAuthorization`, `authorization`; require `entities_json` to be `"[]"`; refuse duplicate JSON keys (`object_pairs_hook`). |
| N-06 | LOW | `pdp.py:584-589` | Rest of R-07: `cel_states` equal to `[null, null, null]` or `[{}]` on both sides, states without the `mcp` key on both sides, and a Cedar check without principal, action and resource all give `identical: true`. | Require every CEL state to be an object with `mcp`, `request` and `source`; require `principal`, `action`, `resource` in the Cedar check. |
| N-07 | LOW | `pdp.py:67`, `:640` | The correlation id is replaced in the whole canonical text. Two calls whose argument value is their own correlation id give `identical: true` with `args_identical: false`. The harness does not put the id into arguments today (`runner.py:149`). | Drop the replacement in `identical`: the User-Agent is already neutralised by path. Add the invariant `identical` implies `args_identical`. |
| N-08 | LOW | `pdp.py:529-530` | Text-format Cedar context (thv not logging JSON): the regex also rewrites `claim_iat:<n>` inside a value. Contexts `map[arg_text:a claim_iat:1 ...]` and `map[arg_text:a claim_iat:2 ...]` with equal audit arguments give `identical: true`. Pilot contexts are JSON objects. | Undetermined when the context is not an object. |
| N-09 | LOW | `runner.py:631`, `:641-648`, `:660-669` | `verify_inputs` passes when `inputs.sha256` is missing, when a manifest line was removed, and for a file not in the manifest: a changed `cases.json` with the manifest deleted gave `bundle OK`, `inputs_verified.txt: OK`. The deployed policy is still caught through `run.json` unless the run recorded no hash. The zip and its `.sha256` are written before the error is raised. | Fail when the manifest is missing, when a file under `inputs/` is not listed, and when a run records no deployed hash. Raise before writing the zip, or name it `.INVALID.zip`. |
| N-10 | LOW | `runner.py:587-590`, `:606`, `:584` | Where a credential survives bundling: any folder named `inputs` at any depth (a key in `inputs/leak.txt` and in `<run>/inputs/dump.txt` survived and nothing reported it); a nested `.zip`; the tail of a `Bearer` token after the first character outside the pattern (`Bearer [REDACTED]:SECRETTAIL…`), and a token whose first 16 characters hold such a character; the JSON-escaped or URL-encoded form of a value that contains `"`, `\`, `@` or `/` (the generated secrets are URL-safe, so this needs an operator-set value); UTF-16 text. Redacted correctly: exact values, any `vk_<id>_<secret>`, one-line `Bearer` with space or tab. | Exempt only `<campaign>/inputs`. Scan `inputs/` and nested archives for exact values, the `vk_` pattern and `Bearer`, and fail the bundle on a hit without rewriting. Extend the token class to every non-space, non-quote character. Also search the JSON-escaped and percent-encoded form of each value. |
| N-11 | LOW | `runner.py:530`; `wpc_run.sh:309-313` | Rest of R-10: a run folder set aside as `.failed-N` whose `run.json` still says `completed` is counted by `summarize` (reproduced: `completed_runs=1`). | In `summarize_dir`, skip folders whose name contains `.failed-`; or overwrite `run.json` with a failed record from the shell when `invalidate` fails. |
| N-12 | LOW | `wpc_thv.sh:62`; `wpc_run.sh:103` | (a) `wait "${THV_PID}"` runs when the process was not recognised as ours. If it is our child and still running (start time not read at launch), the script blocks until thv exits by itself; in my test it blocked for the 200 s life of the child. (b) The trace reader is still killed by pid alone. | (a) `wait` only after `thv_alive` was true and the exit was seen. (b) Record the reader's start time and use the same test. |

Not a finding, noted: Python's `splitlines()` also splits at U+2028, U+0085, FF and FS. A rule line continued
after such a character is not read (`identical: true` in my test). PyYAML rejects these inputs; a YAML 1.2
parser may accept the first two. Not verified for agentgateway. Splitting on `\n` only removes the question.

## Exactness (item 2)

Base pairs: A-req/K-shared C1 benign against N_links (id 9 to 10, `content-length` 174 to 175) and
T-req/K-user SR1-A benign against N_links; deployed policy texts with the recorded hashes. One field of the
violating record was changed per case.

- `identical: false`, as required: tool; any argument value; an added argument `id` (top level, `mcp` state,
  one state only, body); `mcp.tool.name`, `mcp.sessionId`, `mcp.methodName`; `request.path`, `method`, `host`,
  `uri`, `pathAndQuery`, `scheme`, `version`; a changed, added or removed header (`accept`, `authorization`,
  `content-type`, `mcp-session-id`, a second `User-Agent` in another case); `content-length` +1 or non-numeric
  with an equal body; `source.address`, `rawAddress`, an extra `source` key; `destination`, `backend`, `env`,
  a new top-level key; one state fewer, one more, two states swapped, one state different, a state replaced
  by null; 19 body edits (see R-06); Cedar principal, action, resource, the check message, any added context
  key, each non-lifetime claim, a removed claim, a changed value type.
- `identical: true` although I expected `false`, and on review correct: the violating `content-length` set to
  the benign value while the id is one character longer. The header is then equal in both inputs and the body
  text outside the id is equal, so no PDP input differs.
- `same_decision` is reported next to `identical` and is not part of it (a changed decision left
  `identical: true`, `same_decision: false`). The reader of the pairs table must use both.

## Independent field-difference table (pilot 1)

Own code on the stored `pdp_input` of each record (flattened, strict equality, bodies decoded).

| Run | Pairs | Fields that differed (pairs) | Other body difference | Decisions |
|---|---|---|---|---|
| T-req/K-user | 8 | `claim_exp`, `claim_iat`, `claim_nbf` (8 each) | none | equal |
| T-req/K-scope | 8 | the same three (8 each) | none | equal |
| A-req/K-user | 8 | `body` and `bodyPrefix` (top-level id only), `user-agent`, `startTime`, `source.port`, `source.rawPort` (8 each) | 0 | equal |
| A-req/K-shared | 5 | the same six (5 each); `content-length` (2, equal to the id length change) | 0 | equal |
| A-req/K-scope | 8 | the same six (8 each) | 0 | equal |

Total 37 pairs. T-req/K-shared has no records (`failed_credcheck`).

## What I ran

- `git -C /home/claude/overreach diff 89f8c42 ec81242 -- journal/` (read); `pdp.py`, `wpc_thv.sh` in full.
- `cd /home/claude/overreach && python3 -m pytest -q journal/wpc/tests -p no:cacheprovider`: 265 passed, 1
  warning (109 s).
- `python3 -m wpc.runner rewitness --dir <run> --out /home/claude/scratch/recheck_wpc3/rewitness/<cfg>.json`
  for the six run folders: T-req/K-user 8/8, T-req/K-scope 8/8, T-req/K-shared 0/0, A-req/K-user 8/8,
  A-req/K-shared 5/5, A-req/K-scope 8/8 identical; 0 different, 0 undetermined, 0 raw identical. ToolHive
  policy from the bundle; agentgateway policy rebuilt, hash equal to the recorded one. With `--policy` set to
  the bundle's altered file: 0/8, 8 undetermined, refused. SHA-256 of every file of the pilot folder before
  and after: unchanged.
- Scripts in `/home/claude/scratch/recheck_wpc3/`: `probe_exact.py` (88 pair mutations), `probe_cons.py` (76
  CEL expressions, 37 YAML layouts, 44 Cedar clauses, 3 config cases), `yaml_valid.py` (PyYAML 6.0.3 reading
  of each layout), `probe_redact.py` (17 credential forms, 13 bundle cases), `envtest.sh` (helper with a
  stand-in `thv` shell function and `sleep` processes), and inline checks of `rewitness` sources,
  `summarize` and `_pid_alive`.
- Read: ToolHive 0.66.0 `pkg/authz/authorizers/cedar/core.go`; NDSS `capture/pdp_extract.py`.
- Not run: Docker, `thv`, agentgateway, any downloaded binary. Not verified: which of the N-01 to N-05 forms
  agentgateway 1.7.0 and ToolHive 0.66.0 accept.
- Order of work: `IMPLEMENTATION_NOTES.md` §10 was read after my checks. One exception: a `grep` for the R-11
  sentence printed four lines of the §10 table after the probes for R-01 to R-09 were done and before I
  tested N-11; it did not change a result.
