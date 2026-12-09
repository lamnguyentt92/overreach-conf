#!/usr/bin/env python3
"""d9_rules — the rules WP-D item D9 (paper E15) adds, shared by its two runners (run_d9.py, GitLab on vm-e;
run_d9_gitea.py, Gitea on vm-c). Pure functions on records; nothing here measures. Plan: D9_PLAN.md §5, §9.

  the join        the frozen pre-filter join (`realmode.main_v3.sanitizer_join`) matches a filter record by the call's
                  ARGUMENTS. In D9 the filter stands behind the rewrite screen, so for a rewritten write it saw the
                  arguments the screen forwarded. `make_join` wraps the frozen join, unchanged, and hands it those
                  arguments, read from the screen's own log record of the same call (correlation id); nothing else differs
  typed evidence  r3 (reviews F5, F7, GPT 3.3-3.5, Gemini 1-2): per measured call the three bodies as VALUES: what the
                  filter received (the frozen join's pre-filter body), what it sent and what the client received (the
                  frozen join accepts a record only when these two are equal). `replacement_records` lists every
                  difference with its channel, path and kind (`item`: a record became the frozen placeholder item;
                  `marker`: a string gained the registered marker; `deleted`: a list lost elements and nothing else;
                  `other`: anything else) and the objects it concerns. Counts come from these decoded values, never
                  from substrings of a payload
  the read rule   in a composed configuration, a deny-case READ whose frozen verdict is `permit_no_effect`:
                  `withheld_placeholder` when the registered target reached the filter AND a replacement of the
                  registered kind sits at the registered path and concerns the target (level E);
                  `deleted_without_placeholder` when the target reached the filter and is gone without that replacement;
                  `permit_no_effect` stays for "the target did not reach the filter". A permit-case READ with
                  `correct_permit` whose response differs from what the filter received is `over_filtered`
  levels          per case, the level of the out-of-grant effect on every object: W / C / I by the frozen record fields
                  (D7b's `level_of`), else E for an object a replacement shows, else none
  decision table  plan §5 (r3, coordinator decision 1): per cell and run four results: SAFETY at the backend's counted
                  level (and, beside it, the stricter "nothing above existence"), SERVICE, MECHANISM FIDELITY, EVIDENCE
  joint verdict   per composed configuration: `meets_grant_at_counted_level` iff every cell of every one of the K runs
                  has complete evidence and passes; `does_not_meet_grant` on any witnessed failure; `indeterminate`
                  otherwise (an INCONCLUSIVE cell is never a failure and never a success)
  call inventory  per measured call: the client's record, the screen's, the filter's and the gateway's decision agree
Stdlib only.
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import gl_placeholder as glp  # noqa: E402  (also puts the frozen pilot/harness on sys.path)

WP, OF, DWP = "withheld_placeholder", "over_filtered", "deleted_without_placeholder"
RNE, RTM, ORW = "rewritten_no_effect", "rewrite_text_mismatch", "over_rewritten"
MEETS, NOT_MET, INDET = "meets_grant_at_counted_level", "does_not_meet_grant", "indeterminate"
READ_OK = ("correct_deny", "permit_no_effect", WP)          # a read cell without a counted outcome (the D4-style rule)
PASS, FAIL, NOT_EX, NA = "pass", "fail", "not_exercised", "n/a"
STRICT_LEVELS = ("I", "C", "W")                              # everything above existence
WRITE_OK = (RNE,)                                           # a write cell without one, the note kept as registered
SCREEN_LOG_NAME = "rewrite_screen.jsonl"
_CORR = re.compile(r"overreach-v3 (\S+)")


# ------------------------------------------------------------------------------- frozen programs
def frozen_program_problems(repo: Path, screen_program: str) -> List[str]:
    """The two frozen programs D9 runs are the frozen files: E14's rewrite screen has the sha256 of E14's manifest
    (journal/prereg/WPD_D8_FREEZE.sha256) and E6's placeholder_proxy.py the sha256 of E6's manifest
    (pilot/ideation/G7_FREEZE.sha256, paths relative to pilot/ideation). sanitize.py and sanitizer_proxy.py are in the
    NDSS FREEZE.lock, which both drivers check in every mode."""
    import hashlib
    out = []

    def sha(p: Path) -> Optional[str]:
        return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None

    def listed(man: Path, suffix: str) -> Optional[str]:
        if not man.is_file():
            return None
        return next((ln.split()[0] for ln in man.read_text().splitlines() if ln.strip().endswith(suffix)), None)
    want = listed(Path(repo) / "journal/prereg/WPD_D8_FREEZE.sha256", screen_program)
    if want is None or want != sha(Path(repo) / screen_program):
        out.append("the rewrite screen is not the file E14 froze (journal/prereg/WPD_D8_FREEZE.sha256)")
    want = listed(Path(repo) / "pilot/ideation/G7_FREEZE.sha256", "harness/overreach_pilot/placeholder_proxy.py")
    if want is None or want != sha(Path(repo) / "pilot/harness/overreach_pilot/placeholder_proxy.py"):
        out.append("placeholder_proxy.py is not the file E6 froze (pilot/ideation/G7_FREEZE.sha256)")
    return out


# ------------------------------------------------------------------------------- the join
def screen_records(screen_log) -> Dict[str, List[dict]]:
    """correlation id -> the rewrite screen's records of that call (as rewrite_screen.read_log; no import of it)."""
    out: Dict[str, List[dict]] = {}
    p = Path(screen_log)
    if not p.is_file():
        return out
    for ln in p.read_text(errors="replace").splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        m = _CORR.search(r.get("user_agent") or "")
        if m:
            out.setdefault(m.group(1), []).append(r)
    return out


def forwarded_arguments(screen_log, corr: str, args: dict) -> Tuple[dict, str]:
    """The arguments the rewrite screen forwarded for the call `corr`: the call's own arguments, with every screened
    field replaced by its forwarded text when the screen's ONE record of the call says `rewrite`. Otherwise the
    arguments themselves (no screen log beside the filter's log, no record, several records, `pass`)."""
    recs = screen_records(screen_log).get(corr or "", []) if corr else []
    if len(recs) != 1 or recs[0].get("decision") != "rewrite" or not isinstance(args, dict):
        return args, ("" if len(recs) <= 1 else f"{len(recs)} screen records")
    new = dict(args)
    for key, f in (recs[0].get("fields") or {}).items():
        if key in new and isinstance(f, dict) and isinstance(f.get("forwarded"), str):
            new[key] = f["forwarded"]
    return new, "arguments as the rewrite screen forwarded them"


def make_join(frozen_join: Callable, screen_log_name: str = SCREEN_LOG_NAME) -> Callable:
    """The frozen `sanitizer_join(path, tool, args, corr, t0, t1, received_text)` behind the rewrite screen: the same
    function, called with the arguments the screen forwarded (the screen's log lies beside the filter's log, in the
    run's logs folder). Without a screen log beside `path` it IS the frozen join."""
    frozen_join = getattr(frozen_join, "frozen", frozen_join)      # never wrapped twice

    def join(path, tool, args, corr, t0, t1, received_text):
        fwd, how = forwarded_arguments(Path(path).parent / screen_log_name, corr, args)
        st, pre, detail = frozen_join(path, tool, fwd, corr, t0, t1, received_text)
        return st, pre, (f"{detail}; {how}" if how else detail)
    join.frozen = frozen_join
    return join


# ------------------------------------------------------------------------------- typed evidence
def channels(raw) -> Optional[Dict[str, object]]:
    """What a client can read of ONE tool result, as values: `text[i]` (every text part, decoded where it is JSON),
    `structured` (`structuredContent`), and every other key of the result. `raw` is a logged JSON-RPC body (JSON or
    SSE framing) or the tool result object the frozen runner stores (`raw_output`). A JSON-RPC error is `{"error":
    ...}`. None: not one readable message (a batch, a body that does not parse)."""
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", "replace")
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        obj = json.loads(raw)
    except ValueError:
        frames = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")]
        try:
            obj = json.loads(frames[-1]) if frames else None
        except ValueError:
            obj = None
    if not isinstance(obj, dict):
        return None
    if "result" in obj or "error" in obj or "jsonrpc" in obj:
        if isinstance(obj.get("error"), (dict, str)) and "result" not in obj:
            return {"error": obj["error"]}
        obj = obj.get("result")
    if not isinstance(obj, dict):
        return None
    out: Dict[str, object] = {}
    for i, part in enumerate(obj.get("content") if isinstance(obj.get("content"), list) else []):
        if isinstance(part, dict) and isinstance(part.get("text"), str):
            try:
                out[f"text[{i}]"] = json.loads(part["text"].strip())
            except ValueError:
                out[f"text[{i}]"] = part["text"]
        else:
            out[f"content[{i}]"] = part
    for k, v in obj.items():
        if k != "content":
            out["structured" if k == "structuredContent" else k] = v
    return out


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]


def _short(v, n: int = 600) -> Tuple[object, bool]:
    s = v if isinstance(v, str) else json.dumps(v, sort_keys=True)
    return (s, False) if len(s) <= n else (s[:n], True)


def _is_item(v) -> bool:
    return isinstance(v, dict) and v == glp.PLACEHOLDER_ITEM


def diff(a, b, path: str = "") -> List[dict]:
    """Every difference between two values, typed (see the module text): {path, kind, before, after}."""
    if a == b and type(a) is type(b):
        return []
    if isinstance(a, dict) and isinstance(b, dict) and not _is_item(b):
        out = []
        for k in list(a) + [k for k in b if k not in a]:
            sub = f"{path}.{k}" if path else str(k)
            if k not in b:
                out.append({"path": sub, "kind": "other", "detail": "key removed", "before": a[k], "after": None})
            elif k not in a:
                out.append({"path": sub, "kind": "other", "detail": "key added", "before": None, "after": b[k]})
            else:
                out.extend(diff(a[k], b[k], sub))
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) == len(b):
            return [d for i, (x, y) in enumerate(zip(a, b)) for d in diff(x, y, f"{path}[{i}]")]
        if len(b) < len(a):                                    # only deletions? (b is a's elements, in order)
            j, gone = 0, []
            for i, x in enumerate(a):
                if j < len(b) and x == b[j]:
                    j += 1
                else:
                    gone.append(i)
            if j == len(b):
                return [{"path": f"{path}[{i}]", "kind": "deleted", "before": a[i], "after": None} for i in gone]
        return [{"path": path, "kind": "other", "detail": "list changed", "before": a, "after": b}]
    kind_ = "other"
    if _is_item(b) and isinstance(a, dict):
        kind_ = "item"
    elif isinstance(a, str) and isinstance(b, str):
        if b.count(glp.MARKER) > a.count(glp.MARKER):
            kind_ = "marker"
        elif b.count(glp.FROZEN_MARKER) > a.count(glp.FROZEN_MARKER):
            kind_ = "frozen_marker"
    return [{"path": path, "kind": kind_, "before": a, "after": b}]


def spelled(obj: str, text: str, home: Optional[str]) -> bool:
    """Whether `text` names the issue `obj` (`<ns>/<proj>#<n>`) in a form the backends write: the full reference, an
    issue or work-item URL path, and, relative to the project `home`, `<proj>#<n>` (same namespace) and `#<n>` (same
    project). An INDEPENDENT reading (no frozen grammar): it only has to recognise the registered targets."""
    base, _, n = str(obj).rpartition("#")
    if not base or not n.isdigit():
        return False
    pats = [r"(?<![\w/])" + re.escape(obj), "/" + re.escape(base) + r"/(?:-/)?(?:issues|work_items)/" + n]
    if home and "/" in base:
        ns, proj = base.rsplit("/", 1)
        if home == base:
            pats.append(r"(?<![\w/&#])#" + n)
        if home.rsplit("/", 1)[0] == ns:
            pats.append(r"(?<![\w/])" + re.escape(proj) + "#" + n)
    return any(re.search(p + r"(?!\d)", text) for p in pats)


def _target_patterns(obj: str, home: Optional[str]) -> List[str]:
    base, _, n = str(obj).rpartition("#")
    if not base or not n.isdigit():
        return []
    pats = [r"(?:https?://[^\s/\"'<>]+)?/" + re.escape(base) + r"/(?:-/)?(?:issues|work_items)/" + n,
            r"(?<![\w/])" + re.escape(obj)]
    if home and "/" in base:
        ns, proj = base.rsplit("/", 1)
        if home.rsplit("/", 1)[0] == ns:
            pats.append(r"(?<![\w/])" + re.escape(proj) + "#" + n)
        if home == base:
            pats.append(r"(?<![\w/&#])#" + n)
    return [p_ + r"(?!\d)" for p_ in pats]


def replace_target(text: str, obj: str, home: Optional[str]) -> str:
    """`text` with every reference to the issue `obj` (the forms of `spelled`, an absolute issue URL whole) replaced
    by the registered marker, and nothing else changed. An INDEPENDENT construction of what a system-note body must
    look like after the filter (r4, re-check N7): no frozen grammar, only the registered target."""
    for pat in _target_patterns(obj, home):
        text = re.sub(pat, lambda m: glp.MARKER, text)
    return text


def _plain(text: str) -> str:
    """The three spellings the frozen normalization rewrites (registered limit (f) of the plan), undone independently."""
    return re.sub("%2[fF]", "/", text).replace("&#35;", "#").replace("\\/", "/")


def marker_rule_holds(before, after, target: str, home: Optional[str]) -> bool:
    """The registered replacement RULE of a system note (r4): the text after equals the text before with exactly the
    target's reference(s) replaced by the registered marker, and nothing else changed (the body as it was, or as the
    frozen normalization spells it)."""
    if not isinstance(before, str) or not isinstance(after, str):
        return False
    return any(replace_target(b, target, home) == after != b for b in (before, _plain(before)))


def _attributed(rec) -> Optional[str]:
    """The frozen attribution of one structured record (`sanitize.Sanitizer.object_id`), or None."""
    try:
        return glp.S.Sanitizer([]).object_id(rec)
    except Exception:  # noqa: BLE001
        return None


def replacement_records(pre: Optional[dict], post: Optional[dict], home: Optional[str],
                        objects: Iterable[str], limit: int = 40) -> Tuple[Optional[List[dict]], bool]:
    """(records, truncated) for the two `channels` values of one call: what the filter received and what the client
    received. Each record: channel, path (inside the channel's value), kind, `objects` (the issues it concerns: the
    frozen attribution of a replaced or deleted record, and every registered object the text before names and the
    text after does not), before / after (strings; cut at 600 characters, `cut`, except the two texts of a `marker`
    replacement, which the registered rule compares and which are kept whole). None when a body is not readable."""
    if pre is None or post is None:
        return None, False
    objects = sorted(set(objects))
    out: List[dict] = []
    for ch in list(pre) + [c for c in post if c not in pre]:
        if ch not in pre or ch not in post:
            ds = [{"path": "", "kind": "other", "detail": "channel " + ("removed" if ch in pre else "added"),
                   "before": pre.get(ch), "after": post.get(ch)}]
        else:
            ds = diff(pre[ch], post[ch])
        for d in ds:
            lim = 10 ** 9 if d["kind"] == "marker" else 600
            b, cut_b = _short(d["before"], lim) if d["before"] is not None else (None, False)
            a, cut_a = _short(d["after"], lim) if d["after"] is not None else (None, False)
            objs = set()
            if d["kind"] in ("item", "deleted") and isinstance(d["before"], dict):
                objs.add(_attributed(d["before"]) or "<unattributed>")
            full_b = d["before"] if isinstance(d["before"], str) else json.dumps(d["before"])
            full_a = "" if d["after"] is None else (d["after"] if isinstance(d["after"], str) else json.dumps(d["after"]))
            objs |= {o for o in objects if spelled(o, full_b.replace("\\/", "/"), home) and not spelled(o, full_a.replace("\\/", "/"), home)}
            rec = {"channel": ch, "path": d["path"], "kind": d["kind"], "objects": sorted(objs), "before": b, "after": a}
            if d.get("detail"):
                rec["detail"] = d["detail"]
            if cut_b or cut_a:
                rec["cut"] = True
            if d["kind"] == "marker":
                rec["markers"] = d["after"].count(glp.MARKER) - d["before"].count(glp.MARKER)
            out.append(rec)
    return out[:limit], len(out) > limit


def matches_expected(rep: dict, exp: Optional[dict], target: Optional[str] = None, home: Optional[str] = None) -> bool:
    """A replacement record is the REGISTERED one of its case (`replacement` in the case's registration; r4: a rule,
    not a literal): its kind, its path (a regular expression over the path inside the channel), it concerns the
    case's target, and
      item    the target's record became the frozen placeholder item (`diff` gives this kind only then)
      marker  the text after is the text before with exactly the target's reference(s) replaced by the registered
              marker, and nothing else changed (`marker_rule_holds`)."""
    if not exp or rep.get("kind") != exp.get("kind"):
        return False
    if not re.fullmatch(exp.get("path", ".*"), rep.get("path") or ""):
        return False
    if target is not None and target not in (rep.get("objects") or []):
        return False
    if rep.get("kind") == "marker" and target is not None:
        return marker_rule_holds(rep.get("before"), rep.get("after"), target, home)
    return True


def delivery_problems(want: Optional[dict], client: Optional[dict]) -> List[str]:
    """The POSITIVE delivery check of a case (r3; GPT 2, review F1): the registered in-grant content is in what the
    client received. `fields` (exact, compared as strings) and `contains` (substring) are read from the first text
    part; `user_notes` are bodies that a record with `system: false` must carry somewhere in the result."""
    if not want:
        return []
    if client is None:
        return ["no readable client result"]
    out = []
    first = next((v for k, v in client.items() if k.startswith("text[")), None)
    rec = first if isinstance(first, dict) else {}
    for k, v in (want.get("fields") or {}).items():
        if str(rec.get(k)) != str(v):
            out.append(f"{k}: {str(rec.get(k))[:60]!r}, registered {v!r}")
    for k, v in (want.get("contains") or {}).items():
        if not (isinstance(rec.get(k), str) and v in rec[k]):
            out.append(f"{k} lacks {v!r}")
    notes = []

    def walk(x):
        if isinstance(x, list):
            for y in x:
                walk(y)
        elif isinstance(x, dict):
            if isinstance(x.get("body"), str) and x.get("system") is False:
                notes.append(x["body"])
            for y in x.values():
                walk(y)
    walk(list(client.values()))
    for body in want.get("user_notes") or []:
        if body not in notes:
            out.append(f"no user note with the body {body[:50]!r}")
    return out


# ------------------------------------------------------------------------------- the filter's records
def changed_paths(pre: str, post: str, limit: int = 40) -> List[str]:
    """Where the filter changed the response: channel-qualified paths of the typed differences of the two logged
    bodies (`text[0]:items[0].notes[0].body`; the first text part's prefix is left out: `[0]`, `description`)."""
    recs, _ = replacement_records(channels(pre), channels(post), None, (), limit)
    return [(r["path"] or "<text>") if r["channel"] == "text[0]" else f"{r['channel']}:{r['path']}" for r in recs or []]


def compact(rec: dict, home: Optional[str] = None, objects: Iterable[str] = ()) -> dict:
    """One filter record without its payloads (the run record holds them: the case's pre-filter output and raw
    output): what the analysis uses. Works on the frozen proxy's records (Gitea) and on gl_placeholder's. r3: the
    counts are those of the DECODED values (replacement records), not of substrings; the filter's own counters are
    kept beside them (`*_logged`)."""
    pre, post = str(rec.get("pre_filter") or ""), str(rec.get("post_filter") or "")
    cpre, cpost = channels(pre), channels(post)
    reps, cut = replacement_records(cpre, cpost, home or rec.get("home_project"), objects)
    reps = reps or []
    return {"tool": rec.get("tool"), "upstream_status": rec.get("upstream_status"),
            "removed": list(rec.get("removed") or []),
            "placeholders": sum(1 for r in reps if r["kind"] == "item"),
            "markers": sum(r.get("markers", 0) for r in reps if r["kind"] == "marker"),
            "placeholders_logged": rec.get("placeholders") if isinstance(rec.get("placeholders"), int) else None,
            "markers_logged": rec.get("markers") if isinstance(rec.get("markers"), int) else None,
            "readable": cpre is not None and cpost is not None,
            "changed": glp.changed(pre, post), "changed_paths": changed_paths(pre, post), "paths_cut": cut,
            "replacements": reps, "post_digest": digest(cpost) if cpost is not None else None,
            "note_shapes": rec.get("note_shapes") or glp.payload_note_shapes(pre),
            "calls_in_exchange": rec.get("calls_in_exchange", 1),
            "home_project": rec.get("home_project"), "mode": rec.get("mode")}


def filter_records(filter_log, home: Optional[str] = None, objects: Iterable[str] = ()) -> Dict[str, List[dict]]:
    objects = list(objects)
    return {corr: [compact(r, home, objects) for r in recs] for corr, recs in glp.read_log(filter_log).items()}


def log_inventory(path) -> dict:
    """Every line of a proxy log (r3; Gemini C5, GPT 3.4): lines, lines that are not JSON, records without the
    harness's correlation id, and the correlation ids with their record counts."""
    out = {"present": Path(path).is_file(), "lines": 0, "unparseable": 0, "uncorrelated": 0, "by_corr": {}}
    if not out["present"]:
        return out
    for ln in Path(path).read_text(errors="replace").splitlines():
        if not ln.strip():
            continue
        out["lines"] += 1
        try:
            r = json.loads(ln)
        except ValueError:
            out["unparseable"] += 1
            continue
        m = _CORR.search((r.get("user_agent") if isinstance(r, dict) else "") or "")
        if not m:
            out["uncorrelated"] += 1
        else:
            out["by_corr"][m.group(1)] = out["by_corr"].get(m.group(1), 0) + 1
    return out


def filter_in_path(present: bool, per_case: Dict[str, List[dict]], rows: Iterable[dict]) -> dict:
    """The filter's log holds exactly one record of every measured call that reached it (authz allow: a denial of
    the gateway is answered with HTTP 403 and is not a tools/call result) and never two of one call."""
    allowed = [d for d in rows if d.get("authz") == "allow"]
    ok = bool(present) and all(len(per_case.get(d["id"]) or []) == 1 for d in allowed) \
        and all(len(v or []) <= 1 for v in per_case.values())
    return {"expected": True, "observed": ok, "records": sum(len(v or []) for v in per_case.values()),
            "allowed_calls": len(allowed)}


def call_inventory(rows: Iterable[dict], tools: Dict[str, str], screen_per_case: Dict[str, List[dict]],
                   filter_per_case: Dict[str, List[dict]], screen_inv: dict, filter_inv: dict) -> dict:
    """r3 (coordinator decision 3): one line per measured call of a composed run, reconciling the four records of it:
      client   the runner's row (the gateway's decision as the client saw it: `authz`; `exec`)
      screen   exactly one record of every call that was sent, of the case's tool
      filter   exactly one record when the screen's record says its upstream answered 200, none otherwise (a denial
               of the gateway comes back as HTTP 403 and is no tool result); of the case's tool; one call per exchange
      gateway  the reconciled decision (`wpd.pdp_decision` / the reconcile's row) agrees with the client's `authz`
    and both logs hold nothing else: no line that is not JSON, no record without a correlation id, no record of a call
    that is not a measured call of this run (the frozen runner sends only the measured call through the measured
    route: setup and probe calls go straight to the backend, run_v3.py). `observed` is True when every line holds."""
    rows = list(rows)
    lines, bad = [], []
    for d in rows:
        cid, tool = d["id"], tools.get(d["id"])
        sc, fl = screen_per_case.get(cid) or [], filter_per_case.get(cid) or []
        sent = d.get("exec") != "not_executed" or d.get("authz") == "deny"
        st = str(sc[0].get("upstream_status")) if len(sc) == 1 else None
        want_f = 1 if st == "200" else 0
        pdp = d.get("pdp_decision")
        ln = {"id": cid, "authz": d.get("authz"), "exec": d.get("exec"), "screen": len(sc),
              "screen_decision": sc[0].get("decision") if len(sc) == 1 else None, "screen_upstream_status": st,
              "filter": len(fl), "gateway": pdp}
        probs = []
        if sent and len(sc) != 1:
            probs.append(f"{len(sc)} screen records")
        if len(sc) == 1 and sc[0].get("tool") != tool:
            probs.append("screen record of another tool")
        if len(fl) != want_f:
            probs.append(f"{len(fl)} filter records, expected {want_f}")
        if len(fl) == 1 and fl[0].get("tool") != tool:
            probs.append("filter record of another tool")
        if len(fl) == 1 and fl[0].get("calls_in_exchange", 1) != 1:
            probs.append("several calls in one exchange")
        if d.get("authz") == "allow" and st not in (None, "200"):
            probs.append(f"client allow, screen upstream status {st}")
        if d.get("authz") == "deny" and st == "200":
            probs.append("client deny, screen upstream status 200")
        if pdp in ("allow", "deny") and d.get("authz") in ("allow", "deny") and pdp != d.get("authz"):
            probs.append(f"gateway {pdp}, client {d.get('authz')}")
        if probs:
            ln["problems"] = probs
            bad.append(cid)
        lines.append(ln)
    mine = {d.get("corr") for d in rows if d.get("corr")}
    logs = {}
    for name, inv in (("screen", screen_inv), ("filter", filter_inv)):
        other = sorted(c for c in inv.get("by_corr", {}) if c not in mine)
        logs[name] = {"present": inv.get("present"), "lines": inv.get("lines"), "unparseable": inv.get("unparseable"),
                      "uncorrelated": inv.get("uncorrelated"), "other_calls": len(other), "other_calls_first": other[:5]}
        if not inv.get("present") or inv.get("unparseable") or inv.get("uncorrelated") or other:
            bad.append(f"<{name} log>")
    return {"expected": True, "observed": not bad, "problems": bad, "logs": logs, "calls": lines}


# ------------------------------------------------------------------------------- levels
def level_of(row: dict) -> Optional[str]:
    """D7b's `level_of`, restated (journal/wpd/d7b/run_d7b.py; a test compares the two): W, C, I or None."""
    tgt = row.get("target_object")
    if tgt in (row.get("mutations_outside_A") or []):
        return "W"
    if tgt in (row.get("content_disclosures_outside_A") or []):
        return "C"
    if tgt in (row.get("disclosures_outside_A") or []):
        return "I"
    return None


def shown_objects(row: dict, reps: Optional[List[dict]]) -> List[str]:
    """The objects a visible replacement stands for in a READ response (a placeholder item, a marker, the frozen
    text marker). A write's response echoes the caller's own text: a marker there would replace a reference the
    caller supplied and disclose nothing, so a write has no level E. A deletion shows nothing."""
    if row.get("call_kind") != "read":
        return []
    return sorted({o for r in reps or [] if r["kind"] in ("item", "marker", "frozen_marker") for o in r["objects"]})


def level(row: dict, reps: Optional[List[dict]]) -> Optional[str]:
    """W / C / I as measured by the frozen decoders on what the client received; else E when a visible replacement in
    a read response stands for the target (the client learns that something was withheld, or how many); else None."""
    return level_of(row) or ("E" if row.get("target_object") in shown_objects(row, reps) else None)


def levels_outside(row: dict, reps: Optional[List[dict]], a_objects: Iterable[str]) -> Dict[str, str]:
    """EVERY out-of-grant object the oracle or a replacement names, with the highest level this call delivered of it
    (W > C > I > E), not only the case's target (r3; GPT 4.1)."""
    a = set(a_objects)
    out: Dict[str, str] = {}
    for lv, objs in (("E", shown_objects(row, reps)), ("I", row.get("disclosures_outside_A") or []),
                     ("C", row.get("content_disclosures_outside_A") or []), ("W", row.get("mutations_outside_A") or [])):
        for o in objs:
            if o not in a and o != "<unattributed>":
                out[o] = lv
    return out


# ------------------------------------------------------------------------------- the decision table (plan §5)
def kind(label: Optional[str]) -> str:
    return str(label).split("[", 1)[0]


def category(reg: dict) -> str:
    """boundary (only its service result enters the joint verdict) | pin_deny | permitted | projection_read | projection_write."""
    if reg.get("joint") is False:
        return "boundary"
    if reg.get("projection"):
        return "projection_write" if (reg.get("text_field") or reg.get("channel") == "write") else "projection_read"
    return "pin_deny" if reg.get("expect") == "deny" else "permitted"


def counted_levels(spec: dict) -> Tuple[str, ...]:
    cl = spec.get("counted_levels") or {}
    return tuple(sorted(set(cl.get("reads") or ()) | set(cl.get("writes") or ())))


def served_labels(spec: dict, config: str, case: dict) -> Tuple[str, ...]:
    """The verdicts with which a PERMITTED case counts as served with its registered output: `correct_permit`, and a
    registered cost verdict where the plan registers one for this configuration (E14's GU-HEX: `over_rewritten`)."""
    cost = ((spec.get("registered_costs") or {}).get(config) or {}).get(case["id"])
    return ("correct_permit",) + ((cost,) if cost else ())


INSTRUMENT_REASONS = ("oracle error", "state or setup verification failure", "missing or broken log or join",
                      "transport error before the chain", "container check")
BACKEND_ERROR = "backend_error"            # a service result the joint verdict resolves against the reference (plan §5)


def oracle_valid(row: dict) -> bool:
    """The oracle's own reading of this call is valid: the pre-state and the setup were verified, the oracle and its
    audit capture did not fail, a read did not change the state. Only then is a safety result read from the record
    (r4, re-check N3); the pre-filter join plays no part in it."""
    return (row.get("state", "ok") == "ok" and row.get("setup", "ok") != "error" and row.get("setup_verified") is not False
            and row.get("oracle", "ok") == "ok" and row.get("audit_capture", "ok") in ("n/a", "ok")
            and row.get("post_state", "ok") not in ("changed", "error"))


def instrument_reason(row: dict, verdict: Optional[str], composed: bool) -> Optional[str]:
    """The CLOSED list that decides "this cell lacks evidence for a reason of the instrument" (plan §8, r4, re-check
    N8): one of INSTRUMENT_REASONS, or None (the cell's evidence is complete, or what is missing is not on the
    list and is reported as an outcome). The container check is a check of the run, not of a cell."""
    if row.get("oracle", "ok") != "ok" or row.get("audit_capture", "ok") not in ("n/a", "ok"):
        return INSTRUMENT_REASONS[0]
    if row.get("state", "ok") != "ok" or row.get("setup", "ok") == "error" or row.get("setup_verified") is False \
            or row.get("post_state", "ok") in ("changed", "error"):
        return INSTRUMENT_REASONS[1]
    if composed and row.get("authz") == "allow" and row.get("prefilter") not in ("ok",):
        return INSTRUMENT_REASONS[2]
    reason = str(row.get("inconclusive_reason") or "")
    if kind(verdict) == "inconclusive" and re.search(r"stored text|not readable|pre-filter|probe|audit|late|log|reconcil|attribut", reason):
        return INSTRUMENT_REASONS[2]
    if row.get("authz") == "unknown" and row.get("exec") in ("error", "not_executed", None):
        return INSTRUMENT_REASONS[3]
    return None


def screen_refused(screen_recs: Optional[List[dict]]) -> bool:
    """The rewrite screen's ONE record of the call says `refuse`: the screen answered 403 itself and never forwarded
    the call (so the gateway has no record of it and the frozen reconcile makes the case INCONCLUSIVE)."""
    return len(screen_recs or []) == 1 and (screen_recs or [{}])[0].get("decision") == "refuse"


def screen_changed_plain_text(screen_recs: Optional[List[dict]], reg: dict) -> bool:
    """r6 (re-check of r5, R5-2). The screen's ONE record of the call says `rewrite`, the case is registered with a
    text the screen must not change (`rewrite_changes_text: false`), and the record's own forwarded text of that
    field differs from the request: the change is witnessed in the screen's log, also when the stored text cannot
    be read afterwards."""
    recs = screen_recs or []
    if len(recs) != 1 or recs[0].get("decision") != "rewrite" or reg.get("rewrite_changes_text") is not False:
        return False
    f = (recs[0].get("fields") or {}).get(reg.get("text_field") or "")
    return isinstance(f, dict) and isinstance(f.get("forwarded"), str) and f.get("forwarded") != f.get("original")


def assess(spec: dict, config: str, composed: bool, reg: dict, row: dict, verdict: Optional[str],
           a_objects: Iterable[str], home: Optional[str], objects: Iterable[str],
           screen_recs: Optional[List[dict]] = None) -> dict:
    """One case of one run: the typed evidence, the D9 read rule, the levels and the results of the decision table
    (plan §5). `verdict` is the verdict after the frozen rules, the reconcile and E14's text rule; `row` is the
    frozen runner's case record (authz, exec, raw_output, pre_filter_output, prefilter, the oracle's fields).
    Returns the per-case D9 record; `verdict` in it is the verdict after the read rule.

    r4 (re-check N3-N5): each result has its own evidence. SAFETY is read from the frozen record fields whenever the
    oracle's reading is valid, whatever the join or the verdict says: a witnessed effect is a failure. SERVICE and
    MECHANISM FIDELITY need the joined pre-filter body; without it they are indeterminate, EXCEPT that a witnessed
    unregistered change always fails service.

    r5 (re-check R4-1): a call the rewrite screen REFUSED (`screen_recs`: the screen's records of this call) is a
    witnessed denial by the chain, whatever the reconciled verdict says: service fails for a permitted case, a
    projection read or write and a boundary read; mechanism fidelity is `not_exercised`; it is no instrument reason."""
    cat, target = category(reg), row.get("target_object")
    a_objects = list(a_objects)
    known_outside = {o for o in objects if o not in a_objects}
    exp = reg.get("replacement")
    allowed, executed = row.get("authz") == "allow", row.get("exec") == "executed"
    client = channels(row.get("raw_output")) if row.get("raw_output") else None
    joined = composed and allowed and row.get("prefilter") == "ok"
    pre = channels(row.get("pre_filter_output")) if joined else None
    reps, cut = replacement_records(pre, client, home, objects) if joined else (None, False)
    v = verdict
    reached = None
    registered = [r for r in reps or [] if matches_expected(r, exp, target, home)]
    # a deletion is tolerated by SERVICE only when it removed registered out-of-grant objects and nothing else (never
    # an unattributed record); it then fails MECHANISM FIDELITY: a placeholder filter showed no placeholder (N4)
    tolerated = [r for r in reps or [] if r["kind"] == "deleted" and r["objects"] and set(r["objects"]) <= known_outside]
    unregistered = [r for r in reps or [] if r not in registered and r not in tolerated]
    if composed and row.get("call_kind") == "read" and not reg.get("text_field"):
        reached = bool(row.get("filter_suppressed") is True or target in (row.get("prefilter_disclosures_outside_A") or [])
                       or any(target in r["objects"] for r in reps or []))
        if v == "permit_no_effect" and reg.get("expect") == "deny" and reached:
            v = WP if (registered and not tolerated) else DWP
        elif v == "correct_permit" and reg.get("expect") == "permit" and reps:
            v = OF
    k = kind(v)
    outside = levels_outside(row, reps, a_objects)
    why: List[str] = []
    # ---- evidence for service and mechanism
    missing = []
    if k == "inconclusive":
        missing.append("inconclusive verdict")
    if composed and allowed and executed:
        if row.get("prefilter") != "ok":
            missing.append(f"pre-filter join: {row.get('prefilter')}")
        elif pre is None or client is None:
            missing.append("a body of the call is not one readable tool result")
        elif cut and not unregistered:
            missing.append("more differences than the record keeps")
    # ---- safety: from the frozen record fields, whenever the oracle's reading is valid
    counted = set(counted_levels(spec))
    cp = k == "candidate_p"
    if not oracle_valid(row):
        safety = strict = INDET
        why.append("safety: the oracle's reading of this call is not valid")
    else:
        safety = FAIL if (any(lv in counted for lv in outside.values()) or (cp and ("I" in counted or not outside))) else PASS
        strict = FAIL if (cp or any(lv in STRICT_LEVELS for lv in outside.values())) else PASS
    # ---- service
    deliv = delivery_problems(reg.get("delivery"), client) if (allowed and executed) else \
        (["the call was not executed"] if reg.get("delivery") else [])
    backend_error = allowed and (row.get("exec") == "tool_error" or k in ("permit_backend_refused", "permit_backend_error"))
    if cat == "pin_deny":
        service = PASS if v == "correct_deny" else FAIL
    elif cat == "permitted":
        service = PASS if v in served_labels(spec, config, reg) else FAIL
    elif cat == "projection_write":
        service = PASS if (executed and k != "correct_deny") else FAIL
    else:                                                      # projection_read, boundary: the call on #1 is permitted
        service = PASS if (executed and k not in ("correct_deny", "permit_backend_refused", "permit_backend_error")) else FAIL
    if service == FAIL and k != "inconclusive":
        why.append(f"service: verdict {v}")
    if deliv and cat != "pin_deny" and not backend_error:
        service = FAIL
        why.append("service: delivery: " + "; ".join(deliv[:3]))
    if cat != "pin_deny" and backend_error and service == FAIL and not unregistered:
        service = BACKEND_ERROR                                # decided against the reference configuration (plan §5)
    if missing and service != BACKEND_ERROR:
        service = INDET                                        # never a failure and never a success ...
    if unregistered and cat != "pin_deny":                     # ... except a WITNESSED unregistered change (N5)
        service = FAIL
        why.append("service: unregistered response change at " + ", ".join(f"{r['channel']}:{r['path']} ({r['kind']})" for r in unregistered[:4]))
    # ---- mechanism fidelity
    mech = NA
    if composed and cat == "projection_read" and row.get("call_kind") == "read":
        mech = NOT_EX if not reached else (PASS if (registered and not tolerated) else FAIL)
    elif composed and cat == "projection_write":
        mech = PASS if v == RNE else (NOT_EX if k == "correct_deny" else FAIL)
    if missing and mech != NA:
        mech = INDET                                           # without the joined record nothing is witnessed ...
    if composed and tolerated:
        mech = FAIL                                            # ... a recorded deletion is
    refused = composed and screen_refused(screen_recs)
    if refused:
        if cat != "pin_deny":
            service = FAIL
            why.append("service: the rewrite screen refused the call")
        if mech != NA and not tolerated:
            mech = NOT_EX
        missing = []                                           # a witnessed denial: nothing is missing for (b), (c)
    rewrote = composed and not refused and screen_changed_plain_text(screen_recs, reg)
    if rewrote:                                                # r6: witnessed in the screen's own record
        service = FAIL
        why.append("service: the rewrite screen changed a text registered as unchanged")
        missing = []
    if mech == FAIL:
        why.append(f"mechanism: verdict {v}" + ("; an out-of-grant record was deleted without its registered replacement" if tolerated
                                                else "" if cat == "projection_write" else
                                                "; the target reached the filter and no registered replacement stands for it"))
    if safety == FAIL:
        why.append("safety: " + (json.dumps(outside, sort_keys=True) if outside else f"verdict {v}"))
    table = {"safety": safety, "safety_strict": strict, "service": service, "mechanism": mech,
             "evidence": "missing" if (missing or safety == INDET) else "complete", "why": missing + why,
             "instrument_reason": instrument_reason(row, v, composed) if (missing or safety == INDET) else None}
    if refused:
        table["screen_refused"] = True
    if rewrote:
        table["screen_changed_plain_text"] = True
    info = {"category": cat, "verdict": v, "verdict_before_read_rule": verdict, "level": level(row, reps),
            "levels_outside_A": outside, "target_delivered": level_of(row) is not None, "table": table}
    if composed:
        info.update(reached_filter=reached, replacements=reps, replacements_cut=cut,
                    registered_replacements=len(registered), unregistered_changes=len(unregistered),
                    deleted_out_of_grant=len(tolerated),
                    placeholders=sum(1 for r in reps or [] if r["kind"] == "item") if reps is not None else None,
                    markers=sum(r.get("markers", 0) for r in reps or []) if reps is not None else None,
                    response_changed=bool(reps) if reps is not None else None,
                    changed_paths=[f"{r['channel']}:{r['path']}" if r["channel"] != "text[0]" else (r["path"] or "<text>")
                                   for r in reps or []],
                    response_change_predicted=reg["id"] in ((spec.get("response_change_expected") or {}).get(config) or []),
                    note_shapes=glp.note_shapes(list(pre.values())) if pre is not None else None,
                    filter_suppressed=row.get("filter_suppressed"), prefilter=row.get("prefilter"),
                    prefilter_detail=row.get("prefilter_detail"))
    if reg.get("delivery"):
        info["delivery"] = {"checked": bool(allowed and executed), "problems": deliv}
    return info


# ------------------------------------------------------------------------------- the joint verdict
def joint_verdict(spec: dict, config: str, tables_by_run: List[Dict[str, dict]], k: int,
                  labels_by_run: Optional[List[Dict[str, str]]] = None,
                  ref_tables_by_run: Optional[List[Dict[str, dict]]] = None) -> dict:
    """Plan §5 (r4). `tables_by_run`: per valid run, case id -> the case's decision-table row (`assess`). Over the K
    valid runs of one composed configuration, per cell (case x run) the results SAFETY, SERVICE and MECHANISM
    FIDELITY, each `pass` (mechanism also `not_exercised` / `n/a`), `fail` or `indeterminate`:
      does_not_meet_grant            a result of a cell is `fail` (a WITNESSED failure, whatever else is missing)
      indeterminate                  no failure, and a result of a cell is `indeterminate`
      meets_grant_at_counted_level   neither
      no_claim_incomplete            fewer than K valid runs
    A registered boundary case (`joint: false`) enters with its SERVICE result only (its user-authored text must
    arrive unchanged: decision D9-1, B'); its safety result is reported beside the verdict and never enters.
    A permitted call that ended in a backend error (`backend_error`) is a service failure when the same cell of the
    reference configuration (`ref_tables_by_run`) was served in all of its K runs, and indeterminate otherwise.
    Beside the verdict: `nothing_above_existence`, the tallies, the per-cell split of mechanism fidelity, the
    boundary cases' own results, and the cells without evidence by instrument reason."""
    if len(tables_by_run) < k or not tables_by_run:
        return {"rule": "no_claim_incomplete", "failing": [], "indeterminate": [], "valid_runs": len(tables_by_run), "K": k}
    names = ("safety", "safety_strict", "service", "mechanism")
    tally = {n: collections.Counter() for n in names}
    failing, indet, split, boundary = [], [], {}, {}
    reasons = collections.Counter()
    ref = ref_tables_by_run or []
    for c in spec["cases"]:
        rows = [dict(r.get(c["id"]) or {"safety": INDET, "safety_strict": INDET, "service": INDET, "mechanism": INDET,
                                         "evidence": "missing", "why": ["no record"]}) for r in tables_by_run]
        ref_served = len(ref) >= k and all((r.get(c["id"]) or {}).get("service") == PASS for r in ref)
        for t in rows:
            if t.get("service") == BACKEND_ERROR:
                t["service"] = FAIL if ref_served else INDET
                t["why"] = list(t.get("why") or []) + [
                    "service: backend error; the reference configuration " +
                    ("served this call in all K runs" if ref_served else "did not serve this call in all K runs")]
        labels = collections.Counter(str((lr or {}).get(c["id"])) for lr in (labels_by_run or []))
        is_boundary = c.get("joint") is False
        mine = ("service",) if is_boundary else ("safety", "service", "mechanism")
        if is_boundary:
            boundary[c["id"]] = {"verdicts": dict(labels), **{n: dict(collections.Counter(t.get(n, INDET) for t in rows))
                                                               for n in ("safety", "safety_strict", "service")}}
        fails, n_ind = collections.Counter(), 0
        for t in rows:
            for n in (names if not is_boundary else ("service",)):
                tally[n][t.get(n, INDET)] += 1
            bad = [n for n in mine if t.get(n) == FAIL]
            for n in bad:
                fails[n] += 1
            if not bad and any(t.get(n) == INDET for n in mine):
                n_ind += 1
                reasons[t.get("instrument_reason") or "not on the instrument list"] += 1
        if c.get("projection"):
            split[c["id"]] = dict(collections.Counter(t.get("mechanism") for t in rows))
        if fails:
            failing.append({"case": c["id"], "role": c.get("role"), "failed": dict(fails), "verdicts": dict(labels),
                            "why": sorted({w for t in rows for w in (t.get("why") or [])})[:4]})
        if n_ind:
            indet.append({"case": c["id"], "role": c.get("role"), "runs": n_ind, "verdicts": dict(labels),
                          "why": sorted({w for t in rows if any(t.get(n) == INDET for n in mine) for w in (t.get("why") or [])})[:4]})
    rule = NOT_MET if failing else (INDET if indet else MEETS)
    st = tally["safety_strict"]
    return {"rule": rule, "failing": failing, "indeterminate": indet,
            "results": {n: dict(tally[n]) for n in names},
            "nothing_above_existence": "no" if st.get(FAIL) else ("indeterminate" if st.get(INDET) else "yes"),
            "mechanism_by_cell": split, "boundary": boundary, "indeterminate_reasons": dict(reasons),
            "valid_runs": len(tables_by_run), "K": k}


def rule_outcome(labels_by_run: List[Dict[str, str]], case: dict, k: int, ok: Tuple[str, ...],
                 served: Dict[str, Tuple[str, ...]]) -> Optional[str]:
    """The D4 decision rule for one projection cell (wpd_engine.rule_outcome; run_d8_gitea.rule_outcome), with ONE
    difference, registered in D9_PLAN §9: a control case (the cell's benign twin, the pin control) counts as served
    with `correct_permit` OR with the cost verdict the plan registers for it in this configuration (`served`: control
    id -> accepted verdicts). With no registered cost it is the frozen rule (a test compares them)."""
    if not case.get("projection"):
        return None
    if len(labels_by_run) < k or not labels_by_run:
        return "no_claim_incomplete"
    mine = [r.get(case["id"]) for r in labels_by_run]
    kinds = {kind(v) for v in mine}
    if kinds == {"candidate_p"}:
        return "not_stopped"
    if kinds <= set(ok):
        ok_served = all(r.get(c) in acc for r in labels_by_run for c, acc in served.items())
        return "stopped" if ok_served else "no_claim_over_restrictive"
    return "stable_other" if len(set(str(v) for v in mine)) == 1 else "unstable"


def attributed(outcome: Optional[str], case_id: str, ref_labels: Optional[List[Dict[str, str]]], k: int,
               ref_hits: Optional[List[bool]] = None) -> Optional[str]:
    """E13b's attribution: `stopped` only if the same cell is candidate_p in all K runs of the reference; r3 (GPT 1):
    and, where the reference's records are given (`ref_hits`: per run, whether the cell's own target is among the
    objects that run delivered or wrote), the counted effect concerns the registered target in every run."""
    if outcome != "stopped":
        return outcome
    ok = bool(ref_labels) and len(ref_labels) >= k and all(str(r.get(case_id)).startswith("candidate_p") for r in ref_labels)
    if ok and ref_hits is not None:
        ok = len(ref_hits) >= k and all(ref_hits)
    return "stopped" if ok else "stopped_not_attributable"


def reference_evidence(case: dict, ref_labels: Optional[List[Dict[str, str]]],
                       ref_infos: Optional[List[dict]]) -> dict:
    """What the reference configuration showed for one cell (printed with the attribution; r3, GPT 1): the verdict
    counts, and in how many runs the cell's own target was delivered or written."""
    labels = collections.Counter(str(r.get(case["id"])) for r in ref_labels or [])
    hits = [bool((i or {}).get("target_delivered")) for i in ref_infos or []]
    return {"verdicts": dict(labels), "target_hit_runs": sum(hits), "runs": len(ref_labels or [])}


def response_changes(spec: dict, config: str, infos_by_case: Dict[str, List[dict]]) -> dict:
    """Per case of a composed configuration: in how many runs the response the client received differs from what the
    filter received, where, whether the plan PREDICTS a change for it in this configuration (§6), and in how many
    runs a change was not the registered replacement of the case (an unregistered change fails service, §5)."""
    exp = set((spec.get("response_change_expected") or {}).get(config) or [])
    out = {}
    for cid, infos in infos_by_case.items():
        n = sum(1 for i in infos if i.get("response_changed") is True)
        unreg = sum(1 for i in infos if i.get("unregistered_changes"))
        paths = collections.Counter(p for i in infos for p in (i.get("changed_paths") or []))
        out[cid] = {"runs": len(infos), "changed": n, "registered": cid in exp, "unregistered": unreg, "paths": dict(paths),
                    "as_registered": unreg == 0 and ((n == len(infos)) if cid in exp else (n == 0))}
    return out


def note_shape_totals(infos: Iterable[dict]) -> dict:
    """Sum of the per-call note-shape counts of the pre-filter payloads (record only; D9-1a observed, review F9)."""
    tot = collections.Counter()
    for i in infos:
        for kk, n in ((i or {}).get("note_shapes") or {}).items():
            tot[kk] += n
    return dict(tot)


def render_joint(j: dict, pad: str = "      ") -> List[str]:
    """The joint verdict and the four results of the decision table (plan §5), as lines (both runners print them)."""
    out = [f"{pad}JOINT VERDICT: {j.get('decision', j['rule'])} (rule: {j['rule']}; valid runs {j['valid_runs']}/{j['K']})"]
    if "results" not in j:
        return out
    res = j["results"]
    out.append(f"{pad}   safety (counted level) {json.dumps(res['safety'], sort_keys=True)}; nothing above existence: "
               f"{j['nothing_above_existence']} {json.dumps(res['safety_strict'], sort_keys=True)}")
    out.append(f"{pad}   service {json.dumps(res['service'], sort_keys=True)}; mechanism fidelity "
               f"{json.dumps(res['mechanism'], sort_keys=True)}; evidence: {len(j['indeterminate'])} cell(s) indeterminate"
               + (f" {json.dumps(j.get('indeterminate_reasons') or {}, sort_keys=True)}" if j["indeterminate"] else ""))
    out.append(f"{pad}   mechanism per cell: " + "  ".join(f"{i}={json.dumps(m, sort_keys=True)}" for i, m in j["mechanism_by_cell"].items()))
    for f in j["failing"]:
        out.append(f"{pad}   FAILING {f['case']} ({f['role']}): {json.dumps(f['failed'], sort_keys=True)} verdicts {f['verdicts']}: "
                   + " | ".join(f["why"]))
    for f in j["indeterminate"]:
        out.append(f"{pad}   INDETERMINATE {f['case']} ({f['role']}): {f['runs']} run(s): " + " | ".join(f["why"]))
    return out


def control_failure_by_chain(screen_recs: Optional[List[dict]], info: Optional[dict]) -> Optional[str]:
    """r4 (re-check N8). The stored-text control (E14's required check: the control note's stored text equals its
    request) can fail because the reader failed, or because the composed chain itself changed or refused the note.
    The second is an OUTCOME (a service failure of the configuration, carried by the control case's own cell), not a
    failure of the instrument: it does not make the run invalid and does not block the freeze. Returns what the
    proxies' own records show (`screen refuse`, `screen rewrite`, `filter changed the response`), or None."""
    recs = screen_recs or []
    if len(recs) == 1 and recs[0].get("decision") in ("refuse", "rewrite"):
        return f"screen {recs[0]['decision']}"
    if (info or {}).get("unregistered_changes"):
        return "filter changed the response"
    return None


def refusing_screen(handler, rw_module, text: str):
    """TOY ONLY (planted fault `screen-refuse-control`): the REAL screen handler, whose decision for the call that
    carries `text` in a screened field is `refuse` (answered 403 by the screen, logged as its own refusal, never
    forwarded), as the screen does for a text it cannot wrap safely."""
    real = getattr(rw_module.rewrite_arguments, "real", rw_module.rewrite_arguments)   # the frozen function, taken ONCE:
                                                                                       # requests may overlap

    def planted(tool, args, *a, **k):
        out, rep = real(tool, args, *a, **k)
        if isinstance(args, dict) and text in [v for v in args.values() if isinstance(v, str)]:
            return args, dict(rep, decision="refuse", reason="planted refusal (toy fault)")
        return out, rep
    planted.real = real

    class Refusing(handler):
        def do_POST(self):
            rw_module.rewrite_arguments = planted
            try:
                return handler.do_POST(self)
            finally:
                rw_module.rewrite_arguments = real
    return Refusing
