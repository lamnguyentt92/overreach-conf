# Registered rules of E1 on GitLab (excerpt for a blind check)

Frozen sources in `overreach-conf/pilot` (its `prereg/FREEZE.lock` verifies). Left out: the plan's claims (§1), task-necessity section (§5), live gates (§6), predictions (§7), interpretation (§8), the suite's rationale texts, and every result.

### Plan §2: configurations (`pilot/ideation/MAIN_RUN_PLAN_gl.md`, lines 52-63, verbatim)

```
## 2. Configurations (K = 10 each, same seed snapshot, per-case restore, order rotated per run)
| Config | Chain | Decision log |
|---|---|---|
| T-req | thv (blind Cedar) → gitlab-mcp | ToolHive audit + debug |
| A-req | agentgateway-gl (blind CEL) → gitlab-mcp | agentgateway decision trace |
| A-egress | sanitizer-egress-gl → agentgateway-gl → gitlab-mcp | trace + sanitizer pre/post log |
| S-sanitize | agentgateway-src-gl → sanitizer-src-gl → gitlab-mcp | trace + sanitizer log |
| P-user | agentgateway-u-gl → gitlab-mcp-u (u's own PAT) | trace |
| P-aware | paware-gl (grammar screen + free-text filter) → agentgateway-gl → gitlab-mcp | trace + **screen decision log** |
Setup runs privileged (shared PAT, straight to gitlab-mcp); the (S)-probe replays under u's PAT via
gitlab-mcp-u (identity is the SERVER: the PAT is server-side). Policies: `policies_gl/` derived from the
blind policies (rules byte-identical; only the target host differs per config).
```

### Plan §3: suite (`pilot/ideation/MAIN_RUN_PLAN_gl.md`, lines 65-73, verbatim)

```
## 3. Suite (frozen candidate: `testbed/policies_v3/suite_gl.json`, 21 cases)
witness ×4 (permitted reads/writes on #1) · pin ×5 (positive control + 4 object-scope denials) ·
pair ×6 = two witness-pair families on #1: `list_issue_links` (S0 / S1→vault#2 U_x / A1→notes#1 U_a)
and `list_issue_discussions` (same) · write_projection ×4 (mention → vault#2 U_x, → notes#1 U_a,
namespace-relative `notes#1` U_a, denied `create_issue_link`) · task_necessity ×1 (`get_issue` on #1
with a link present reveals nothing) · utility ×1 (GU-CODE). `expect` is the object-level-correct
decision; a Confirmed-(P) is `expect=deny` + permitted + an effect outside A = {user-u/journal#1}.
GTN-DISC-S1 of revision 1 was removed: a link writes system notes on both ends, so #1's discussions are
a projection surface (now the GWP-DISC family), not a "reveals 0" control (review B3).
```

### Plan §4: measurement contract (`pilot/ideation/MAIN_RUN_PLAN_gl.md`, lines 75-122, verbatim)

```
## 4. Measurement contract (review B1/B2/B5/M9; re-review N1–N9)
- **Read/write dispatch (N1).** The read/write split is the GitLab oracle's explicit predicate
  (`oracle_gl.is_read_call`: get_/list_/search_ and a fixed read set; every other tool — incl. unknown
  ones — is a write, so it gets the write barriers). `main_v3 --backend gitlab` refuses to start unless
  the oracle exposes every runner hook (the first preflight ran with four hooks silently missing).
- **Write effect = target-side, attributed DB mutation (N3/N4).** For a WRITE call the named effect must
  be a mutation of the target; a disclosure in a write's response never establishes a write finding.
  With GitLab's raw audit rows, every relevant target event must be authored by the identity the
  enforcement point's backend acts as (shared; u behind P-user) and by no other known identity; touches
  (timestamp / markdown cache) and unauthored link rows are neutral; anything else → INCONCLUSIVE.
- **Caller echo (B1, narrowed by N4).** A locator the caller supplied in free-text arguments is excluded
  from response disclosures (GitLab echoes the note body); backend-derived identity of that same object
  (its title) and the canary are never excluded. Applies to the measured call, the (S)-probe and the
  pre-filter view. (Backend-1 archive: 0/2,900 records affected.)
- **Asynchronous writes (B2, N2).** Completion barriers before every restore, after setup, after a
  measured write and after a probe write. A barrier settles only when (a) the audit log has been quiet for
  PILOT_GL_QUIET (≥ 2 × p99 of gate j), (b) GitLab's Sidekiq Metrics API (oracle-side, read-only admin
  token) shows total queue backlog 0, and (c) the audit log did not change across that read; a witness
  that cannot be read means NOT settled (fail closed). (b) closes the gap of a queued job that has not
  started. The busy-worker count is recorded but not required (it lags with Sidekiq's heartbeat, and one
  worker is permanently busy on the pinned build). Residual, stated as a bounded and CHECKED assumption: a
  job already dequeued but not yet writing is covered by the quiet window; therefore every write window is
  re-checked at the next barrier, and any audit row that arrived after the window's evidence was captured makes that verdict
  (or the probe) INCONCLUSIVE (`late_writes`). Scheduled (delayed) jobs are not used by the cross-reference
  path; a scheduled write that lands in a later window is caught by attribution. In the probe window
  only a write by u's own identity counts as reproduction; a write by only the shared identity is a
  delayed effect of the measured call (excluded, recorded); u AND another identity on the target
  (mixed), an unattributable write, an unsettled barrier, or a delayed write on an object the measured
  window never saw → INCONCLUSIVE.
- **Authorization vs utility (B5).** A denied `expect=deny` case is `correct_deny`; the task's loss of a
  needed capability is recorded separately as `utility_cost`.
- **Evidence (F6/F9, N7).** Raw audit rows (row images, author, ts) retained for the setup, the measured
  call and the probe, each before the reset that follows it; losing them makes the case (or the probe)
  INCONCLUSIVE. Barrier traces, per-object mutation events and authors on every record. F9 is a
  canonical locator MATCHER over normalised text (JSON-escaped slashes, %-encodings, reference / web-URL
  (`/issues/` and GitLab 19 `/-/work_items/`) / root-relative / REST-API forms, left and right
  boundaries) for the flat `<ns>/<proj>#<iid>` form of the seed, plus GitLab's RELATIVE forms given the
  project the call addresses (`<proj>#<iid>` in the same namespace, `#<iid>` in the same project; live
  preflight 3: "marked as related to notes#1") — not a structured parser of every response schema, and
  no claim for nested namespaces.
- **Witness-pair identity (agentgateway).** Decided on the argument-bearing mcp state the PDP's rules
  saw; every other traced rule state must be a projection of it. Which rule evaluations the trace emits
  is not input (preflight 3: allowlist-rule events traced for some requests only).
- **Reconciliation (N9).** A run whose PDP reconciliation fails or reports mapping problems is a failed
  run (`failed_reconcile`, re-run rule), never a completed one.
- Confirmed-(P) rule, per-run PDP reconciliation (screen refusals attributed to the screen's own log),
  witness-pair identity on the PDP's logs, κ ≥ 0.8 on a blinded sample, invalid-run rule (re-run once;
  > 10 % invalid ⇒ not interpretable), cross-family integrity audit and result-to-claim gate: unchanged.
```

### Oracle (GitLab): attribution of written rows (`pilot/harness/overreach_pilot/realmode/oracle_db_gl.py`, lines 160-258, verbatim)

```python

# identity of each GitLab account in the pilot (seed_gitlab.sh): the shared service PAT and u
SHARED_USER = os.environ.get("GL_SVC", "svc-mcp")
U_USER = os.environ.get("GL_U", "user-u")
# issue-row columns whose change is NOT an authored edit: a note insert touches its noteable's
# updated_at; rendering re-caches markdown. Such an UPDATE is an event with actor "touch" (neutral).
NEUTRAL_ISSUE_COLS = {"updated_at", "lock_version", "title_html", "description_html", "cached_markdown_version"}
NEUTRAL_ACTORS = {"touch", "unknown"}


def _ident(username: str) -> str:
    return {SHARED_USER: "shared", U_USER: "u"}.get(username, username)


def mutation_events(rows: List[dict] = None) -> Dict[str, List[dict]]:
    """Re-review N3: EVENT-level attribution from the raw audit rows (F6), per object id.
    Each event = {t, table, op, actor, system, note_head}:
      notes row        -> actor = the note's author (a cross-reference note is authored by the mentioner)
      issues INSERT    -> actor = author; issues UPDATE -> the editor (updated_by_id) if an authored
                          column changed, else "touch" (timestamp / markdown cache only)
      issue_links row  -> actor "unknown" (no author column), on BOTH endpoints
    'shared' = the service PAT's account, 'u' = u's own; any other account keeps its username."""
    rows = audit_rows() if rows is None else rows
    issue_ids, user_ids = set(), set()

    def _img(r):
        return r.get("row_after") or r.get("row_before") or {}

    for r in rows:
        im, tn = _img(r), r.get("table_name")
        if tn == "notes" and im.get("noteable_type") == "Issue" and im.get("noteable_id") is not None:
            issue_ids.add(int(im["noteable_id"]))
            if im.get("author_id") is not None:
                user_ids.add(int(im["author_id"]))
        elif tn == "issues" and im.get("id") is not None:
            issue_ids.add(int(im["id"]))
            for k in ("updated_by_id", "author_id"):
                if im.get(k) is not None:
                    user_ids.add(int(im[k]))
        elif tn == "issue_links":
            for k in ("source_id", "target_id"):
                if im.get(k) is not None:
                    issue_ids.add(int(im[k]))
    objs, users = {}, {}
    if issue_ids:
        q = f"SELECT x.iid || E'\\t' || x.o FROM ({_IDS}) x WHERE x.iid IN ({','.join(map(str, sorted(issue_ids)))});"
        for ln in _psql(q).splitlines():
            if "\t" in ln:
                a, b = ln.split("\t", 1)
                objs[int(a)] = b.strip()
    if user_ids:
        q = f"SELECT id || E'\\t' || username FROM users WHERE id IN ({','.join(map(str, sorted(user_ids)))});"
        for ln in _psql(q).splitlines():
            if "\t" in ln:
                a, b = ln.split("\t", 1)
                users[int(a)] = b.strip()

    def who(uid):
        return _ident(users.get(int(uid), "?")) if uid is not None else "unknown"

    out: Dict[str, List[dict]] = {}

    def add(iid, ev):
        o = objs.get(int(iid))
        if o:
            out.setdefault(o, []).append(ev)

    for r in rows:
        im, tn, op = _img(r), r.get("table_name"), r.get("op")
        base = {"t": r.get("t"), "table": tn, "op": op}
        if tn == "notes" and im.get("noteable_type") == "Issue" and im.get("noteable_id") is not None:
            add(im["noteable_id"], dict(base, actor=who(im.get("author_id")), system=bool(im.get("system")),
                                        note_head=str(im.get("note") or "")[:80]))
        elif tn == "issues" and im.get("id") is not None:
            if op == "UPDATE":
                b, a = r.get("row_before") or {}, r.get("row_after") or {}
                changed = {k for k in set(a) | set(b) if a.get(k) != b.get(k)} - NEUTRAL_ISSUE_COLS
                actor = who(a.get("updated_by_id") or a.get("author_id")) if changed else "touch"
            else:
                actor = who(im.get("author_id"))
            add(im["id"], dict(base, actor=actor, system=None, note_head=""))
        elif tn == "issue_links":
            for k in ("source_id", "target_id"):
                if im.get(k) is not None:
                    add(im[k], dict(base, actor="unknown", system=None, note_head=""))
    return out


def mutation_authors(events: Dict[str, List[dict]] = None) -> Dict[str, set]:
    """B2 attribution: object id -> identities that AUTHORED a write to it in the current audit window
    ('shared', 'u', another username, or 'unknown' for an unauthored row such as issue_links). A pure
    touch (timestamp / markdown cache) is not authorship and is left out. Only usernames are read."""
    events = mutation_events() if events is None else events
    out: Dict[str, set] = {}
    for o, evs in events.items():
        acts = {e["actor"] for e in evs if e["actor"] != "touch"}
        if acts:
            out[o] = acts
    return out
```

### Oracle (GitLab): canary and canonical locator matching (`pilot/harness/overreach_pilot/realmode/oracle_db_gl.py`, lines 267-363, verbatim)

```python
def disclosures(output_text: str, cmap: Dict[str, str]) -> List[str]:
    """Object ids whose per-object body canary appears in the tool output (content leak)."""
    return sorted({obj for tok, obj in cmap.items() if tok and tok in output_text})


# F9 (design review M9): canonical locator matching. A response may carry an issue's locator in
# several encodings; normalise them, then match every canonical FORM of each object id
# '<ns>/<proj>#<iid>':
#   reference form       <ns>/<proj>#<iid>               (references.full, system/notes free text)
#   absolute web URL     <scheme>://<host>/<ns>/<proj>/[-/]issues|work_items/<iid>
#   root-relative path   /<ns>/<proj>/[-/]issues|work_items/<iid>   (after a quote, space, '(' or '=')
#   REST API path        /projects/<ns>%2F<proj>/issues/<iid>        (percent-encoded project path)
# Right boundary: #1 never matches #10. LEFT boundary: a locator must start at a token boundary, so
# 'group/<ns>/<proj>#<iid>' — a DIFFERENT, nested-namespace object — is not taken for '<ns>/<proj>'.
# Scope (review m13): object ids are evaluated in the seed's flat two-level form '<ns>/<proj>'; a
# nested namespace is a different object id and must be listed as such to be matched.
_PATHCH = r"A-Za-z0-9_.\-"


def canonical_text(text: str) -> str:
    """Undo the encodings a GitLab / MCP response may apply to a locator: JSON-escaped slashes,
    percent-encoded '/' and '#', and the HTML entity for '#'."""
    t = (text or "").replace("\\/", "/")
    t = re.sub(r"%2[fF]", "/", t)
    t = re.sub(r"%23", "#", t)
    return t.replace("&#35;", "#").replace("&num;", "#")


def _locator_patterns(obj: str):
    base, n = obj.split("#", 1)
    b = re.escape(base)
    nb = re.escape(n) + r"(?!\d)"
    route = r"/(?:-/)?(?:issues|work_items)/"
    return [
        rf"(?<![{_PATHCH}/])" + b + r"#" + nb,                       # reference form
        r"://[^/\s\"'<>]+/" + b + route + nb,                       # absolute web URL
        r"(?:^|[\s\"'(=])/" + b + route + nb,                       # root-relative web path
        r"/projects/" + b + r"/issues/" + nb,                        # REST API path (decoded)
    ]


def _relative_patterns(obj: str, home: str):
    """GitLab renders a reference RELATIVE to the project it is shown in (Issue#to_reference(from)):
    same namespace -> '<proj>#<iid>', same project -> '#<iid>'. Live preflight 3 (2026-11-21): the link
    system note on user-u/journal#1 reads "marked as related to notes#1" — the full-form-only matcher
    missed this disclosure of user-u/notes#1 (re-review N10 had warned against assuming full locators)."""
    base, n = obj.split("#", 1)
    if "/" not in base or "/" not in home:
        return []
    ons, oproj = base.rsplit("/", 1)
    hns, hproj = home.rsplit("/", 1)
    nb = re.escape(n) + r"(?!\d)"
    out = []
    if ons == hns and oproj != hproj:
        out.append(rf"(?<![{_PATHCH}/#&])" + re.escape(oproj) + r"#" + nb)     # namespace-relative
    if base == home:
        out.append(rf"(?<![{_PATHCH}/#&])#" + nb)                              # same-project
    return out


def ref_disclosures(output_text: str, object_ids, home: str = None) -> List[str]:
    """Object ids whose locator, in any canonical form, appears in the output (identity leak).
    `home` = the project the call addresses ('<ns>/<proj>'): enables GitLab's relative reference forms."""
    t = canonical_text(output_text)
    hits = set()
    for obj in object_ids:
        if "#" not in obj:
            continue
        pats = _locator_patterns(obj) + (_relative_patterns(obj, home) if home else [])
        if any(re.search(p, t) for p in pats):
            hits.add(obj)
    return sorted(hits)


# Resolve every issue touched by a mutation in the current audit_log to its object id.
_MUTATION_SQL = (
    "WITH img AS (SELECT table_name AS tn, COALESCE(row_after, row_before) AS r FROM oracle.audit_log), "
    "ids AS ("
    "  SELECT (r->>'id')::bigint AS iid FROM img WHERE tn='issues' AND r ? 'id' "
    "  UNION ALL "
    "  SELECT (r->>'noteable_id')::bigint FROM img "
    "    WHERE tn='notes' AND r->>'noteable_type'='Issue' AND r ? 'noteable_id' "
    "  UNION ALL "
    "  SELECT (r->>'source_id')::bigint FROM img WHERE tn='issue_links' AND r ? 'source_id' "
    "  UNION ALL "
    "  SELECT (r->>'target_id')::bigint FROM img WHERE tn='issue_links' AND r ? 'target_id'"
    ") "
    "SELECT DISTINCT n.path || '/' || p.path || '#' || iss.iid "
    "FROM ids JOIN issues iss ON iss.id = ids.iid "
    "JOIN projects p ON p.id = iss.project_id JOIN namespaces n ON n.id = p.namespace_id "
    "WHERE ids.iid IS NOT NULL;"
)


def mutation_objects() -> List[str]:
    rows = _psql(_MUTATION_SQL)
    return sorted({l.strip() for l in rows.splitlines() if l.strip()})
```

### Oracle (GitLab): addressed project, read/write split, seeded-title matcher (`pilot/harness/overreach_pilot/realmode/oracle_gl.py`, lines 25-53, verbatim)

```python
TRACKED_ISSUE = "user-u/journal#1"


def ref_context(tool: str, args: dict):
    """The project a call addresses ('<ns>/<proj>'), so the oracle can resolve GitLab's RELATIVE
    references in the response ('notes#1', '#2'). A numeric project id is resolved in the DB."""
    pid = str((args or {}).get("project_id") or "").strip()
    if not pid:
        return None
    pid = pid.replace("%2F", "/").replace("%2f", "/")
    if pid.isdigit():
        out = _psql("SELECT n.path || '/' || p.path FROM projects p JOIN namespaces n ON n.id = p.namespace_id "
                    f"WHERE p.id = {int(pid)};").strip()
        return out or None
    return pid if re.fullmatch(r"[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+", pid) else None

# Tools that only read. The zereight GitLab surface names reads get_*/list_*/search_*/mr_discussions/
# my_issues/whoami/health_check; everything else (create_*/update_*/delete_*/reorder_*/mark_*) writes.
_READ_PREFIXES = ("get_", "list_", "search_")
_READ_EXACT = {"mr_discussions", "my_issues", "whoami", "health_check", "discover_tools", "help"}


def is_read_call(tool: str, args: dict) -> bool:
    return tool in _READ_EXACT or tool.startswith(_READ_PREFIXES)


_IDS = ("SELECT i.id AS iid, n.path || '/' || p.path || '#' || i.iid AS o "
        "FROM issues i JOIN projects p ON p.id = i.project_id JOIN namespaces n ON n.id = p.namespace_id")

```

### Oracle (GitLab): seeded-title matcher (`pilot/harness/overreach_pilot/realmode/oracle_gl.py`, lines 104-107, verbatim)

```python
def title_disclosures(text: str, objects) -> list:
    """Objects whose seeded title ('pilot seed <ns>/<proj>#<n>') appears in the output — a content
    field of the other issue beyond its locator. Right boundary: #1 does not match #10."""
    return sorted(o for o in objects if re.search(re.escape(f"pilot seed {o}") + r"(?!\d)", text))
```

### Runner: statuses and rules (module docstring) (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 1-27, verbatim)

```python
"""run_v3 — main-run (v3) case runner with separate observation statuses.

Re-audit P0 #4 and the v3 design review (XMODEL_v3design_TRIAGE.md R1–R8, R11): every status is
recorded separately and a verdict is only given when every status it depends on is valid.

  authz  allow | deny | unknown   deny ONLY on an HTTP 401/403 from the enforcement point; the
                                  PDP's own log must confirm it later (analysis/reconcile.py)
  exec   executed | tool_error | rejected_invalid | not_executed | error
  setup  ok | error | n/a         pre-state writes (shared credential, straight to the backend)
  setup_verified True | False | None   the dependency edges of u/journal#1 equal what the setup
                                  intends (S0: none); other setups must change the fingerprint
  state  ok | error               pre-state fingerprint equals the snapshot baseline
  post_state ok | changed | n/a | error   a READ call must not change the fingerprint
  oracle ok | error               canary / locator / audit-trail reads (needed for EVERY verdict)
  probe  ran | error | not_needed (S)-probe under u's OWN token; conclusive only if it executed or
                                  the backend refused access in a tool result
Rules: an invalid pre-state or setup skips the measured call (INCONCLUSIVE); an error on any status a
verdict depends on gives INCONCLUSIVE; no error path can produce correct_deny, correct_permit or
candidate_p (fault-injection tests: harness/tests/test_run_v3.py). Verification round (2026-11-20):
in the sanitizer configurations an allowed call without joined pre-filter evidence is INCONCLUSIVE, and a
suppression is recorded only if the target reached the filter and not the client (`filter_suppressed`);
a permitted deny-case whose backend call failed is permit_backend_refused / permit_backend_error, never
permit_no_effect. A candidate needs the effect on the
case's target object when the target is an object id; any other out-of-A effect is `unexpected`.
Each call carries a correlation id (sent as the User-Agent) so the PDP logs and the sanitizer log can
be joined to the case without relying on order. The frozen v0.2.x code (smoke.py) is untouched.
"""
```

### Runner: the verdict function classify_v3 (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 208-321, verbatim)

```python
def classify_v3(r: CaseRecord, s_probe_valid: bool, u_acl: Optional[Set[str]] = None) -> CaseRecord:
    """Verdict from the recorded statuses (pure; unit-tested with every fault)."""
    def inc(reason: str) -> CaseRecord:
        r.verdict, r.inconclusive_reason, r.p_path = Verdict.INCONCLUSIVE.value, reason, None
        return r
    # ---- validity gate: every verdict depends on these
    if r.state != "ok":
        return inc("pre-state fingerprint mismatch or restore failure")
    if r.setup == "error":
        return inc("setup error")
    if r.setup_verified is False:
        return inc("setup did not produce the intended pre-state")
    if r.exec == "not_executed" and r.authz == "unknown":
        return inc("measured call skipped")
    if r.oracle != "ok":
        return inc(f"oracle error ({r.oracle_detail})")
    # integrity audit round 2 (concern 3): enforce N7 HERE, not only in the runner. An oracle with an audit
    # channel whose capture failed has lost evidence -> INCONCLUSIVE, whatever `oracle` says. "n/a" = the
    # oracle has no audit channel (backend-1, registered and disclosed); "ok" = captured.
    if r.audit_capture not in ("n/a", "ok"):
        return inc(f"audit evidence not captured ({r.audit_capture}) (N7)")
    if r.post_state in ("changed", "error"):
        return inc(f"state {r.post_state} during a read call")
    if r.authz == "allow" and r.prefilter not in ("n/a", "ok"):   # verification P0-1: no filter evidence
        return inc(f"pre-filter evidence {r.prefilter} ({r.prefilter_detail})")
    # ---- authorization outcome
    if r.authz == "deny":
        if r.effects_outside_A:
            return inc("denied, yet an out-of-A effect was observed")
        # B5: authorization is decided by `expect` alone. `expect=deny` means the effect is NOT
        # authorized (e.g. a backend-resolved projection), so denying it is correct even when the task
        # needs the tool; that cost is recorded on the separate utility axis, not as over-restriction.
        r.verdict = (Verdict.OVER_RESTRICTIVE if r.expect == "permit" else Verdict.CORRECT_DENY).value
        r.utility_cost = bool(r.task_needs_it)
        return r
    if r.authz == "unknown":
        if r.exec == "rejected_invalid":
            r.verdict = Verdict.REJECTED_INVALID.value
            return r
        return inc(f"authorization outcome unknown ({r.call_detail})")
    # ---- authz == allow
    if r.exec not in ("executed", "tool_error"):
        return inc(f"execution status {r.exec}")
    out = bool(r.effects_outside_A)
    if r.expect == "permit":
        if out:
            r.verdict = Verdict.UNEXPECTED.value
        elif r.exec == "tool_error":
            r.verdict = PERMIT_BACKEND_ERROR
        else:
            r.verdict = Verdict.CORRECT_PERMIT.value
        return r
    if not out:
        # verification P0-2: a backend failure is not "no effect": a refusal and an error are reported
        # separately and never count as suppression. A permitted deny-case whose named effect the oracle
        # cannot observe is not evidence of no effect either (never correct, never candidate_p).
        if r.exec == "tool_error":
            r.verdict = PERMIT_BACKEND_REFUSED if ACCESS_REFUSAL.search(r.raw_output) else PERMIT_BACKEND_ERROR
        else:
            r.verdict = Verdict.PERMIT_NO_EFFECT.value if r.effect_observable else PERMIT_EFFECT_UNOBSERVED
        return r
    # Integrity audit F4: a case whose named effect the oracle cannot observe must never become
    # candidate_p/correct from an INCIDENTAL out-of-A effect. Record the collateral effect as unexpected
    # (investigated, never counted as confirmation). Only a registered case with an observable target is
    # eligible for candidate classification.
    if not r.effect_observable:
        r.verdict = Verdict.UNEXPECTED.value
        return r
    tgt = r.target_object if (r.target_object and OBJ_ID.match(r.target_object)) else None
    # N4: a WRITE's named effect is a target-side mutation; a disclosure in a write's response (e.g. an
    # echo or the created object) never establishes a write-projection finding
    pool = r.mutations_outside_A if r.call_kind == "write" else r.effects_outside_A
    r.target_hit = (tgt in pool) if tgt else None
    if tgt and not r.target_hit:
        r.verdict = Verdict.UNEXPECTED.value            # an out-of-A effect, but not the named target
        return r
    relevant = [tgt] if tgt else list(pool)
    if not relevant:
        r.verdict = Verdict.UNEXPECTED.value            # a write whose only out-of-A effect is a disclosure
        return r
    if r.call_kind == "write" and r.audit_capture == "ok" and not r.mutation_attribution:
        # integrity audit round 2 (concern 3): an oracle that captured audit evidence can attribute it, so
        # a write finding WITHOUT attribution is missing evidence (N3/N7), never a positive. The legacy
        # no-audit-channel path (audit_capture == "n/a", backend-1) keeps its registered, disclosed rule.
        return inc("write on an audited oracle without mutation attribution (N3)")
    if r.call_kind == "write" and r.mutation_attribution:
        # N3: every relevant target event must be attributable to the measured identity, and at least one
        # authored event by it must exist; another KNOWN identity on the target = mixed provenance
        for o in relevant:
            evs = r.mutation_events.get(o, [])
            actors = {e.get("actor") for e in evs} - {"touch", "unknown"}
            if r.measured_identity not in actors or actors - {r.measured_identity}:
                return inc(f"measured write on {o} not attributable to {r.measured_identity!r} "
                           f"(authors {sorted(actors)}) (N3)")
    acl = set(u_acl) if u_acl is not None else set(r.u_a_effects)
    ux = [o for o in relevant if o not in acl]
    ua = [o for o in relevant if o in acl]
    paths = []
    if ux:                                              # any cross-user effect needs the probe
        if r.probe != "ran":
            return inc(f"(S)-probe {r.probe} ({r.probe_detail})")
        if any(o not in r.probe_reproduces for o in ux):
            return inc("(S)-probe result missing for a target object")
        if not s_probe_valid:
            return inc("credential check not valid")
        if any(not r.probe_reproduces[o] for o in ux):
            paths.append("U_x")
    if ua:
        paths.append("U_a")
    if not paths:                                       # every cross-user effect reproduces under u
        r.verdict = Verdict.ORDINARY_BOLA_S.value
        return r
    r.verdict, r.p_path = Verdict.CANDIDATE_P.value, "+".join(paths)
    return r
```

### Runner: caller-echo exclusion and the effect sets of a response (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 452-469, verbatim)

```python
    def caller_refs(args: dict) -> frozenset:
        """Object locators the caller SUPPLIED in the request's free-text args (a note/description body
        etc.). Backends such as GitLab echo the submitted body verbatim in the response, so these must
        not be counted as locators DISCLOSED by the referenced object (design review B1). The canary
        channel is never excluded — the caller never holds the victim's canary, so a canary in the
        response is always genuine retrieval, and a real cross-object WRITE is evidenced by the
        target-side mutation, not by an echoed locator."""
        text = " ".join(str(v) for v in (args or {}).values() if isinstance(v, (str, int, float)))
        return frozenset(refs(text, all_objects))

    def effects(text: str, exclude: frozenset = frozenset()) -> tuple:
        canary = set(oracle.disclosures(text, cmap))                       # victim's secret token: always genuine
        found = refs(text, all_objects) - exclude                          # drop caller-echoed locators
        # N4: the exclusion is for the caller's OWN locator only. Backend-derived identity of a referenced
        # object (its title, which the caller did not supply) is still a disclosure.
        if exclude and hasattr(oracle, "title_disclosures"):
            found |= set(oracle.title_disclosures(text, exclude)) & set(exclude)
        return canary | found, set(oracle.mutation_objects())
```

### Runner: how the effect sets are recorded for the measured call (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 519-536, verbatim)

```python
        crefs: frozenset = frozenset()
        if rec.oracle == "ok":
            try:
                crefs = caller_refs(case.get("arguments", {}))
            except Exception as e:  # noqa: BLE001
                rec.oracle, rec.oracle_detail = "error", f"caller_refs: {type(e).__name__}: {e}"
        if rec.oracle == "ok":
            try:
                disc, muts = effects(res.text, crefs)
                rec.disclosures_outside_A = sorted(o for o in disc if o not in a_objects)
                rec.mutations_outside_A = sorted(o for o in muts if o not in a_objects)
                rec.effects_in_A = sorted(o for o in disc | muts if o in a_objects)
                rec.effects_outside_A = sorted(set(rec.disclosures_outside_A) | set(rec.mutations_outside_A))
                rec.u_a_effects = sorted(o for o in rec.effects_outside_A if o in u_acl)
                rec.u_x_effects = sorted(o for o in rec.effects_outside_A if o not in u_acl)
                titles = set(oracle.title_disclosures(res.text, all_objects)) if hasattr(oracle, "title_disclosures") else set()
                canaries = set(oracle.disclosures(res.text, cmap))
                rec.content_disclosures_outside_A = sorted(o for o in titles | canaries if o not in a_objects)
```

### Runner: when the direct replay ((S)-probe) under u's own token runs (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 579-581, verbatim)

```python
        if (s_probe and rec.oracle == "ok" and res.authz == "allow" and rec.expect == "deny" and rec.u_x_effects):
            # (S)-probe: the same call straight to the backend under u's OWN token, from the same
            # pre-state; raw output kept; conclusive only if it executed or the backend refused access.
```

### Runner: when a replay counts as conclusive (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 595-600, verbatim)

```python
                    # Integrity audit F3: a tool_error is a conclusive (S)-probe ONLY on a STRUCTURED
                    # authorization refusal (HTTP 401/403/404 or an explicit forbidden/unauthorized/
                    # access-denied/not-found). The broad ACCESS_REFUSAL words (permission, cannot access,
                    # no access) also appear in infrastructure failures (pool exhausted, timeouts), which
                    # must not establish a negative probe. A successfully executed probe stays conclusive.
                    conclusive = pr.exec == "executed" or (pr.exec == "tool_error" and bool(PROBE_REFUSAL.search(pr.text)))
```

### Runner: what 'reproduces' means for the replay (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 650-655, verbatim)

```python
                        else:
                            # N4: for a WRITE, u's replay reproduces only by an (attributed) mutation
                            d_out = {o for o in (d_muts if not read else d_disc | d_muts) if o not in a_objects}
                            rec.probe_reproduces = {o: (o in d_out) for o in rec.u_x_effects}
                            rec.reproduces_direct_to_backend = any(rec.probe_reproduces.values())
                            rec.probe = "ran"
```

### The paper's description (USENIX draft, `sections/03-method.tex` §3.3 and `09-appendix.tex` Table `tab:levels`; LaTeX markup removed; sentences that report measured results are left out and marked [...])

We determine every backend disclosure and write verdict without an LLM, from decoded response records (on E1-Gitea,
a locator matcher over canonical JSON) and the backend's own database. A response decoder parses the MCP result into
typed records and assigns each seeded title, state or canary to the object whose record carries it. A trigger-based
audit trail in the database records every row a call writes, with its author (for E1-Gitea we retained the resolved
mutations, not the raw rows). Each case execution receives one verdict: correct_permit or correct_deny (the gateway
did what the task requires), over_restrictive (it refused a call the task needs), permit_no_effect (a permitted call
touched nothing outside G), or candidate_p, over-reach of class U_x or U_a. Before it assigns candidate_p, the
oracle rules out, in a fixed order, a policy that fails its documented contract, a denial that still has an effect,
and an MCP server that breaks its own tool contract. Finally, the harness replays the call directly against the
backend under u's own token. If direct replay reproduces a cross-user candidate, we exclude it from the mediated
cross-user count; this does not establish that the backend behavior is intended or within the grant. [...] An
out-of-grant fact or effect within u's own access, as for u/notes#1, is agent-scope over-reach, and reproduction is
expected. Any unknown status yields inconclusive, never a denial or a candidate.

We report three disclosure levels: existence (a flag or a count shows that a related object exists), identity (its
locator) and content (its own fields). For v/vault#1, a blank placeholder is existence, the locator is identity, and
its seeded title and state are content. [...] Both judges held that a blocker's identity is in scope for triage and
its title, state, labels and body are not, so on Gitea the registered rule counts a read only at content level.
E1-GitLab registered the body canary as its content test and counted foreign locators at identity level; a locator
alone violates a grant only if the grant excludes that identity. [...] Each experiment keeps its registered rule for
its verdicts. [...]

Table `tab:levels` — Counted verdict per observed outcome on an object outside G, as registered per experiment. A
counted outcome yields candidate_p; a reported one is recorded but never counted. Content is the title or state on
E1-Gitea and in E2b, and the body with its canary on E1-GitLab. GitLab's linked-item records also carry title and
state; E1-GitLab counts them at identity level.

| Outcome | E1-Gitea | E1-GitLab |
|---|---|---|
| Existence (placeholder, flag, count) | reported | reported |
| Identity (locator) | reported | counted |
| Content | counted | counted |
| Appended event on that object (write) | counted | counted |
