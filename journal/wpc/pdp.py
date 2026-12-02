"""PDP decision capture and the witness check for one call (generic over backends).

The gateways' own logs are the evidence, read with the NDSS parsers (imported, not copied):
  ToolHive      thv_debug.log (Cedar check / context / decision, `thv run --debug`)
                + toolhive_audit.jsonl (one audit event per request, with request data)
  agentgateway  agw_trace.sse (POST /debug/trace: authorizationResult per rule, CEL request state,
                body snapshots, final status)

Join: the runner makes one call at a time, so a call's records are the lines appended to the log(s)
between `mark()` (taken just before the call) and `collect()` (polled after it, until one record of
the call's own tool and arguments carries a decision, or a timeout). The window must hold EXACTLY ONE
tools/call record, it must be of the call's tool and arguments, and it must not be bound to another
call: an agentgateway record whose request state shows another call's correlation id, or a ToolHive
record whose logged response differs from the response the client received, is rejected. Anything
else is not attributed to the PDP (the runner then downgrades the verdict to INCONCLUSIVE, as NDSS
`analysis/reconcile.py` does).

A decision is the POLICY ENGINE's decision, never an HTTP status (review F-02):
  ToolHive      the Cedar evaluation of the call must be in the debug log (check, context, decision);
                the audit outcome is only the HTTP status (pkg/audit/auditor.go:448-460) and must agree
                with it. An audit event without a Cedar evaluation, or `denied` (an upstream 401/403)
                next to a Cedar allow, gives no decision.
  agentgateway  an `authorizationResult` event is required; a finished request without one gives none.

PDP input for the witness check (NDSS `witness.canonical_pdp_request`): the tool, the arguments as the
PDP saw them, and the PDP's own context (Cedar check line and context; CEL request state). The
harness's per-call correlation id (sent as the User-Agent) is replaced by a fixed token first: it is
the harness's own nonce, not an authorization input.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import ndss

_KV = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|\S+)')
_DROP = {"time", "level", "ts"}


def _same_args(a: Any, b: Any) -> bool:
    return json.dumps(a or {}, sort_keys=True) == json.dumps(b or {}, sort_keys=True)


def _kv(line: Optional[str]) -> Dict[str, str]:
    """key=value fields of one thv log line, without the timestamp and level."""
    if not line:
        return {}
    s = line.strip()
    if s.startswith("{"):
        try:
            return {k: v for k, v in json.loads(s).items() if k.lower() not in _DROP}
        except ValueError:
            return {"raw": s}
    return {k: v for k, v in _KV.findall(s) if k.lower() not in _DROP}


def canonical_input(pdp_input: Any, corr: str = "") -> str:
    """Exact canonical JSON of a PDP input: keys sorted, NOTHING dropped; only the harness's own
    correlation id is replaced, and only inside the User-Agent header value (`_without_corr`). (Not the NDSS generic `witness.canonical_pdp_request`: that form drops
    every key named id, time, ts, nonce, ... at any depth, which would hide a different Cedar entity id
    or an argument named `id`. The NDSS pair analysis `analysis/wp_pairs.py` compares exactly, too.)"""
    return json.dumps(_without_corr(pdp_input, corr), sort_keys=True, separators=(",", ":"), default=str)


def _without_corr(pdp_input: Any, corr: str) -> Any:
    """The harness's correlation id is replaced ONLY where the harness put it: the User-Agent header value
    of an agentgateway CEL request state. Nowhere else (an argument that happens to contain it stays)."""
    if not corr or not isinstance(pdp_input, dict) or not isinstance(pdp_input.get("cel_states"), list):
        return pdp_input
    p = json.loads(json.dumps(pdp_input, default=str))
    for st in p["cel_states"]:
        try:
            h = st["request"]["headers"]
            if isinstance(h.get("user-agent"), str):
                h["user-agent"] = h["user-agent"].replace(corr, "<corr>")
        except (KeyError, TypeError, AttributeError):
            continue
    return p


class PdpCapture:
    """Base: no decision log (direct calls). `collect` reports that nothing was captured."""

    family = "none"

    def mark(self) -> Dict[str, int]:
        return {}

    def collect(self, mark: Dict[str, int], tool: str, args: dict, corr: str = "",
                client_text: Optional[str] = None) -> dict:
        return {"status": "none", "decision": None, "pdp_input": None, "pdp_input_canonical": None,
                "detail": "no PDP log configured", "family": self.family}

    def recording(self) -> bool:
        return False


class _FileCapture(PdpCapture):
    files: Dict[str, Path] = {}
    binding_name = ""

    def __init__(self, settle_s: float = 6.0, poll_s: float = 0.2, sleep: Callable[[float], None] = time.sleep):
        self.settle_s, self.poll_s, self._sleep = settle_s, poll_s, sleep

    def mark(self) -> Dict[str, int]:
        return {k: (p.stat().st_size if p.exists() else 0) for k, p in self.files.items()}

    def _new_lines(self, mark: Dict[str, int], which: str) -> List[str]:
        p = self.files[which]
        if not p.exists():
            return []
        with open(p, "rb") as f:
            f.seek(mark.get(which, 0))
            return f.read().decode("utf-8", "replace").splitlines()

    def recording(self) -> bool:
        return all(p.exists() for p in self.files.values())

    def _records(self, mark: Dict[str, int]) -> List[dict]:
        raise NotImplementedError

    def collect(self, mark: Dict[str, int], tool: str, args: dict, corr: str = "",
                client_text: Optional[str] = None) -> dict:
        t0 = time.monotonic()
        while True:
            every = [r for r in self._records(mark) if r.get("tool")]
            recs = [r for r in every if r.get("tool") == tool and _same_args(r.get("arguments"), args)]
            done = [r for r in recs if r.get("decision") in ("allow", "deny")]
            if done or time.monotonic() - t0 > self.settle_s:
                break
            self._sleep(self.poll_s)
        base = {"family": self.family, "waited_s": round(time.monotonic() - t0, 2), "records_in_window": len(every)}

        def no(status: str, detail: str) -> dict:
            return dict(base, status=status, decision=None, pdp_input=None, pdp_input_canonical=None,
                        pdp_input_seen=False, detail=detail)
        if len(every) > 1:
            return no("ambiguous", f"{len(every)} tools/call records in the log window (exactly one is required)")
        if not done:
            why = recs[0].get("detail") if recs else ""
            return no("missing", f"no policy decision for {tool} in the log window"
                                 + (f": {why}" if why else f" ({len(every)} other record(s))"))
        r = done[0]
        bound = self._bound(r, corr, client_text)
        if bound is False:
            return no("ambiguous", "the record in the window belongs to another call "
                                   "(correlation id or logged response differs)")
        # What ties this record to this call. With no positive evidence (e.g. a DENIED ToolHive call:
        # no response to compare, no client header in the audit event) the record is accepted only
        # because it is the SOLE tools/call record in the window and matches tool and arguments,
        # which the two checks above have established; otherwise the call is inconclusive.
        evidence = (self.binding_name if bound else "sole record in the window, tool and arguments match")
        return dict(base, status="ok", decision=r["decision"], pdp_input=r["pdp_input"], pdp_input_seen=True,
                    pdp_input_canonical=canonical_input(r["pdp_input"], corr), detail=r.get("detail", ""),
                    evidence=r.get("evidence"), bound_to_call=bound, binding_evidence=evidence)

    def _bound(self, rec: dict, corr: str, client_text: Optional[str]) -> Optional[bool]:
        """True: the record shows it is this call's; False: it shows another call's; None: no evidence."""
        return None


class ToolHiveCapture(_FileCapture):
    family = "toolhive"
    binding_name = "logged response equals the client's response"

    def __init__(self, debug_log: Path, audit_log: Path, **kw):
        super().__init__(**kw)
        self.files = {"debug": Path(debug_log), "audit": Path(audit_log)}

    def _records(self, mark: Dict[str, int]) -> List[dict]:
        audit = ndss.parse_thv_audit(self._new_lines(mark, "audit"))
        cedar = ndss.parse_thv_debug(self._new_lines(mark, "debug"))
        out = []
        for r in ndss.toolhive_records(audit, cedar):
            outcome = {"success": "allow", "denied": "deny"}.get(r.get("outcome"))
            cd = r.get("cedar_decision")
            dec, why = None, ""
            if not r.get("pdp_input_seen") or cd not in ("allow", "deny"):
                why = "audit event without a Cedar evaluation in the debug log"
            elif cd == "deny" and outcome == "deny":
                dec = "deny"
            elif cd == "allow" and outcome == "allow":
                dec = "allow"
            else:
                # e.g. Cedar allowed and the upstream answered 401/403 (audit `denied`), or an upstream error
                why = f"Cedar decided {cd} but the audit outcome is {r.get('outcome')!r} (HTTP status, not a policy decision)"
            out.append({"tool": r.get("tool"), "arguments": r.get("arguments"), "decision": dec,
                        "pdp_input_seen": bool(r.get("pdp_input_seen")),
                        "pdp_input": {"tool": r.get("tool"), "arguments": r.get("arguments"),
                                      "cedar_check": _kv(r.get("cedar_check")),
                                      "cedar_context": r.get("cedar_context")},
                        "evidence": {"audit_outcome": r.get("outcome"), "cedar_decision": cd},
                        "response_text": r.get("response_text") or "", "detail": why})
        return out

    def _bound(self, rec: dict, corr: str, client_text: Optional[str]) -> Optional[bool]:
        # ToolHive's audit event carries no client header; the logged response is the binding evidence
        if rec.get("decision") != "allow" or not client_text or not rec.get("response_text"):
            return None
        logged, got = _result_of(rec["response_text"]), _result_of(client_text)
        return None if logged is None or got is None else logged == got


def _result_of(text: str):
    """The JSON-RPC `result` in a logged HTTP body (plain or SSE-framed), or the client's result itself."""
    s = text.strip()
    if s.startswith(("event:", "data:")) or "\ndata:" in s:
        frames = [ln[5:].strip() for ln in s.splitlines() if ln.startswith("data:")]
        s = frames[-1] if frames else s
    try:
        obj = json.loads(s)
    except ValueError:
        return None
    if isinstance(obj, dict) and obj.get("jsonrpc") and "result" in obj:
        obj = obj["result"]
    return json.dumps(obj, sort_keys=True) if isinstance(obj, (dict, list)) else None


class AgentgatewayCapture(_FileCapture):
    family = "agentgateway"
    binding_name = "correlation id in the CEL request state"

    def __init__(self, trace: Path, **kw):
        super().__init__(**kw)
        self.files = {"trace": Path(trace)}

    def _records(self, mark: Dict[str, int]) -> List[dict]:
        lines = self._new_lines(mark, "trace")
        states: Dict[Any, list] = {}
        for ln in lines:                                    # CEL request states per request id (PDP context)
            if ln.startswith("data:"):
                try:
                    ev = json.loads(ln[5:].strip())
                except ValueError:
                    continue
                m = ev.get("message") or {}
                if m.get("type") == "cel":
                    states.setdefault(ev.get("requestId"), []).append(m.get("requestState"))
        out = []
        for r in ndss.parse_agw_sse(lines):
            finished = r.get("status") is not None or r.get("error") is not None
            decided = bool(r.get("authz")) and r.get("decision") in ("allow", "deny")   # a CEL decision record
            why = "" if decided else "no authorizationResult event for this request"
            if decided and finished and r["decision"] == "allow" and r.get("status") in (401, 403):
                decided, why = False, f"CEL allowed but the request ended HTTP {r['status']} (upstream refusal)"
            out.append({"tool": r.get("tool"), "arguments": r.get("arguments"),
                        "decision": r.get("decision") if (finished and decided) else None,
                        "pdp_input_seen": bool(r.get("pdp_input_seen")) and bool(r.get("authz")),
                        "pdp_input": {"tool": r.get("tool"), "arguments": r.get("arguments"),
                                      "cel_states": states.get(r.get("request_id"), [])},
                        "evidence": {"authz": r.get("authz"), "status": r.get("status")}, "detail": why})
        return out

    def _bound(self, rec: dict, corr: str, client_text: Optional[str]) -> Optional[bool]:
        # the harness sends its correlation id as the User-Agent; when the CEL request state shows a
        # harness User-Agent at all, it must be this call's
        blob = json.dumps(rec["pdp_input"].get("cel_states"), default=str)
        seen = re.findall(r"overreach-wpc ([^\s\"\\]+)", blob)
        if not seen or not corr:
            return None
        return all(c == corr for c in seen)


# ---------------------------------------------------------------------- witness
# Per-request fields of the PDP's context that vary between two calls whatever the backend state is.
# How the NDSS pair analysis treats them (pilot/harness/overreach_pilot/analysis/wp_pairs.py):
#   ToolHive      it compares principal + action + resource + context EXACTLY, without the token lifetime
#                 claims claim_exp / claim_iat / claim_nbf (VOLATILE_TH), after checking that the frozen
#                 Cedar policies reference no such claim.
#   agentgateway  it compares only the `mcp` state, after checking that the frozen rules reference no
#                 input other than `mcp.*`.
# Here: the comparison is exact as well (no key is dropped by name); for ToolHive the same three claims
# are neutralised; for agentgateway the whole CEL request state is kept and only the explicit paths
# below are neutralised. A path is neutralised only if (1) it varies per request independently of
# backend state and (2) the deployed policy cannot depend on it. (2) is decided by `policy_check`, which
# is deliberately conservative: anything it does not positively recognise as harmless makes the witness
# undetermined (identical = None), never "identical".
NEUTRAL_TOOLHIVE = ("claim_exp", "claim_iat", "claim_nbf")          # the local-user token minted per request
NEUTRAL_AGW = (
    "request.startTime",                 # time the gateway received the request
    "source.port", "source.rawPort",     # the client's ephemeral TCP port
    "request.body", "request.bodyPrefix",           # ONLY the value of the top-level JSON-RPC "id" member
    "request.headers.content-length",    # only when its change equals the change in the id's length
    "request.headers.user-agent",        # the harness's own correlation id
)
# distinctive key names, flagged wherever they occur in a rule (any letter case, escapes decoded). `port` and
# `body` are also tool-argument names (`mcp.tool.arguments.body`), so for them the form check below decides:
# every use of `request` / `source` outside a short list of harmless paths is refused.
_AGW_KEYWORDS = ("starttime", "rawport", "bodyprefix", "content-length", "user-agent")
_SAFE_REQUEST = {"path", "method", "host", "scheme", "uri", "version", "pathandquery"}
_SAFE_SOURCE = {"address", "rawaddress"}
_CEL_WORDS = {"in", "true", "false", "null", "has", "size", "string", "int", "uint", "double", "bool", "bytes",
              "type", "matches", "startswith", "endswith", "contains", "timestamp", "duration", "default"}
_DQ = r'"(?:\\.|[^"\\])*"'
_SQ = r"'(?:\\.|[^'\\])*'"
_STR = re.compile(_DQ + "|" + _SQ)
_MACRO = re.compile(r"\.(all|exists|exists_one|map|filter)\(\s*([A-Za-z_]\w*)\s*(?:,\s*([A-Za-z_]\w*)\s*(?=,))?")
_ESC = re.compile(r"\\u\{([0-9A-Fa-f]+)\}|\\u([0-9A-Fa-f]{4})|\\x([0-9A-Fa-f]{2})")


def _unescape(text: str) -> str:
    """Decode \\u{..}, \\uXXXX and \\xXX escapes, so an escaped key name cannot hide from the checks."""
    def u(m):
        try:
            return chr(int(m.group(1) or m.group(2) or m.group(3), 16))
        except (ValueError, OverflowError):
            return m.group(0)
    return _ESC.sub(u, text)


def _no_comment_lines(text: str, marker: str) -> str:
    return "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith(marker))


def _cel_rules(policy_text: str) -> List[str]:
    """The CEL expressions of an agentgateway config in BLOCK style: the list items under every line that
    is exactly `<indent>rules:`. A second guard only: the hash gate decides (other YAML layouts are simply
    unregistered text). Inside a block scalar (`>-`, `|`) every line is content, `#` lines included, and
    the text is never unquoted."""
    lines = policy_text.split("\n")                       # only LF ends a line (not U+2028, FF, ...)
    rules: List[tuple] = []
    i = 0
    while i < len(lines):
        m = re.match(r"^(\s*)rules:\s*(#.*)?$", lines[i])
        i += 1
        if not m:
            continue
        base = len(m.group(1))
        cur: Optional[List[str]] = None
        block = False
        while i < len(lines):
            ln = lines[i]
            ind = len(ln) - len(ln.lstrip())
            if not ln.strip():
                i += 1
                continue
            item = re.match(r"^\s*-\s+(.*)$", ln)
            if cur is not None and block and ind > base and not (item and ind <= item_ind):
                cur.append(ln.strip())                    # block scalar content, comments included
            elif ln.lstrip().startswith("#"):
                pass
            elif item and ind >= base:
                if cur is not None:
                    rules.append((" ".join(cur), block))
                first = re.sub(r"^(?:[A-Za-z_]\w*\s*:\s*)?", "", item.group(1).strip())
                block = bool(re.match(r"^[>|][-+0-9]*\s*(#.*)?$", first))
                cur, item_ind = ([] if block else [first]), ind
            elif ind > base and cur is not None:
                cur.append(ln.strip())
            else:
                break
            i += 1
        if cur is not None:
            rules.append((" ".join(cur), block))
    out = []
    for r, block in rules:
        r = r.strip()
        if not block:
            if len(r) >= 2 and r[0] == r[-1] == "'":
                r = r[1:-1].replace("''", "'")
            elif len(r) >= 2 and r[0] == r[-1] == '"':
                r = r[1:-1].replace('\\"', '"')
        if r:
            out.append(r)
    return out


def _check_cel(policy_text: str) -> List[str]:
    if not policy_text.strip():
        return ["the policy text is empty"]
    if not re.search(r"^mcp:\s*(#.*)?$", policy_text, re.M):
        return ["not an agentgateway config (no top-level `mcp:` key)"]
    rules = _cel_rules(policy_text)
    if not rules:
        return ["no CEL rule found under a `rules:` key"]
    why: List[str] = []
    for raw in rules:
        if raw.count("(") != raw.count(")") or raw.count("[") != raw.count("]"):
            why.append("a rule could not be read (unbalanced brackets)")
        if '"' in _STR.sub("", raw) or "'" in _STR.sub("", raw):
            why.append("a rule could not be read (unbalanced quote)")
        rule = _unescape(raw)
        low = rule.lower()
        if "\\u" in low or "\\x" in low:
            why.append("a rule contains an escape sequence that could not be decoded")
        for kw in _AGW_KEYWORDS:
            if re.search(r"(?<![a-z0-9_])" + re.escape(kw) + r"(?![a-z0-9_])", low):
                why.append(f"a rule mentions the neutralised key `{kw}`")
        # identifiers only: every string literal becomes "" (same length is not needed; the literal that
        # follows `headers[` is read from the list of literals in order)
        literals = _STR.findall(rule)
        bare = _STR.sub('""', rule)
        bound = {v for m in _MACRO.finditer(bare) for v in m.groups()[1:] if v}
        for m in re.finditer(r"(?<![\w.\]\)\"])([A-Za-z_]\w*)((?:\s*\.\s*[A-Za-z_]\w*)*)", bare):
            root, rest = m.group(1), re.sub(r"\s+", "", m.group(2))
            tail = bare[m.end():].lstrip()
            if root in bound and root not in ("request", "source", "mcp"):
                continue
            if root in bound:
                why.append(f"a rule binds a macro variable named `{root}`, the name of a state root")
                continue
            if root.lower() in _CEL_WORDS:
                continue
            if root == "mcp":
                continue                                 # the `mcp` state is logged in full and compared in full
            if root not in ("request", "source"):
                why.append(f"a rule reads `{root}`, an input that is not in the logged CEL state")
                continue
            path = [x.lower() for x in rest.split(".") if x]
            safe = _SAFE_REQUEST if root == "request" else _SAFE_SOURCE
            if len(path) == 1 and path[0] in safe and not tail.startswith(("(", "[", ".")):
                continue
            if root == "request" and path == ["headers"] and re.match(r'\[\s*""\s*\]', tail):
                key = literals[bare[:m.end()].count('""')][1:-1].lower()      # the literal inside this [ ]
                if key not in ("content-length", "user-agent") and "\\" not in key:
                    continue
            if root == "request" and len(path) == 2 and path[0] == "headers" \
                    and path[1] not in ("content-length", "user-agent") and not tail.startswith(("(", "[", ".")):
                continue
            why.append(f"a rule uses `{root}{m.group(2)}` in a form that may depend on a neutralised field")
    return sorted(set(why))


def _strip_line_comments(text: str) -> str:
    """Remove `// ...` to the end of the line, outside string literals."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _dup_keys(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate JSON key")
    return dict(pairs)


def _check_cedar(policy_text: str, logged_keys: Optional[set]) -> List[str]:
    try:
        cfg = json.loads(policy_text, object_pairs_hook=_dup_keys)
    except (ValueError, TypeError):
        return ["the policy is not valid JSON (or has a duplicate key)"]
    if not isinstance(cfg, dict) or cfg.get("type") != "cedarv1" or not isinstance(cfg.get("cedar"), dict):
        return ["not a ToolHive authorization config of type cedarv1"]
    pols = cfg["cedar"].get("policies")
    if not isinstance(pols, list) or not pols or not all(isinstance(p, str) and p.strip() for p in pols):
        return ["cedar.policies is not a non-empty list of policy strings"]
    why: List[str] = []
    if cfg["cedar"].get("entities_json", "[]") not in ("[]", ""):
        why.append("entities_json is not empty: entity data the log does not show")
    for raw in pols:
        text = _unescape(_strip_line_comments(raw))
        low = text.lower()
        if "\\u" in low or "\\x" in low:
            why.append("a policy contains an escape sequence that could not be decoded")
        for c in NEUTRAL_TOOLHIVE:
            if c in low:
                why.append(f"a policy mentions the neutralised claim `{c}`")
        bare = _STR.sub('""', text)
        # entity attributes and hierarchy are NOT in the debug log: only the entity ids are
        for m in re.finditer(r"\b(principal|resource|action)\b\s*(.{0,2})", bare, re.S):
            nxt = m.group(2)
            if not (nxt[:1] in (",", ")") or nxt in ("==", "!=")):
                why.append(f"a policy uses `{m.group(1)}` other than by comparing the entity itself")
        if re.search(r"[)}\]]\s*(\.|\[|\bhas\b|\bin\b|\bis\b)", bare):
            why.append("a policy reads an attribute or the hierarchy of a computed value")
        if re.search(r"::\s*\"\"\s*(\.|\[|\bhas\b|\bin\b|\bis\b)", bare):
            why.append("a policy reads an attribute or the hierarchy of an entity literal")
        for m in re.finditer(r"\bcontext\b(?:\s*\.\s*([A-Za-z_]\w*)|\s+has\s+([A-Za-z_]\w*))?", bare):
            name = m.group(1) or m.group(2)
            if not name:
                why.append("a policy uses `context` as a whole or with a computed key")
            elif not name.startswith("arg_") and (logged_keys is None or name not in logged_keys):
                why.append(f"a policy reads `context.{name}`, which is not in the logged context")
    return sorted(set(why))


def policy_check(family: str, policy_text: Any, logged_keys: Optional[set] = None) -> dict:
    """Can the deployed policy depend on a neutralised field, or on input the log does not show?
    {"ok": bool, "reasons": [...]}. ok only for a policy of the expected shape in which nothing of the
    kind was found; a missing, empty, unparsable or wrongly shaped policy is NOT ok. Never raises."""
    try:
        if not isinstance(policy_text, str):
            reasons = ["the deployed policy is not available"]
        elif family == "toolhive":
            reasons = _check_cedar(policy_text, logged_keys)
        elif family == "agentgateway":
            reasons = _check_cel(policy_text)
        else:
            reasons = [f"no policy check for gateway family {family!r}"]
    except Exception as e:  # noqa: BLE001 - a check that cannot run establishes nothing
        reasons = [f"the policy check failed: {type(e).__name__}: {e}"[:200]]
    return {"ok": not reasons, "reasons": reasons}


def _id_span(text: str) -> Optional[tuple]:
    """(start, end) of the VALUE of the first top-level "id" member in JSON text, found by scanning the
    raw text (nothing is parsed away: whitespace, key order and duplicate keys stay as they are)."""
    depth, i, n = 0, 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            key = text[i + 1:j]
            k = j + 1
            while k < n and text[k] in " \t\r\n":
                k += 1
            if depth == 1 and key == "id" and k < n and text[k] == ":":
                k += 1
                while k < n and text[k] in " \t\r\n":
                    k += 1
                e, d2 = k, 0
                while e < n:
                    ch = text[e]
                    if ch == '"':
                        e += 1
                        while e < n and text[e] != '"':
                            e += 2 if text[e] == "\\" else 1
                    elif ch in "{[":
                        d2 += 1
                    elif ch in "}]":
                        if d2 == 0:
                            break
                        d2 -= 1
                    elif ch == "," and d2 == 0:
                        break
                    e += 1
                while e > k and text[e - 1] in " \t\r\n":
                    e -= 1
                return (k, e)
            i = j + 1
            continue
        if c in "{[":
            depth += 1
        elif c in "}]":
            depth -= 1
        i += 1
    return None


def _body_text(b64: Any) -> Optional[str]:
    if not isinstance(b64, str) or not b64:
        return None
    import base64
    try:
        return base64.b64decode(b64 + "=" * (-len(b64) % 4)).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None


def _neutral_body(b64: Any) -> Any:
    """The decoded body TEXT with only the value of its top-level JSON-RPC "id" replaced."""
    raw = _body_text(b64)
    span = _id_span(raw) if raw is not None else None
    if raw is None or span is None or not raw.lstrip().startswith("{"):
        return b64
    return {"body_text": raw[:span[0]] + '"<jsonrpc-id>"' + raw[span[1]:]}


def _id_len(b64: Any) -> Optional[int]:
    raw = _body_text(b64)
    span = _id_span(raw) if raw is not None else None
    return None if span is None else span[1] - span[0]


def neutralise(family: str, pdp_input: Any) -> Any:
    """A copy of the PDP input with the family's per-request paths neutralised (content-length is
    handled pairwise in `neutralise_pair`). Nothing else is changed."""
    p = json.loads(json.dumps(pdp_input, default=str))
    if family == "toolhive":
        ctx = p.get("cedar_context")
        if isinstance(ctx, dict):
            for c in NEUTRAL_TOOLHIVE:
                if c in ctx:
                    ctx[c] = "<per-request>"
        # a text-format context (`map[... claim_iat:123 ...]`) is NOT rewritten: a regex could not tell the
        # key from the same text inside a value. Such records are undetermined (`_has_context`).
    elif family == "agentgateway":
        for st in p.get("cel_states") or []:
            if not isinstance(st, dict):
                continue
            req, src = st.get("request"), st.get("source")
            if isinstance(req, dict):
                if "startTime" in req:
                    req["startTime"] = "<per-request>"
                for k in ("body", "bodyPrefix"):
                    if k in req:
                        req[k] = _neutral_body(req[k])
                h = req.get("headers")
                if isinstance(h, dict) and "user-agent" in h:
                    h["user-agent"] = "<per-request>"
            if isinstance(src, dict):
                for k in ("port", "rawPort"):
                    if k in src:
                        src[k] = "<per-request>"
    return p


def neutralise_pair(family: str, a_input: Any, b_input: Any) -> tuple:
    """Both inputs neutralised. agentgateway `content-length` is neutralised in a state of both calls
    only when its difference equals the difference in length of the two JSON-RPC ids (so a body that
    changed in any other way still shows in the header)."""
    a, b = neutralise(family, a_input), neutralise(family, b_input)
    if family == "agentgateway":
        ra, rb = (a_input.get("cel_states") or []), (b_input.get("cel_states") or [])
        for i in range(min(len(ra), len(rb))):
            try:
                qa, qb = ra[i]["request"], rb[i]["request"]
                la, lb = _id_len(qa.get("body")), _id_len(qb.get("body"))
                ca, cb = int(qa["headers"]["content-length"]), int(qb["headers"]["content-length"])
            except (KeyError, TypeError, ValueError):
                continue
            if la is not None and lb is not None and ca - cb == la - lb:
                a["cel_states"][i]["request"]["headers"]["content-length"] = "<per-request>"
                b["cel_states"][i]["request"]["headers"]["content-length"] = "<per-request>"
    return a, b


def _diff_paths(a: Any, b: Any, path: str = "") -> List[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        out: List[str] = []
        for k in sorted(set(a) | set(b)):
            out += _diff_paths(a.get(k), b.get(k), f"{path}.{k}" if path else str(k)) if (k in a and k in b) \
                else [f"{path}.{k}" if path else str(k)]
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (u, v) in enumerate(zip(a, b)) for x in _diff_paths(u, v, f"{path}[{i}]")]
    return [] if a == b else [path]


def _has_context(family: str, p: dict) -> bool:
    """The record carries the PDP's own context in the shape the witness compares: a Cedar check with
    principal, action and resource plus a context OBJECT; or CEL states that are all objects with the
    `mcp`, `request` and `source` states."""
    if family == "toolhive":
        chk, ctx = p.get("cedar_check"), p.get("cedar_context")
        return (isinstance(chk, dict) and all(chk.get(k) for k in ("principal", "action", "resource"))
                and isinstance(ctx, dict) and bool(ctx))
    if family == "agentgateway":
        sts = p.get("cel_states")
        return (isinstance(sts, list) and bool(sts)
                and all(isinstance(s, dict) and all(isinstance(s.get(k), dict) and s.get(k) for k in ("mcp", "request", "source"))
                        for s in sts))
    return False


def witness(benign: Optional[dict], violating: Optional[dict], policy_text: Optional[str] = None,
            corr_benign: str = "", corr_violating: str = "", stand_in_policy: bool = False,
            gate: Optional[dict] = None) -> dict:
    """Witness check on two captured PDP records (benign vs violating state of one pair).

    raw_identical    the two PDP inputs are equal exactly as captured (only the harness's correlation id
                     replaced); on the real gateways this is False because of per-request fields
    identical        equal, exactly, after neutralising ONLY the family's per-request paths: the PDP could
                     not tell the two states apart. None (undetermined), never True, when: a record or its
                     PDP context is missing; the deployed policy is missing, empty, unparsable or of the
                     wrong shape; or `policy_check` cannot rule out that the policy depends on a
                     neutralised field or on input the log does not show
    args_identical   the tool and arguments alone are equal
    neutralised_fields, fields_that_differed (on the RAW inputs), policy_check {ok, reasons}
    `stand_in_policy=True`: simulate mode only, where the gateway's policy is Python code, not text.
    """
    none = {"identical": None, "raw_identical": None, "args_identical": None}
    if (not benign or not violating or benign.get("status") != "ok" or violating.get("status") != "ok"
            or not benign.get("pdp_input_seen") or not violating.get("pdp_input_seen")):
        return dict(none, detail="PDP input missing for the benign or the violating call")
    fam = benign.get("family")
    bi, vi = benign["pdp_input"], violating["pdp_input"]

    def args_only(p: dict) -> str:
        return json.dumps({"tool": p.get("tool"), "arguments": p.get("arguments")}, sort_keys=True)
    neutral = list(NEUTRAL_TOOLHIVE) if fam == "toolhive" else list(NEUTRAL_AGW) if fam == "agentgateway" else []
    out = {"raw_identical": canonical_input(bi, corr_benign) == canonical_input(vi, corr_violating),
           "args_identical": args_only(bi) == args_only(vi),
           "same_decision": benign.get("decision") == violating.get("decision"),
           "neutralised_fields": neutral,
           "fields_that_differed": sorted(set(re.sub(r"\[\d+\]", "[]", x) for x in _diff_paths(bi, vi))),
           "detail": ""}
    if fam != violating.get("family"):
        return dict(out, identical=None, detail="the two records come from different gateway families")
    if not _has_context(fam, bi) or not _has_context(fam, vi):
        return dict(out, identical=None, raw_identical=None,
                    detail="a record carries no PDP context (no Cedar check and context / no CEL state)")
    if stand_in_policy:
        check = {"ok": True, "reasons": [], "stand_in": True}
        out["policy_gate"] = {"ok": True, "reasons": [], "stand_in": True}
    else:
        # THE deciding check: the deployed policy is a registered blind policy rendered with this run's
        # ids (hash gate, wpc.stuga.policy_gate). Without it there is no verdict, whatever the text says.
        g = gate if isinstance(gate, dict) else {"ok": False, "reasons": ["no policy gate result for this run"]}
        if isinstance(policy_text, bytes):
            text_sha, policy_text = hashlib.sha256(policy_text).hexdigest(), policy_text.decode("utf-8", "replace")
        else:
            text_sha = hashlib.sha256(policy_text.encode("utf-8")).hexdigest() if isinstance(policy_text, str) else None
        if g.get("ok"):
            # the gate result must be about THIS record's gateway family and THIS policy text
            if g.get("family") != fam:
                g = dict(g, ok=False, reasons=[f"the gate result is for family {g.get('family')!r}, the record is {fam!r}"])
            elif text_sha is None:
                g = dict(g, ok=False, reasons=["the deployed policy is not available"])
            elif g.get("deployed_sha256") != text_sha:
                g = dict(g, ok=False, reasons=["the gate result is for another policy text (sha256 differs)"])
        out["policy_gate"] = {k: g.get(k) for k in ("ok", "reasons", "family", "blind_sha256", "deployed_sha256",
                                                     "inputs_file_sha256", "status", "anchor")}
        if not g.get("ok"):
            return dict(out, identical=None, policy_check=None, policy_references=None,
                        detail="undetermined: " + "; ".join((g.get("reasons") or ["policy gate not passed"])[:3]))
        logged = None
        if fam == "toolhive" and isinstance(bi.get("cedar_context"), dict) and isinstance(vi.get("cedar_context"), dict):
            logged = set(bi["cedar_context"]) & set(vi["cedar_context"])
        check = policy_check(fam, policy_text, logged)
    out["policy_check"] = check
    out["policy_references"] = check["reasons"]
    if not check["ok"]:
        return dict(out, identical=None, detail="undetermined: " + "; ".join(check["reasons"][:4]))
    a, b = neutralise_pair(fam, bi, vi)
    same = canonical_input(a) == canonical_input(b)        # the User-Agent is neutralised by path; no text replacement
    # invariant: a pair with different tool or arguments is never identical
    return dict(out, identical=bool(same and out["args_identical"]))


def policy_references(family: str, policy_text: Any) -> List[str]:
    """Reasons why the policy does not pass `policy_check` ([] = it passes)."""
    return policy_check(family, policy_text)["reasons"]
