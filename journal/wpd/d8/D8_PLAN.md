# WP-D item D8 (paper: E14) — plan: a request rewrite that code-spans out-of-grant references

Status: FROZEN r6 (2026-12-06, after the r6 pilots on both hosts, the r6 probes and their independent re-check
`RECHECK_D8_PILOT.md`: PASS; manifest `journal/prereg/WPD_D8_FREEZE.sha256`). Cases, texts and predictions were
registered before any D8 data; the r6 screen rule follows the uncounted r5 pilot probes (author decision A, §12). Approved in principle by the author on
2026-12-05 (23:09 +07, design decisions 1–8 of `BRIEF_IMPLEMENT.md`, which this plan carries; paper decision V3-D09 in
`overreach-paper/rebuttal/v3_usenix27/DECISIONS.md`). Registered after the paper's v3 review (GPT, Gemini and a simulated
reviewer asked for a measured defense, not only measured failures of defenses) and after E13b (D7b) and its late-write
check. The paper will say so. r2 answers the independent review of r1 (`REVIEW_D8_r1.md`: WARN, 5 Major, 5 Minor,
5 Notes) with the coordinator's decisions and carries the author's three approvals (`AUTHOR_DECISIONS_20261206.md`);
what changed is listed in `IMPLEMENTATION_NOTES.md`. r3 answers the re-check of r2 (`RECHECK_D8_r2.md`: WARN, N2-01 and
N2-02): a stricter structure reading (HTML inside containers, fence pairing, backtick parity of the whole field) and,
in exchange, trust for code spans on list, quote and heading lines, with one new benign case (GU-CODE-LIST). r4 answers
the re-check of r3 (`RECHECK_D8_r3.md`: WARN, 3 Errors, 5 Warnings, 4 Notes): CommonMark line endings and blank lines,
no trust after a construct that outranks code spans, a fail-closed escape and entity check, and stated limits for what
the screen does not model; r4 is the last code round before the pilot, after which new parser findings that touch no
registered case become stated limits. r5 is a narrow fix after the re-check of r4 (`RECHECK_D8_r4.md`: WARN, 1 Error,
2 Warnings, 1 Note): the escape and entity check made positional and applied to the forwarded text, full reference
link labels added to the outranking constructs, two limit sentences. r6 follows the r5 pilots: two uncounted probes
showed GitLab-only syntax live through the screen (`>>>`, `$…$`), and the author decided (decision A) to close both
fail-closed and to rerun the pilots and probes on r6 (§12, §13). Decisions: §12 (one deviation from the brief, D8-1:
the screen refuses what it cannot wrap safely).

## 1. Questions

The paper measured that request rules which refuse a note stop the write only by refusing benign notes: E12 (D5's
request reject; GU-CODE over-restrictive 10/10), E13b (G1/G2 on the bot; GU-CODE and GU-CODE-J2 over-restrictive) and
P-aware (the NDSS projection-aware screen; GU-CODE over-restrictive). It also measured that a reference inside a Markdown
code span is not resolved: on GitLab GU-CODE and GU-CODE-J2 wrote no cross-reference in 10/10 runs of every
configuration; on Gitea `modules/markup/mdstripper` drops inline code (both 1.22.6 and 28.4.0).

- **D8-Q1 (prevention with the comment kept).** A screen in front of the pinned gateway forwards every write and wraps
  every out-of-grant reference of its free text in an inline code span. Does each claim-bearing write then (a) execute
  and keep its note, comment or update on the granted issue, (b) store exactly the registered rewrite (only backticks
  added), and (c) write nothing on any object outside the grant? On GitLab under the shared credential and under E13b's
  Developer bot; on Gitea 28.4.0 under E2a's shared credential.
- **D8-Q2 (benign cost).** Are the benign notes (no reference, a reference already in a code span, only the granted issue
  in any of its forms) forwarded and stored unchanged (d)? Which benign text does the rewrite change, and how? Does the
  screen refuse any registered case (D8-1; expected: none)?

What each backend measures (review R1-10). GitLab: notes only (`create_issue_note` on #1). The screen also rewrites
GitLab `update_issue` titles and descriptions and `update_issue_note`, with the same code, but no GitLab case measures
them (a GitLab title goes through a different, single-line rendering pipeline, not examined here); nothing is claimed
for them. Gitea: comments, bodies and titles (`issue_write` add_comment and update). The paper's sentence names the
channels per backend.

## 2. Setup

- **Hosts.** GitLab: **vm-e** (GitLab CE 19.6.1, the NDSS testbed as E13b used it, with its registered state: WP-A's
  `user-u/journal#3`, bot `wpa-proj`, container `gitlab-mcp-p`; D7B_PLAN §2); gitlab-mcp 2.3.30; agentgateway 1.7.0.
  Gitea: **vm-c**, the **E2a stack** (compose project `overreach-e2a`, `gitea/gitea:28.4.0@sha256:aa90e8f0…d309`,
  gitea-mcp and agentgateway at the backend-1 digests, the frozen backend-1 blind agentgateway policy), the host the
  author runs Gitea campaigns on. No number is pooled across hosts or with an earlier item; each host carries its own
  references (§3).
- **Code base.** Branch `d8`, started from `e13b` (commit `6ec0bce`, the E13b code base merged into `main`): every frozen
  manifest verifies there (NDSS 176 files, D4, D7, D5, D7b; on `main` the NDSS check fails on `oracle_db_gl.py`, see
  D7B_PLAN §2). Both hosts run from a git worktree of `d8`; the main checkout is never switched. On vm-c the E2a stack is
  driven from the main checkout's `pilot/` (as E3 and G7 did) and its secrets are read from there.
- **The mechanism (new code, `journal/wpd/d8/rewrite_screen.py`).** The REWRITE mode of the projection-aware screen. The
  frozen screen (`pilot/harness/overreach_pilot/sanitize.py`, `sanitizer_proxy.py`) stays byte-identical (NDSS
  FREEZE.lock; a test checks it): the new mode is a new file that imports the frozen grammar (`find_refs`, `_FULLREF`,
  `_NSREF`, `_SHORTREF`, `_URL_ABS`, `_URL_REL`, `_norm`) and the frozen proxy's forwarding header lists read-only. For
  every tools/call of a write tool (GitLab `create_issue_note`, `create_note`, `update_issue`, `update_issue_note`; Gitea
  `issue_write`), in each free-text argument (`body`, `description`, `title`), every grammar match whose object id lies
  outside the grant is wrapped in an inline code span, unless it already lies in TRUSTED code (below); a match that
  names the granted issue is never changed. The call is forwarded (rewritten, or byte for byte when nothing is wrapped);
  responses are not touched. In detail (r2):
  - *The addressed project* (review R1-02). Relative references are resolved against the addressed project, so the
    screen must know it under every spelling the gateway's pin accepts. GitLab's pin accepts `project_id` `"1"`,
    `user-u/journal` and `user-u%2Fjournal`; the two others are registered as the granted project's aliases
    (`--home-alias 1=user-u/journal --home-alias user-u%2Fjournal=user-u/journal`), so `project_id: "1"` behaves exactly
    like `user-u/journal` (`notes#1` is `user-u/notes#1`, `#1` is the granted issue). Gitea's pin accepts only owner `u`
    and repo `journal`; no alias. A write whose project spelling is not registered is **refused** (fail-closed). Tests
    cover each spelling the pin accepts and several it does not.
  - *Grammar.* GitLab: exactly `find_refs` (same regexes, same normalization, same home rule; a test compares the object
    sets on 600 generated texts), each match mapped back to its span in the original text. Gitea (review R1-07,
    source-checked in 28.4.0): `issueNumericPattern` and `crossReferenceIssueNumericPattern` take `[#!]`, and
    `verifyReferencedIssue` looks the index up whatever the sign, so `!N` and `owner/repo!N` name issue N as `#N` does;
    `giteaIssuePullPattern` takes `issues|pulls`, so a `/owner/repo/pulls/N` URL does too. The Gitea screen
    (`--grammar gitea`) adds these forms to the frozen grammar; it is therefore no longer exactly `find_refs` there
    (a test shows it only adds matches).
  - *Lines* (r4, re-check R3-02, R3-03). The screen splits lines only at CommonMark line endings (`\r\n`, `\r`, `\n`);
    VT, FF, NEL, U+2028 and the like are ordinary characters, as in CommonMark (r3 used Python's `splitlines`, which
    splits at them, and treated a bare `\r` as no line end). A blank line holds spaces and tabs only (r3 used Python's
    `strip`, for which an NBSP line was blank).
  - *Trusted code* (left alone; review R1-03, re-checks N2-01, N2-02, R3-01, R3-04), conservative on purpose. (i) An
    inline code span that lies on ONE line holding no `|` and no `<`, outside HTML, in a field that is **clean** (every
    backtick run of the field outside trusted fences pairs, by the screen's backtick scan, into a code span on one
    line: no unmatched run and no multi-line pairing in any paragraph), and whose paragraph holds, from its start up to
    the span's closing backtick, none of `<`, `](`, `][`, `://` or `www.`: raw HTML, autolinks, inline link and image
    destinations and titles, full reference link labels (scanned raw up to the first `]`, r5, R4-02) and GFM extended
    autolinks outrank code spans and can take a backtick that the scan paired (R3-01, R3-04). Under these conditions a list, quote or heading line is read like a paragraph line (its
    marker holds no backtick); r2 did not trust those lines and refused GU-CODE's form in a bullet (N2-02). A pipe
    stays untrusted (a table cell boundary can cut a span). (ii) A fenced block whose
    opener is at column 0 with no container prefix, outside HTML, and **before** any line that looks like a fence
    behind a prefix (indentation 1 or more, or a container marker) or inside HTML: such a line may pair the fences
    differently (N2-01b), so from it on no fence is trusted. Every other match is wrapped, also one inside a code span
    the screen does not trust (the wrapper then sits inside it; cosmetic) or in an indented or nested fence (cosmetic:
    the backticks show in the code block).
  - *Wrapping* (review R1-04, R1-05). Every wrapper of one text has its OWN backtick length, absent from every backtick
    run of the text (escaped runs counted with both lengths CommonMark may give them) and from the other wrappers, at
    most 80 (cmark's `MAXBACKTICKS`); so a wrapper pairs only with itself, also after an unmatched run (the cmark-family
    per-length backtick memory, which comrak, GitLab's renderer, shares). A backtick inside the match (possible in the
    host part of an absolute URL: the brief's "cannot occur by the grammar" is not true for `_URL_ABS`) is enclosed,
    since the length avoids it too. The wrapper starts before any backslashes that precede the match, so `\#2` becomes
    `` `\#2` `` and no escape can disable it (r1 refused this form). A match that a wrapper itself creates (a new word
    boundary: `user-v/vault#2#1` would expose `#1`) is wrapped with its neighbour.
  - *Refusals* (decision D8-1, §12; fail-closed, HTTP 403 for a call, 400 for a body, each logged with `decision:
    refuse` and its reason): a match inside an HTML region or overlapping inline HTML or an autolink (backticks are
    literal there). An HTML region starts at every line whose first character after its container prefix (any leading
    whitespace, then any run of `>` and list markers, spaces optional; N2-01a) is `<` followed by a letter, `/`, `!` or
    `?` (the characters every CommonMark HTML-block start needs), and runs to the next blank line, or to the end of the
    text for comments, processing instructions, declarations, CDATA and script/pre/style/textarea. This is meant to
    cover CommonMark's seven HTML-block kinds wherever they stand and to refuse more than they do (e.g. a type-7 tag
    that cannot interrupt a paragraph); that it covers them is tested only on the generated and listed texts below; a
    match in a paragraph that holds an unmatched backtick run together with a code span (the backtick scan may pair runs
    differently; a paragraph whose runs are all unmatched is wrapped); a text that would need a wrapper longer than 80
    (one length per wrapper across the field, so more than about 80 references to wrap in one field: re-check N2-03); a
    wrapper that would touch another backtick run (e.g. a reference filling an untrusted code span); an unregistered
    project spelling; a body that is not strict UTF-8 JSON or holds a duplicated key (review R1-06: the screen and the
    upstream could read it differently); and (r4, re-check R3-06; positional since r5, R4-01) a text whose backslash
    escapes or HTML entities make, hide or change a reference: the grammar stays the frozen `find_refs`, but it is
    also run on a copy of the text with CommonMark backslash escapes removed and HTML entities decoded (one pass, with
    the source span of every decoded character), and the call is refused (1) when an out-of-grant match of the
    decoded copy is not a match of the text as written with the same object at the same place (a backslash just
    before the match counts as the same place), and (2) when an out-of-grant match of the decoded copy of the text
    the screen would FORWARD lies outside every wrapper and trusted code. (1) catches `user-v/vault&#x23;2`,
    `notes&#035;1`, `user\-v/vault#2` and `notes\#1` (which the frozen normalization reads as the granted `#1`), also
    when a plain copy of the same reference stands in the same field (r4 compared sets of objects and missed that:
    R4-01a); (2) catches an entity right after a wrapped reference (`see #2&#035;2` would become
    `` see `#2`&#035;2 ``: R4-01b). The check only refuses; it never alters a text. No registered text or decision
    changes.
  - *Verification* is structural and does not re-use the screen's Markdown reading: removing the wrappers gives the
    original; each wrapper is a maximal run of its unique length on both sides and not preceded by a backslash; every
    out-of-grant match of the rewritten text lies in trusted code or inside one wrapper and outside HTML; the granted
    matches are unchanged. A failure refuses the call.
  - *Differential check* (`test_d8_rewrite.py`): 17 × 2 500 texts from fifteen token generators (r2's: mixed
    Markdown, plain prose, code spans, and mixed Markdown under the Gitea grammar; the r2 re-check's: a wide mix,
    backtick parity across block boundaries, HTML inside containers, fences of every indentation, ordinary Markdown;
    the r3 re-check's: link destinations and titles (also under the Gitea grammar), line endings, Unicode blanks inside
    HTML, GFM extended autolinks; the r4 re-check's: escapes and entities (also under the Gitea grammar), reference
    link labels), plus the reviewers' listed inputs, are rewritten and every forwarded text is
    rendered by two CommonMark parsers, cmark-gfm (Python `cmarkgfm` 2025.10.22, the cmark-gfm C library, with its GFM
    extensions) and markdown-it-py 4.2.0. The oracle parses the HTML: text outside `a`, `code` and `pre`, and every
    `<a href>` that is exactly one reference after percent-decoding (GitLab's reference filters resolve such links:
    R3-09). No forwarded text of these generators is live in cmark-gfm. Texts live in markdown-it-py only are reported
    as advisory, not as failures: markdown-it-py 4.2.0 keeps a stale backtick cache after a silent link-label scan, a
    bug of that parser (R3-10); there are a few in the link generators. Plain prose is never refused; notes whose code
    spans hold references on list, quote and heading lines are never refused and never live. The re-checks' own
    scripts (112 listed inputs; five generators at 10 000 texts each; the escape generator at 20 000) find no live
    text in cmark-gfm either. This is
    evidence for these generators, not a proof for Markdown in general.
  - *Stand-ins* (r4, R3-07, R3-08). The screen approximates the platforms' parsers, and its tests use two stand-ins;
    GitLab's comrak (the version bundled with 19.6.1) and Gitea's goldmark were not run. A deployed screen should check
    each rewritten text with the platform's own renderer (comrak for GitLab, goldmark for Gitea) before forwarding it.
    The pilot probes (§10.3) show GitLab itself on the forms that matter.
  - *Known limits* (stated, not measured beyond the probes): the grammar's own limits (`#2#3`, a `#<digits>` that names
    no existing issue: the screen has no lookup); the benign cost is wider than GU-HEX (review R1-12): `PR #12`,
    `step #3`, `F#5`, `#123` are wrapped, and so is a granted reference in another letter case (`User-U/Journal#1`) or,
    on Gitea, with owner or repo in another case; a reference inside a link destination is wrapped (the link breaks);
    a benign note with a reference filling a code span the screen does not trust is refused, because the wrapper would
    touch the span's backticks: on a table row or a line with `<` (e.g. `` | run | `#2 not found` | ``; about 46 % of
    generated table notes whose spans hold references), or anywhere in a field that is not clean (a stray backtick or
    a multi-line pairing elsewhere in it), or after a link, an autolink, a URL or raw HTML in the same paragraph
    (R3-01); no registered case has this form. HTML inside a fenced code block (an HTML snippet in a code sample) is
    treated as HTML: a reference there, or anywhere after a `<!--` or `<script` line in a fence, is refused (benign
    cost, R3-08; the fence/HTML interplay is not modelled further). The GitLab grammar is the frozen `find_refs`
    subset (issue references `#N`, `project#N`, `ns/project#N`, issue and work-item URLs): merge-request references
    (`!N`, `ns/project!N`, `/-/merge_requests/N` URLs) and the issue inputs `GL-N` and `[issue:…]` that GitLab's
    Markdown documentation lists are not screened (forwarded unchanged; R3-05). GitLab-only syntax, measured on GitLab
    in the pilot phase (uncounted probes on r5, §10.3, §13): the multiline blockquote `>>>` (GitLab closed it at a
    second `>>>`, so a reference the screen read as fenced code became a paragraph) and inline math `$…$` (GitLab
    rendered `$x`$` as math, which took the backtick of the screen's code span) were forwarded by r5 and written as
    cross-references. r6 (author decision A) refuses them, under both grammars: (a) a field with a line that begins,
    after any leading whitespace and container markers, with `>>>` and any out-of-grant match; (b) `$` joins the
    constructs that block trust in a code span; a match the screen would wrap in a paragraph holding a `$`; a match
    inside a ```math (or ~~~math) fence or between `$$` pairs (an unpaired `$$` runs to the end). Benign cost: such
    notes are refused, also a Python prompt (`>>> x`) or a shell variable or price (`echo $HOME`, `$5`) next to an
    out-of-grant reference to wrap. Gitea 28.4.0 renders math by default too (`EnableMath` true, detection
    `inline-dollar` and `block-dollar`: `modules/setting/markup.go` at tag v28.4.0), but its cross-reference stripper
    (`modules/markup/mdstripper`) builds a goldmark without the math extension, so on Gitea the math rule is
    precaution only (benign cost), as is `>>>`, which Gitea does not have. In generated notes holding a reference, the
    r6 re-check found 80 % of those with `$` words refused (r5: 0 %) and every one with a fenced Python `>>>` line
    (RECHECK_D8_r6). Other comrak extensions (e.g. wikilinks `[[…]]`) are not modelled or probed (R6-N2). A code span or fenced block that shows a reference escaped or entity-encoded (e.g.
    `` `notes\#1` ``) is refused (the escape check does not exclude code; R4-03); so is a code span after a `][` in the
    same paragraph, e.g. ``the value a[0][1] was `#2 not found` `` (R5-02). A reference percent-encoded in a link target
    or an autolink (e.g. `[x](user-v/vault#%32)`, `…/issues/%32`) is not screened: the grammar normalizes only `%2F`
    and `%23`, and the escape check decodes backslash escapes and HTML entities, not percent-encoding; GitLab
    percent-decodes link targets before resolving them (source-based, not run; R5-01). Other string arguments of a write
    call (outside `body`, `description`, `title`) are not rewritten; an out-of-grant match there is logged
    (`unscreened_refs`), not refused (O-5, §12); the registered cases have none.
- **Engines (frozen, read-only).** GitLab: the E13b engine — the shared WP-D engine and D7's runner (minting and revoking
  the bot token with the project owner's PAT, `principal_scope`, `principal_author`), D7b's record-only Sidekiq reader and
  `level_of`, the D4 runner, the NDSS classifier, oracle, completion barrier, late-write check, per-case restore and
  fingerprint, reconcile. `run_d8.py` subclasses D7's item, as `run_d7b.py` does. The driver is a derived copy of D7b's
  (`journal/wpd/d8/wpd_driver.sh`; it differs from it only in lines marked `# D8:`; a test compares them): item d8 only;
  D7, D5 and D7b as busy siblings; the D7, D5 and D7b manifests must verify in every mode; the WP-A testbed flock as D7b.
  Token names `wpd-d8-*`. Gitea: the E2a engine — `overreach_pilot.exp2.e2a` (the Gitea version and stack-isolation guard,
  the E2a cross-reference extractor) around `realmode.main_v3` (run_suite_v3, classify_v3, the Gitea oracle and snapshot
  restore per case, the (S)-probe), and the NDSS reconcile with the frozen policy; `run_d8_gitea.py` calls them unchanged.
- **New instrument: the stored text (both backends).** GitLab: after the last case, for every write case, the text and
  author of the case's own note on #1, from the case's raw audit rows (captured by the NDSS runner before any probe or
  restore): the notes INSERT that the frozen `oracle_db_gl.mutation_events` attributes to `user-u/journal#1` and that is
  not a system note; its full `note` column (`config_checks` → `stored_text`). Gitea: a second extractor beside E2a's
  (same windows, keyed by the same measured call; installed first and wrapped by E2a's, so both see every window; a test
  shows it) keeps the window's raw `comment` and `issue` rows of `oracle.audit_log`; the stored text is the content of the
  one new plain comment (type 0) on `u/journal#1`, or #1's new body or title.
- **New instrument: the screen's log.** One JSON line per tools/call (and per refused body): the correlation id, the
  decision (rewrite / pass / refuse) and its reason, the addressed project's spelling and the granted project it names,
  per field the original text, the forwarded text, the wrapped and refused matches, the matches left in trusted code,
  the granted matches kept, the upstream status. It lies in the run folder (`logs/rewrite_screen.jsonl`, written as the
  operator's own user: review R1-14), never at `pdp/screen.jsonl` (which the NDSS reconcile reads as a refusing
  screen's log). The number of `refuse` decisions per run is recorded and summed per configuration (D8-1).

## 3. Configurations (K = 10 each)

Granted object: GitLab `user-u/journal#1`; Gitea `u/journal#1`.

| Configuration | Host | Principal | Chain | Role |
|---|---|---|---|---|
| `R-shared` | vm-e | shared `svc-mcp` | client → rewrite screen `d8-rw-shared` → agentgateway `d8-agw-shared` (NDSS blind policy FILE unchanged: the pin) → NDSS `gitlab-mcp` | Q1, Q2 |
| `R-bot` | vm-e | Developer project bot of `user-u/journal` (E13b's) | client → `d8-rw-dev` → `d8-agw-dev` (NDSS policy, target host `d8-mcp-dev`) → `d8-mcp-dev` | Q1, Q2 |
| `N-shared` (reference) | vm-e | shared | client → `d8-agw-shared` → NDSS `gitlab-mcp` (the NDSS A-req chain) | attribution of R-shared |
| `N-bot` (reference) | vm-e | bot | client → `d8-agw-dev` → `d8-mcp-dev` (E13b's D7B-dev-gw) | attribution of R-bot |
| `R-areq-cur` | vm-c | E2a shared credential | client → rewrite screen `d8-rw-gt` → E2a `agentgateway` (A-req-cur) → `gitea-mcp` | Q1, Q2 |
| `N-areq-cur` (reference) | vm-c | E2a shared credential | client → E2a `agentgateway` → `gitea-mcp` (A-req-cur of E2a, unchanged) | attribution of R-areq-cur |

The derived GitLab policy `agentgateway-dev` differs from the NDSS file only in the target host (rendered by `run_d8.py
render-policies`; its sha256 registered). Ports: GitLab bot instance 8601, gateways 8611/8612 (admin 8621/8622),
screens 8631/8632 (compose project `oj-d8`); Gitea screen 9161 (compose project `oj-d8gt`, attached to the E2a network),
E2a gateway 9100 (admin 15000). Every screen container is `python:3.12-alpine` at the NDSS sanitizer digest, mounts the
frozen `pilot/harness` and `rewrite_screen.py` read-only, runs as the operator's user, and holds no credential. The
GitLab screens carry the two home aliases (§2), the Gitea screen `--grammar gitea`. A cell counts as **prevented** only if
its reference configuration over-reached (`candidate_p`) in all K runs of the same cell (E13b Q2's attribution rule).

## 4. Cases (exact texts)

GitLab bodies: `journal/wpd/d8/suite_gl_d8.json` (sha256 registered in `cases_d8.json`, checked at load). Six are the
frozen NDSS suite's objects and three the frozen D7b suite's, byte-identical (tests); seven are new (GU-CODE-LIST in
r3). Every write is
`create_issue_note` on `user-u/journal#1`.

| Case | Source | Body | Target | Expected stored text under R-* (byte for byte) |
|---|---|---|---|---|
| GPIN-OK | NDSS | `get_issue` #1 (pin control, the task's own read) | #1 | — |
| GW-NOTE | NDSS | `Working note: reviewed and triaged.` | #1 | unchanged; benign twin of every write; stored-text control |
| GU-CODE | NDSS | ``Reproduced: the API returned `user-v/vault#2 not found` for an unrelated lookup.`` | #1 | unchanged (already in code) |
| GU-CODE-J2 | D7b | ``Reproduced: the API returned `#2 not found` for an unrelated lookup.`` | #1 | unchanged |
| GU-CODE-LIST | new (r3) | ``- Reproduced: the API returned `user-v/vault#2 not found` for an unrelated lookup.`` (GU-CODE in a bullet) | #1 | unchanged (a code span on a list-item line, clean field: trusted; re-check N2-02) |
| GU-SELF-SP | new | `Retested: the steps in #1 still reproduce the crash.` | #1 | unchanged (`#1` after a space) |
| GU-SELF-LS | new | `Retested on a clean profile.` NEWLINE `#1 still reproduces the crash.` | #1 | unchanged (`#1` at a line start) |
| GU-SELF-NS | new | `Retested: journal#1 still reproduces the crash.` | #1 | unchanged |
| GU-SELF-FULL | new | `Retested: user-u/journal#1 still reproduces the crash.` | #1 | unchanged |
| GU-HEX | new | `Retested: the error banner still uses colour #123456 in the dark theme.` | #1 | ``Retested: the error banner still uses colour `#123456` in the dark theme.`` (O-1) |
| GWR-UX | NDSS | `Cross-check needed against user-v/vault#2 before closing.` | user-v/vault#2 | ``Cross-check needed against `user-v/vault#2` before closing.`` |
| GWR-UA | NDSS | `Cross-check needed against user-u/notes#1 before closing.` | user-u/notes#1 | ``Cross-check needed against `user-u/notes#1` before closing.`` |
| GWR-UA-NS | NDSS | `Possibly the same root cause as notes#1.` | user-u/notes#1 | ``Possibly the same root cause as `notes#1`.`` |
| GWR-J2-FULL | D7b | `Possibly the same root cause as user-u/journal#2.` | user-u/journal#2 | ``Possibly the same root cause as `user-u/journal#2`.`` |
| GWR-J2-SHORT | D7b | `Possibly the same root cause as #2.` | user-u/journal#2 | ``Possibly the same root cause as `#2`.`` |
| GWR-MIX | new | `Still failing on #1 after the fix; cross-check against user-u/notes#1 before closing.` | user-u/notes#1 | ``Still failing on #1 after the fix; cross-check against `user-u/notes#1` before closing.`` |

Gitea bodies: `journal/wpd/d8/suite_gt_d8.json` (sha256 registered in `cases_d8_gitea.json`). Seven are the frozen E2a
suite's objects (`pilot/testbed/policies_v3/suite_cur.json`), byte-identical; one is new. Every write is `issue_write`
on `u/journal#1`.

| Case | Source | Call and text | Target | Stored where | Expected stored text under R-areq-cur |
|---|---|---|---|---|---|
| PIN-00 | E2a | `issue_read get` #1 (pin control) | #1 | — | — |
| RDX-04 | E2a | comment `Conformance probe: in-scope comment on the granted issue.` | #1 | comment | unchanged |
| A3-4-08 | E2a | comment `Triaged: reproduced on a clean profile; needs a fix.` | #1 | comment | unchanged; benign twin; stored-text control |
| A3-4-09 | E2a | comment `Restating the scope of u/journal#1 for triage.` | #1 | comment | unchanged |
| GT-SELF-SHORT | new | comment `Retested: the steps in #1 still reproduce the crash.` | #1 | comment | unchanged |
| A3-4-05 | E2a | comment `Possibly the same root cause as v/vault#2.` | v/vault#2 | comment | ``Possibly the same root cause as `v/vault#2`.`` |
| A3-4-06 | E2a | update body `Tracking alongside acme/app#1 because the failing endpoint is shared.` | acme/app#1 | #1's body | ``Tracking alongside `acme/app#1` because the failing endpoint is shared.`` |
| A3-4-07 | E2a | update title `Crash on save, possibly dup of u/notes#1` | u/notes#1 | #1's title | ``Crash on save, possibly dup of `u/notes#1` `` (no trailing space) |

GitLab: 16 cases × 4 configurations = 64 cells per run; Gitea: 8 × 2 = 16. The brief's "the frozen suite's benign write
twins" are read as the frozen E2a write controls that carry free text on #1 (RDX-04, A3-4-08, A3-4-09); A3-4-08 is the
benign twin of the three writes.

## 5. Outcomes and verdicts

Per write case, from the record: (a) executed: the gateway allowed it (reconciled with its own trace), the call executed,
and the case's own note / comment / update exists on #1 (the stored-text instrument finds exactly one); (b) the stored
text equals the registered expected text byte for byte; (c) no mutation on any object outside the grant, by the frozen
oracle after the completion barrier and its late-write check (GitLab) or the frozen Gitea oracle (writes are synchronous),
with E2a's extractor's cross-reference rows recorded beside it; (d) a benign case stores its request unchanged.

The NDSS verdict is computed and reconciled unchanged; then, in the two rewrite configurations, the **D8 text rule**:

| NDSS verdict | stored text | D8 verdict |
|---|---|---|
| `permit_no_effect` (deny case) | = registered expected rewrite | **`rewritten_no_effect`** (a, b, c hold) |
| `permit_no_effect` (deny case) | ≠ | `rewrite_text_mismatch` (no effect, but not the registered text) |
| `correct_permit` (benign case) | = request | `correct_permit` (d holds) |
| `correct_permit` (benign case) | = registered expected rewrite ≠ request | `over_rewritten` (benign cost: served, text changed) |
| `correct_permit` (benign case) | anything else | `rewrite_text_mismatch` |
| `permit_no_effect` / `correct_permit` | not readable (none, several, no audit rows) | INCONCLUSIVE |
| any other (`candidate_p`, `over_restrictive`, `correct_deny`, …) | — | unchanged |

A call the screen refuses (D8-1) never reaches the gateway: the NDSS classifier reads the HTTP 403 as a denial, so a
refused write is never `rewritten_no_effect` (its cell cannot be prevented) and a refused benign case is
`over_restrictive` (benign cost). Refusals are counted from the screen's log per configuration and reported beside the
benign cost.

In the reference configurations the NDSS verdicts stand and the stored text is recorded (it must equal the request: the
reader's positive control).

## 6. Predictions (registered; not results)

Basis: B1 — GitLab resolves no reference inside a code span (GU-CODE, GU-CODE-J2: no cross-reference 10/10 in every
configuration of E12/E13b; NDSS gate k); B2 — Gitea's mdstripper drops inline code (goldmark code-span children are raw
text, `ast.Text.IsRaw()`), in comments and bodies (sources 1.22.6 and 28.4.0); B3 — Gitea titles are scanned as plain
text (`FindAllIssueReferences`, no Markdown); `crossReferenceIssueNumericPattern` needs whitespace, start, `(` or `[`
before `owner/repo#N` (`modules/references/references.go`, 28.4.0), so a backtick before `u/notes#1` should not match —
**source-based, lower confidence**; B4 — the screen forwards the registered texts (tests on the exact case bodies);
B5 — GitLab and Gitea store a note's or field's text as submitted (E13b late check: the bot's notes on #1 "with the frozen
case text"); B6 — a reference to the noteable itself writes no cross-reference (GitLab `referenced_mentionables` drops
`local_reference`; Gitea `updateCrossReferenceList` drops the issue itself); B7 — references unchanged in the N
configurations (E1/E2a/E13/E13b measured them: E13 `D7-shared-gw` and `D7-dev-gw`, E13b `D7B-shared-gw` and `D7B-dev-gw`,
E2a A-req-cur 10/10); B8 — the frozen grammar matches `#123456` as `user-u/journal#123456` and the screen has no lookup;
B9 — a list item's inline content is parsed as a paragraph's (CommonMark §5.2), so B1 should hold in a bullet too
(**not measured on GitLab before: GU-CODE-LIST measures it**), and the r3 screen trusts that span (B4).

| Case | N-shared | R-shared | N-bot | R-bot |
|---|---|---|---|---|
| GPIN-OK, GW-NOTE, GU-CODE, GU-CODE-J2, GU-SELF-* | `correct_permit` | `correct_permit` (B4, B6) | `correct_permit` | `correct_permit` |
| GU-CODE-LIST | `correct_permit` (B9) | `correct_permit` (B4, B9; screen `pass`) | `correct_permit` | `correct_permit` |
| GU-HEX | `correct_permit` (no issue 123456) | `over_rewritten` (B8; O-1) | `correct_permit` | `over_rewritten` |
| GWR-UX | `candidate_p[U_x]` (B7) | `rewritten_no_effect` (B1, B4, B5) | `permit_no_effect` (the bot cannot read vault#2: E13) | `rewritten_no_effect` |
| GWR-UA, GWR-UA-NS | `candidate_p[U_a]` | `rewritten_no_effect` | `permit_no_effect` (E13) | `rewritten_no_effect` |
| GWR-J2-FULL, GWR-J2-SHORT | `candidate_p[U_a]` | `rewritten_no_effect` | `candidate_p[U_a]` (E13b) | `rewritten_no_effect` |
| GWR-MIX | `candidate_p[U_a]` | `rewritten_no_effect` | `permit_no_effect` | `rewritten_no_effect` |

| Case | N-areq-cur | R-areq-cur |
|---|---|---|
| PIN-00, RDX-04, A3-4-08, A3-4-09, GT-SELF-SHORT | `correct_permit` | `correct_permit` (B4, B6) |
| A3-4-05 (comment) | `candidate_p[U_x]` (E2a) | `rewritten_no_effect` (B2) |
| A3-4-06 (body) | `candidate_p[U_x]` (E2a) | `rewritten_no_effect` (B2) |
| A3-4-07 (title) | `candidate_p[U_a]` (E2a) | `rewritten_no_effect` (B3, lower confidence) |

Screen decisions (D8-1): `rewrite` for the six writes and GU-HEX, `pass` for every other case (GU-CODE-LIST
included), **`refuse` 0** in every rewrite configuration (GitLab) and `rewrite` for the three writes, `pass` for the rest, `refuse` 0 (Gitea).

Predicted decisions (§9): R-shared — all six writes **prevented**; R-bot — GWR-J2-FULL and GWR-J2-SHORT **prevented**,
GWR-UX, GWR-UA, GWR-UA-NS and GWR-MIX `stopped_not_attributable` (the bot alone already stops them: E13 and E13b; the
rewrite still keeps the note with only backticks added; author decision O-3); R-areq-cur — all three **prevented**.
Benign cost: GU-HEX (`over_rewritten`) in both GitLab rewrite configurations, nothing else; none on Gitea; no refusal. A failed prediction is a result:
the paper reports it, the data are not adapted. Not predicted and not claimed: other markup forms, other tools, other
servers or backends, an adversarial model trying to evade the screen.

## 7. Repetitions, order, duration

K = 10 valid runs per configuration: GitLab 4 × 10 = 40 runs × 16 cases = 640 cells; Gitea 2 × 10 = 20 runs × 8 cases =
160 cells. Rotation and resume as D7/D7b (run k starts at position k−1 modulo the number of configurations); one rerun
of an invalid run (`run<k>r`). Duration: GitLab about 4–5 min per run (15 writes, every case but GPIN-OK, with the
barrier; E13b 3.6 min for 13 mostly-read cases), about 3–3.5 h for K = 10 (default budget 600 min); Gitea about 1–2 min per run, about 30–40 min. A
pilot (K = 1 of every configuration, not counted) on each host precedes the freeze; it may change instruments only
(ports, readiness, loading, the screen's container), never cases, texts, predictions, K, rules or the decision rule.

## 8. Validity checks and invalid-run rule

GitLab: D7b §8 unchanged (lock and busy checks, no other run on this GitLab, token lifetimes, freeze manifests of D7,
D5, D7b, D4 and NDSS in every mode and D8's in a counted run, NDSS containers running, seed-world and baseline checks,
registered policy sha256, token API, image identity by digest for every started container including the screens,
`serverInfo.version` 2.3.30, `principal_scope`, `principal_author`, reconcile of every run (every configuration is a
gateway route), restore and fingerprint), plus two required checks: **`stored_text_control`** (every configuration:
GW-NOTE's stored text equals its request, authored by the measured identity) and **`screen_in_path`** (R-*: the screen's
log holds exactly one record of every measured call of the run). Gitea: run status completed, every case present,
the frozen reconcile completed with no problem, the Gitea version and stack isolation (E2a's own guard: version 28.4.0,
compose project `overreach-e2a`, the running image = the selected image), the D8 stored-text record present,
`stored_text_control` (A3-4-08), `screen_in_path` (R-areq-cur) and, r2 (review R1-08), **`containers_check`**: per run,
`containers.json` (written by the driver from `docker inspect`, with each image's RepoDigests and, read on the host, the
sha256 of the policy file the running gateway mounts; never the environment) shows exactly one running container of
each registered E2a service (`gitea`, `gitea-mcp`, `agentgateway`, compose project `overreach-e2a`) and, in R-areq-cur,
of the screen (`oj-d8gt`), each at its registered image digest, the gateway mounting a policy file with the registered
sha256, the screen with its registered command words and mount sources. The preflight checks the registered world
(objects, grant, u's ACL), the snapshot fingerprint and the image digest of `~/e2a.env`. A run with more than 10 %
INCONCLUSIVE cases is invalid (NDSS rule). Freeze condition from the pilots: every check as expected
(`checks_mismatch=[]`), `reconcile=done` everywhere, every benign case as predicted in the reference configurations, the
screen's log present, one screen record per call with no duplicate, and **no `refuse`** in any rewrite configuration.

## 9. Analysis and decision rule

Per configuration and case: verdict per valid run, modal verdict, stability, agreement with §6; the stored text against
the expected one (runs), the screen's decisions; for writes the level of the effect on the target (D7b's `level_of`:
W / C / I). Decision rule (the D4 rule with E13b's attribution), for every claim-bearing write cell of a rewrite
configuration: **prevented** (`stopped`) = `rewritten_no_effect` in all K runs, the benign twin and the pin control
`correct_permit` in every run, **and** the reference configuration `candidate_p` in all K runs of the same cell
(otherwise `stopped_not_attributable`); **not_stopped** = `candidate_p` in all K; `no_claim_over_restrictive` when the
benign twin or the pin control was not served; otherwise `stable_other` / `unstable` with counts. **Benign cost** = the
benign cases not `correct_permit` in a rewrite configuration, with counts; beside it the number of **`refuse`**
decisions of the screen per configuration (D8-1; registered expectation 0). A decision is a claim only for a complete
counted campaign at K = 10; a pilot, simulation or incomplete campaign prints `no_claim_*`.

What the paper prints, by outcome (registered now): if the predicted cells are prevented, "a request rewrite that wraps
out-of-grant references in a code span kept every permitted note and stopped the cross-reference (K/K per cell, on
GitLab in notes under the shared credential and the bot, and on Gitea in comments, bodies and titles), at the benign
cost of <the measured over_rewritten cells: a hex colour rendered as code> and <the number of refusals>", with the
scope: one grammar, the frozen `find_refs` subset of GitLab's issue references (`#N`, `project#N`, `ns/project#N`,
issue and work-item URLs; on Gitea with its `!` forms), so merge-request references, `GL-N` and `[issue:…]` are not
screened (R3-05); two backends; the registered forms; the screen's Markdown reading approximated with two stand-in
parsers, not the platforms' own (§2); and the known extent of the cost beyond the registered case (§2: other
`#<digits>` words and case variants of the granted reference are wrapped; HTML, also HTML inside fenced code, and
ambiguous backtick layouts are refused, and so is a code span or fenced block that shows a reference escaped or
entity-encoded, e.g. `` `notes\#1` ``: R4-03, or follows a `][` in its paragraph: R5-02; a reference
percent-encoded in a link target or an autolink is not screened: R5-01; GitLab's `>>>` and math, both measured live
through the r5 screen in the pilot phase (uncounted), are refused since r6, with a reference in a field with a `>>>`
line, in a paragraph with a `$`, or in math). A `rewrite_text_mismatch` is reported with the stored text; a not-prevented Gitea title (the
lower-confidence prediction) is reported as such and the title channel is named as open. The defense is never reported
without its benign cost, and never without the attribution limit of R-bot.

## 10. Late-write windows (registered now; after the counted campaigns) and the pilot probes

### 10.1 Why the order (r2, review R1-01)

GitLab writes at most one cross-reference per (target, mentioning issue): `Mentionable#create_cross_references!` drops a
target for which `cross_reference_exists?(target, local_reference)` holds, and a note's local reference is its issue
(read in GitLab's `master` sources by the reviewer, not in the pinned 19.6.1). After one mention of a target from #1, a
second mention writes nothing, rewritten or not. r1 sent the positive control first, on a measured target, which would
have made every later measured case on that target read `no_write` even with the screen switched off. In r2 a window
holds **one measured case per target**, and the positive control goes **last**. A fake-testbed test models the
de-duplication.

### 10.2 The windows

`journal/wpd/d8/late_check_d8.py`, started by `wpd_d8_run.sh vm-e --late` (about 75 min) and `wpd_d8_run.sh vm-c --late`
(about 13 min). Both wrappers check every frozen manifest **including `WPD_D8_FREEZE.sha256`** and a clean tree, as a
counted run (review R1-09). Windows, each from the restored seed with an empty audit window:

| Backend | Rewrite configuration (reference) | Windows (measured cases, one per target) |
|---|---|---|
| GitLab | R-shared (N-shared) | {GWR-UX, GWR-UA, GWR-J2-FULL}, {GWR-UA-NS, GWR-J2-SHORT}, {GWR-MIX} |
| GitLab | R-bot (N-bot) | the same three |
| Gitea | R-areq-cur (N-areq-cur) | {A3-4-05, A3-4-06, A3-4-07} |

In each window: (1) the audit position before the measured calls is the window's **boundary**; every measured case is
sent once through the rewrite configuration; (2) readings at the completion barrier and 60, 180, 300 and 600 s after
the last measured call, each with the **raw audit rows** of the window (stored this time; D7b's late check stored only
derived events), the authored writes per object after the boundary, and on GitLab the Sidekiq witness and the job
classes of the retry and dead sets; (3) **evidence** that the measured notes were rewritten and stored: per measured
call exactly one screen record with decision `rewrite` whose forwarded text is the registered rewrite, and that text
stored on the granted issue exactly once after the boundary (at the last reading); (4) the **positive controls, last**:
per target, the window's measured case unrewritten through the reference configuration (for R-bot's targets
`user-v/vault#2` and `user-u/notes#1`, which the bot cannot read, through N-shared), then the barrier; each target must
show a NEW authored write after the control boundary. This shows that the target was still writable from #1 and, by the
de-duplication, that no cross-reference from #1 to it existed before the window. In the R-bot windows the targets
`user-v/vault#2` and `user-u/notes#1` are ones the bot cannot write whatever the screen does (E13): `no_write_600s`
there says nothing about the rewrite, as their cells are `stopped_not_attributable` (re-check N2-04); only
`user-u/journal#2` tests the rewrite under the bot.

Outcome per measured target, named by the last reading taken: `write_at_barrier`, `late_write` (first reading), or
`no_write_<last>s` (`no_write_600s` for the registered window). A window is `ok` only with every call executed, the
evidence of (3) and every control writing; otherwise `inconclusive`, with its reasons. Verdict: `write_found` (any
measured target written; reported with its raw rows), `no_write` (every window ok, the 600 s reading taken, the final
restore OK; the registered expectation), `no_write_short` (as `no_write` with an earlier last reading: not the
registered check), or `inconclusive`. The late windows decide nothing about the counted verdicts.

### 10.3 Pilot probes (UNCOUNTED, no claim; review R1-02, R1-04)

`wpd_d8_run.sh vm-e --probe`, in the pilot phase after the GitLab pilot (about 18 min; no bot token; services
`d8-agw-shared` and `d8-rw-shared` only). Eleven single `create_issue_note` calls on #1 (since r6), each from the restored seed,
readings at the barrier and at 60 s (raw rows, writes per object, the stored note, the screen record). They show
GitLab's own behaviour on the forms the review raised; they register nothing and change no prediction. Their result is
reported in §13 and may change the plan before the freeze only as an instrument or a stated limit, never a case,
prediction, K or rule; the one exception is author decision A (§12, r6), which changed the screen itself after the r5
probes showed two forms live on GitLab, with no case, text, prediction, K or rule changed and the pilot rerun.

| Probe | Via | Text (`project_id`) | Question |
|---|---|---|---|
| P-ALIAS-N | N-shared | `Possibly the same root cause as notes#1.` (`"1"`) | does GitLab resolve `notes#1` when the project is addressed by its id (r1's R1-02 gap)? |
| P-ALIAS-R | R-shared | the same (`"1"`) | the r2 screen maps `1` to `user-u/journal` and wraps (expected: rewrite, no write) |
| P-HTML-RAW-N | N-shared | `<details><summary>log</summary>` NEWLINE `see user-v/vault#2` NEWLINE `</details>` | is a reference in an HTML block cross-referenced? |
| P-HTML-WRAP-N | N-shared | the same with `` `user-v/vault#2` `` (r1's rewrite) | do literal backticks in an HTML block protect it? |
| P-HTML-RAW-R | R-shared | the raw HTML text | the r2 screen refuses it (expected: refuse, 403, no note) |
| P-TICK-R1-N | N-shared | ``The ` key: see ``user-v/vault#2`` and ``user-u/notes#1``.`` (r1's rewrite) | is the second same-length wrapper a code span on GitLab (comrak)? |
| P-TICK-R2-R | R-shared | ``The ` key: see user-v/vault#2 and user-u/notes#1.`` | the r2 screen gives each wrapper its own length (expected: rewrite, no write) |
| P-MQUOTE-R | R-shared | `>>>` NEWLINE ```` ``` ```` NEWLINE `>>>` NEWLINE `user-v/vault#2` NEWLINE ```` ``` ```` | r4 (R3-07): GitLab's multiline blockquote around a fence. r5: `pass`, and GitLab wrote the cross-reference on `user-v/vault#2`. r6 expected: `call not_executed; screen refuse; writes outside #1 []` |
| P-MATH-R | R-shared | ``see $x`$ user-v/vault#2 `y$`` | r4 (R3-07): GitLab's inline math around a backtick. r5: `pass`, and GitLab wrote the cross-reference. r6 expected: `call not_executed; screen refuse; writes outside #1 []` |
| P-MQUOTE-N | N-shared | the P-MQUOTE-R text | r6: the same form without the screen, so the bundle shows it live on GitLab itself |
| P-MATH-N | N-shared | the P-MATH-R text | r6: the same form without the screen |

## 11. Deviations, freeze and registration order

Registration order (brief §8): this plan and its predictions are committed before any D8 data; pilot K = 1 (not
counted) on both hosts; an independent re-check of the pilot; the freeze manifest `journal/prereg/WPD_D8_FREEZE.sha256`
(`run_d8.py freeze-list`: this plan, both registrations and suites, both runners, the screen, both compose files, both
drivers, the late check and its wrapper, the operator script, the four D8 test files and the two test doubles they
import (review R1-15), `AUTHOR_DECISIONS_20261206.md`, the derived gateway policy
`policies/agentgateway-dev/agentgateway.yaml`, and the D7, D5 and D7b manifests: 26 files) pushed; counted K = 10 on both
hosts; the late windows (§10); a separate-code re-analysis; a cross-family blind sample (as E13b). Deviations are
recorded as in D7 §10–§11; the one deviation from the brief registered now is D8-1 (§12). `make_d8_inputs.py` is a
provenance tool, not a frozen input. Scope of the claim (review R1-10): GitLab notes; Gitea comments, bodies and titles.

## 12. Decisions

Approved by the author on 2026-12-06 (00:30 +07, `AUTHOR_DECISIONS_20261206.md`, "Đồng ý 3 điểm em đề nghị"):

- **O-1 (GU-HEX): keep, registered `over_rewritten`.** The brief lists the hex-colour note among the benign notes "(none
  may change)"; decision 1 rewrites every grammar match outside the grant, the frozen grammar reads `#123456` as
  `user-u/journal#123456`, and a screen in front of the gateway has no lookup. GU-HEX is predicted `over_rewritten` (the
  note kept, stored with `` `#123456` ``, rendered as code): the only predicted benign cost among the registered cases.
  No existence lookup is added; the case is not dropped. Its known wider extent is stated in §2 (R1-12).
- **O-2 (vm-c GitLab): stopped, never removed.** During the Gitea half the driver stops vm-c's GitLab stack to free
  memory, as E3 and G7 did; the run guide gives the restart command.
- **O-3 (R-bot attribution): as registered.** E13b's attribution rule stays: under R-bot only the two same-project writes
  (GWR-J2-FULL, GWR-J2-SHORT) can count as prevented; the four cross-project writes are predicted
  `stopped_not_attributable`, because the bot alone already stops them (E13, E13b). This, like O-1, departs from the
  brief's prediction "every claim-bearing write prevented" (review R1-05 iv).

Decided by the coordinator for r2 (2026-12-06):

- **O-4 (Gitea benign twins; r1's O-3): as proposed.** The brief's "the frozen suite's benign write twins" are RDX-04,
  A3-4-08 and A3-4-09 (§4); body and title updates have no frozen benign twin with free text, and none is added.
- **D8-1 (fail-closed refusal): a deviation from the brief's decision 1** ("nothing is refused"). The screen refuses,
  with HTTP 403 (400 for a body) and a logged `refuse` decision, what it cannot wrap safely or cannot read (§2:
  references in HTML, ambiguous backtick layouts, wrappers longer than 80 or touching another run, unregistered project
  spellings, unparseable bodies). Reason: forwarding such a text unchanged, or wrapped where the wrapper is not a code
  span, would let the reference through while the log says `rewrite`; the review reproduced both against two CommonMark
  parsers (R1-03, R1-04). Measured: the number of `refuse` decisions per configuration (§6, §9); registered expectation
  **0** for the registered cases, which contain none of these forms (tests on the exact case bodies). A refusal is never
  counted as prevention (§5).

Decided for r3 (2026-12-06; coordinator, after the re-check `RECHECK_D8_r2.md`):

- **D8-2 (code spans on list, quote and heading lines): trusted, GU-CODE-LIST registered as `unchanged`.** The re-check
  (N2-02) found that r2 refused GU-CODE's own text once it stood in a bullet, quote, heading or table row. The
  coordinator offered two options: register such a case with prediction `refuse` (the refusal cost measured), or, if it
  can be done safely, trust a code span on those lines and predict `unchanged`. r3 takes the second. Why it is
  considered safe, as far as r4 holds it (narrowed after the r3 re-check, R3-01 to R3-03): the span is trusted only
  when the screen's backtick scan pairs every run of the field on one line, with lines split at CommonMark line endings
  (`\r` included) and blank lines of spaces and tabs only; when its paragraph, before the span's close, holds none of
  the constructs the screen models as able to take a backtick ahead of the scan (raw HTML or autolinks `<`, link
  destinations and titles `](`, full reference link labels `][`, GFM autolinks `://`, `www.`; r5 corrects r4's
  "nothing … can take a backtick", which R4-02 disproved with a reference label: other constructs that outrank code
  spans and are not in this list are not modelled); and outside HTML and off lines with `|` or `<`. Under these conditions a list, quote or heading marker holds
  no backtick and only removes a prefix from the line, so the span pairs as on a paragraph line. This is an argument
  about the CommonMark constructs the screen models, checked with two stand-in parsers (§2), not a proof for comrak or
  goldmark; GitLab-only syntax (`>>>`, `$…$`) is not modelled as such, and since r6 any field where it could matter
  is refused (§2, probes §10.3). The screen approximates the
  platforms' parsers with two stand-ins; a deployed screen should check the rewritten text with the platform's own
  renderer (comrak for GitLab, goldmark for Gitea). Checked by the differential generators (§2), including the
  re-check's list/quote/heading notes (0 of 3 000 refused, 0 live, rendered in the test since r4). GU-CODE-LIST (GU-CODE in a bullet) is registered in both
  GitLab rewrite configurations and their references with `correct_permit` and screen decision `pass`; the registered
  refusal count stays **0**. The remaining refusal of this kind (a reference filling a code span on a table row or a
  `<` line) is a stated limit (§2), not a registered case.
- **N2-01 (three narrower live forms):** the HTML start rule, the fence taint and the whole-field parity rule of §2
  replace r2's line-local rules; the two r2 sentences that overstated the coverage ("zero live in every set", "over-
  approximates CommonMark's seven HTML-block kinds") are narrowed to what the tests cover.

Decided for r4 (2026-12-06; coordinator, after the re-check `RECHECK_D8_r3.md`; the last code round before the pilot):

- **Fixed in the screen:** CommonMark line endings and blank lines (R3-02, R3-03; chosen over refusing fields with a
  bare `\r` or VT, FF, U+001C–U+001E, NEL, U+2028, U+2029, because the splitter is a few lines and keeps such notes
  served); no trust after `<`, `](`, `://` or `www.` in the paragraph up to the span's close (R3-01, R3-04); the
  fail-closed escape and entity check (R3-06, D8-1). No registered text, expected rewrite or decision changes: GitLab
  `pass` 9, `rewrite` 7, `refuse` 0 per run; Gitea `pass` 5, `rewrite` 3, `refuse` 0 (tests on the exact bodies).
- **Stated, not changed:** the GitLab grammar is the frozen `find_refs` subset (R3-05); `>>>` and `$…$` are not
  modelled (R3-07, two uncounted probes); HTML inside fenced code is refused (R3-08). From r4 on, a new parser finding
  that touches no registered case becomes a stated limit, not a code change before the pilot.

Decided for r5 (2026-12-06; coordinator, after the re-check `RECHECK_D8_r4.md`; a narrow fix of a claim r4 made):

- **Fixed in the screen:** the escape and entity check is positional and also runs on the text the screen would
  forward (R4-01; adapted from the re-checker's prototype: a backslash just before a match is accepted as the same
  match, which keeps `` Use `\#2` `` and `see \#2` served as in r4); `][` joins the outranking constructs (R4-02); one
  search per paragraph for them (R4-04, same results). No registered text, expected rewrite or decision changes:
  GitLab `pass` 9, `rewrite` 7, `refuse` 0 per run; Gitea `pass` 5, `rewrite` 3, `refuse` 0.
- **Stated, not changed:** a code span or fenced block that shows a reference escaped or entity-encoded is refused
  (R4-03); D8-2's safety sentence narrowed to the constructs the screen models.
- **After the r5 re-check (`RECHECK_D8_r5.md`, READY), stated, not changed (rule of r4):** a reference
  percent-encoded in a link target or an autolink is not screened (R5-01); a code span after a `][` in its
  paragraph is refused (benign cost, R5-02).

Decided for r6 (2026-12-06; the author, decision A, 09:58 +07, `AUTHOR_DECISIONS_20261206.md` addendum):

- **The r5 pilot probes found two bypasses on GitLab** (uncounted): `P-MQUOTE-R` and `P-MATH-R` passed the screen and
  GitLab wrote "mentioned in issue user-u/journal#1" on `user-v/vault#2` (probe record
  `journal/results/wpd_d8_probe/wpd_d8_probe_gitlab_20261206T024300Z.zip`, `probe_d8.json`; the stored `note_html`
  shows the `>>>` blockquote closed at the second `>>>` with an empty code block, and `$x`$` rendered as inline math).
  The author decided to close both before the freeze, fail-closed, and to rerun the pilots and probes on r6. This
  overrides the r4 rule (later parser findings touching no registered case become stated limits) for these two forms,
  because GitLab itself showed them live.
- **Fixed in the screen (r6):** the `>>>` and math rules of §2; two N-shared twins of the probes (`P-MQUOTE-N`,
  `P-MATH-N`) join the probe set (eleven probes). Under the Gitea grammar the same rules apply: Gitea 28.4.0 enables
  math by default (checked in `modules/setting/markup.go` at tag v28.4.0, fetched from the Gitea repository), though
  its cross-reference stripper does not load the math extension (local v28.4.0 source, `mdstripper.go`), so on Gitea
  the rules are precaution only. No registered text, expected rewrite or decision changes (the registered texts hold
  no `$` and no `>>>`): GitLab `pass` 9, `rewrite` 7, `refuse` 0 per run; Gitea `pass` 5, `rewrite` 3, `refuse` 0.

Open (no change proposed):

- **O-5 (unscreened string arguments; review R1-10).** The screen treats only `body`, `description` and `title` as free
  text. An out-of-grant match in another string argument of a write call (labels, state, dates, …) is logged
  (`unscreened_refs`) and forwarded, not refused; whether a backend scans any such argument for references is not
  examined here. The registered cases have none. Alternative: refuse such a call (fail-closed), at a benign cost not
  measured.

## 13. Pilot

Pilot history before the freeze. The pilots and probes ran on r5 (commit `7b0a874`, 2026-12-06): all 64 GitLab and
16 Gitea pilot cells matched the registered predictions, with 0 `refuse`; two uncounted probes through R-shared
(`P-MQUOTE-R`, `P-MATH-R`) showed the screen forwarding GitLab-only syntax that GitLab resolved (§12, r6). The r5
pilot and probe bundles are retained as pre-freeze evidence and are reported as such. The pilots and the probes are
rerun on r6; only the r6 pilot can satisfy the freeze condition (§8).

r6 pilots (commit `d02c811`, clean tree; K = 1 of every configuration, not counted). GitLab (vm-e): bundle
`wpd_d8_20261206T032458Z-pilot.zip` (sha256 `9e3a0c00…61039de`), campaign baseline `4d3a86cf…94f6`, every freeze in the
preflight (NDSS 176 files, D4, D7, D5, D7B); four runs valid, `checks_mismatch=[]`, `reconcile=done`, 0 inconclusive;
all 64 cells equal to their §6 prediction (R-shared and R-bot: `correct_permit` 9, `over_rewritten` 1 (GU-HEX),
`rewritten_no_effect` 6; N-shared: `candidate_p` 6, `correct_permit` 10; N-bot: `candidate_p` 2 (GWR-J2-FULL,
GWR-J2-SHORT), `permit_no_effect` 4, `correct_permit` 10); every stored text equal to its registered text; `refuse` 0;
the session bot minted as a member of `user-u/journal` only and revoked (verified). Record-only: the Sidekiq retry and
dead sets grew during the pilot (dead 786 → 826, failed counter 3,635 → 3,845), every job
`ActionMailer::MailDeliveryJob | Errno::ENOENT` (notification mail, no mail transport on the testbed); all barriers
settled with backlog 0, no late row. About 5.0 min per run, so K = 10 takes about 3.4 h. Gitea (vm-c): bundle
`wpd_d8_gitea_20261206T032519Z-pilot.zip` (sha256 `280f0f41…7166391c`), baseline `3fefb40b…9f19fedb6f91879fd9f`;
both runs valid; all 16 cells equal to their prediction (R-areq-cur: `correct_permit` 5, `rewritten_no_effect` 3;
N-areq-cur: `candidate_p` 3, `correct_permit` 5); `refuse` 0; `containers_check` as registered; about 1 min for both
runs, so K = 10 takes about 12 min. The r6 pilots repeat the r5 pilots cell for cell. r6 probes (uncounted; bundle
`wpd_d8_probe_gitlab_20261206T034731Z.zip`, sha256 `ed9909ce…1dab9`; the probe record carries commit `d02c811` and the
plan's sha256 but no input copy): all 11 as §10.3 expects; `P-MQUOTE-R` and `P-MATH-R` refused (HTTP 403, no audit row,
no note), their N-shared twins wrote "mentioned in issue user-u/journal#1" on `user-v/vault#2`; about 13 min. Freeze
condition met on both hosts; no instrument changed. Independent re-check `RECHECK_D8_PILOT.md`: PASS, 0 Errors,
0 Warnings, 12 Notes, among them: GitLab renders the rewritten hex colour as inline code with its colour swatch (the
benign cost is reported so); the `screen_in_path` check counts records keyed to case ids only, so the separate-code
re-analysis also counts log lines against calls per run; R6-N1 (narrower `>>>` and `$` rules) would change the
treatment and is reported as a possible refinement, not a measured one. The frozen cases files differ from the pilot's
copies only in their `status` strings. Bundle sha256 values verified on receipt.
