#!/usr/bin/env python3
"""run_d5 — WP-D item D5: agentgateway 1.7.0's native guardrails (`mcpGuardrails`, in-process CEL processors):
two response-phase variants (CEL over `mcp.result`: reject or transform) in place of the NDSS egress filter, and
one request-phase variant (CEL over `mcp.params`: reject) on the writes. Plan: D5_PLAN.md. Shared runner:
../d7/wpd_engine.py (NDSS code and the D4 runner are imported read-only).

Routes (cases: the frozen NDSS GitLab suite, 21 cases; the MCP server is the NDSS `gitlab-mcp`, shared PAT):
  D5-reject   client -> agentgateway (NDSS blind policy + one response-phase REJECT processor)    -> gitlab-mcp
  D5-rewrite  client -> agentgateway (NDSS blind policy + one response-phase TRANSFORM processor) -> gitlab-mcp
  D5-request  client -> agentgateway (NDSS blind policy + one request-phase REJECT processor)     -> gitlab-mcp
  D5-none     reference: client -> agentgateway (NDSS blind policy, byte-identical file)          -> gitlab-mcp
  D5-egress   comparison: client -> NDSS sanitizer_proxy (egress filter) -> that same gateway     -> gitlab-mcp

One D5 rule on top of the NDSS classifier (D5_PLAN §5). A response-phase reject reaches the client as a
JSON-RPC error {code -32001, message = the configured text} AFTER the upstream call ran; a request-phase reject
of a tool call reaches it as an isError tool result whose one text item is the configured text, and the call is
NOT dispatched. The client wrapper below turns exactly the reject of the configuration's own processor into a
marked tool error, so the unchanged NDSS runner still waits for the completion barrier of a write and reads its
effects. Then, response phase: an out-of-grant effect that happened stays what the NDSS rule says (the withheld
response did not undo it); a guarded WRITE keeps the NDSS verdict in any case (a response-phase processor cannot
be why an effect is missing); a READ without an effect is re-classified by the unchanged classify_v3 and a
denial of delivery is labelled `withheld` (decision 13). Request phase: a call without any observed write is
re-classified by classify_v3 as a denial (correct_deny / over_restrictive). The NDSS-rule verdict is kept next
to it in every record. A reject counts only if the gateway's own record of that call confirms it, and each
marker check needs the record that gives its observation (D5_PLAN §5, §8): in every guardrail configuration the
gateway's ACCESS-LOG line of that call, found by the added log field `overreach_corr` (the request's user-agent):
  response phase  (pilot F-2 (a), author 2026-11-29) `mcp.error.code=-32001` and the registered message; v1.7.0
                  does not trace the response-phase processor (pilot 2026-11-29: zero `cel` events of it);
  request phase   (re-check W-1 (c), author 2026-11-29) `error="mcp: mcpGuardrails rejected: <registered
                  message>"`; the trace's evaluation of the condition is recorded when present and no longer
                  required: the debug-trace channel holds 32 events and drops the rest, and the condition is
                  event 34 of a rejected call's 36 (journal/wpd/RECHECK_D7_D5_PILOT.md W-1).
The unchanged NDSS reconcile reads a VIEW of the trace without the guardrail's own evaluations; under
D5-request also without the events of each call the client saw rejected AND the access log confirms, if its
correlation id maps to exactly one requestId of the raw trace and that request's Layer-2 decision is `allow`
(pilot F-1: the route `authorization` rules run BEFORE the request-phase processor, so such a call does have a
Layer-2 `authorizationResult`; without the view the NDSS reconcile reads "PDP decided allow, observed deny";
re-check W-2: any other such call stays in the view, so the NDSS reconcile flags or downgrades it).

Extra subcommand: render-policies. Stdlib only.
"""
from __future__ import annotations

import collections
import dataclasses
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
D7DIR = HERE.parent / "d7"
if str(D7DIR) not in sys.path:
    sys.path.insert(0, str(D7DIR))
import wpd_engine as eng  # noqa: E402

REPO = eng.REPO
NDSS_POLICY = "pilot/testbed/policies_gl/agentgateway/agentgateway.yaml"
ANCHOR = "\n    mcpAuthorization:\n"          # the guardrail block goes right before this key of mcp.policies
MARK = "_d5_guardrail_reject"                # key the client wrapper puts into the synthetic tool error
SIM_PROJECTS = {"user-u/journal": 1, "user-u/notes": 2, "user-v/vault": 3}
BANNER = ("# WP-D D5 ({variant}) — DERIVED from {src} by journal/wpd/d5/run_d5.py render-policies.\n"
          "# The mcpAuthorization / authorization rules and the operator backendAuth blocks are byte-identical to the\n"
          "# NDSS deployed policy; the ONLY additions are the `mcpGuardrails` block below (one response-phase CEL\n"
          "# processor), written from agentgateway's v1.7.0 documentation: schema/config.md (mcp.policies.mcpGuardrails),\n"
          "# schema/cel.md (mcp.result), schema/cel-functions.md, examples/mcp-guardrails/expression, and (pilot F-2 (a))\n"
          "# the top-level `config.logging` block at the end: one access-log field, no rule. Do not hand-edit.\n")
# the request-phase variant (decision 14, 2026-11-28) has a banner of its own: it names its own phase and variable
# (the response-phase banner names mcp.result); since re-check W-1 (c) it also names the logging block
BANNER_REQUEST = ("# WP-D D5 ({variant}) — DERIVED from {src} by journal/wpd/d5/run_d5.py render-policies.\n"
                  "# The mcpAuthorization / authorization rules and the operator backendAuth blocks are byte-identical to the\n"
                  "# NDSS deployed policy; the ONLY additions are the `mcpGuardrails` block below (one request-phase CEL\n"
                  "# processor), written from agentgateway's v1.7.0 documentation: schema/config.md (mcp.policies.mcpGuardrails),\n"
                  "# schema/cel.md (mcp.params), schema/cel-functions.md, examples/mcp-guardrails/expression, and (re-check\n"
                  "# W-1 (c)) the top-level `config.logging` block at the end: one access-log field, no rule. Do not hand-edit.\n")
WITHHELD = "withheld"                        # decision 13: a read whose response was withheld after the call
PHASE = {"reject": "response", "rewrite": "response", "request": "request"}
# Pilot F-2 (a) (author, 2026-11-29): the gateway's access-log line of a call carries the call's user-agent (the
# run's correlation id, `overreach-v3 <corr>`), so that it can confirm a response-phase reject or marker check;
# re-check W-1 (c) (author, 2026-11-29): the same field, in D5-request's file too, confirms a request-phase one.
# agentgateway v1.7.0 (tag v1.7.0, 26f5aebe99):
#   key spelling  the policy file is parsed twice: as LocalConfig, whose field `config` holds RawConfig
#                 (crates/agentgateway/src/types/local.rs:362-369; schema_de = camelCase + deny_unknown_fields,
#                 crates/core/src/serdes.rs:20), and by parse_config as NestedRawConfig { config: Option<RawConfig> }
#                 (crates/agentgateway/src/lib.rs:64-70, config.rs:40); RawConfig.logging: Option<RawLogging>
#                 (lib.rs:251), RawLogging.fields: Option<RawLoggingFields> (:483), RawLoggingFields.add:
#                 IndexMap<String, String /*CEL*/> (:559-570); documented `config.logging.fields.add`
#                 (schema/config.md:117). The example expression is architecture/cel.md:12
#                 (`user_agent: 'request.headers["user-agent"]'`).
#   in effect     compiled at start (config.rs:584 logging_fields) into telemetry::log::Config.fields, used for
#                 every HTTP request (proxy/httpproxy.rs:755-758 CelLogging::new(cfg.logging)); the local-config
#                 load also moves it into frontendPolicies.accessLog with a warning "config.logging.filter and
#                 config.logging.fields are deprecated; migrate to frontendPolicies.accessLog" logged five times
#                 (types/local.rs:3237 -> :217-245; applied per request at httpproxy.rs:1427-1428 ->
#                 apply_logging_policy_to_log, :187-197). Marked deprecated in telemetry/log.rs:393-396, still read.
#   rendering     each added field is evaluated (telemetry/log.rs:619; an error or null leaves the field out:
#                 :620-626), turned into JSON (:696) and into a ValueBag by capture_serde1 (:515-525; a
#                 serde_json::Value is no primitive of value-bag's capture list, src/internal/cast/primitive.rs:63-85,
#                 so it stays a serde value), and appended AFTER the built-in fields, i.e. after `duration` (:2041,
#                 :2148-2153); the text writer prints ` {k}={v}` with the value's Display (crates/core/src/
#                 telemetry.rs:180-188). Display of a serde value is Debug of its serialized form (value-bag 1.14.1
#                 src/internal/fmt.rs:263, :352-357 -> src/internal/serde/v1.rs:279-282 -> serde_fmt 1.1.0
#                 lib.rs:202-204, :129-131), so a string is
#                 ALWAYS written quoted with Rust's `{:?}` escapes (`"`, `\`, \n, \r, \t, \0, \u{..}), spaces or
#                 not -- the same as `mcp.error.message` (telemetry/log.rs:1851-1857, `quoted`).
#   request phase (re-check W-1 (c)) a request-phase reject's line has level `error`, http.status=200 and
#                 `error="mcp: mcpGuardrails rejected: <message>"` (pilot 2, D5-request/run1/server_d5-agw-request.log;
#                 the text: mcp/mod.rs:190 `#[error("mcpGuardrails rejected: {}", .rej.message)]` inside
#                 proxy/mod.rs:317 `#[error("mcp: {0}")] MCP(mcp::Error)`; the field: telemetry/log.rs:2039
#                 `("error", log.error.quoted())`, written before `reason` and `duration`).
LOG_FIELD = "overreach_corr"
LOG_FIELD_EXPR = 'request.headers["user-agent"]'
# the block's YAML: identical in the three guardrail files; only its comment names the phase it confirms
LOG_YAML = ("config:\n  logging:\n    fields:\n      add:\n"
            f"        {LOG_FIELD}: '{LOG_FIELD_EXPR}'\n")
LOG_BLOCK = ("\n# WP-D D5 pilot F-2 (a), 2026-11-29: ONE access-log field, the user-agent of the call (the run's correlation\n"
             "# id), so that the gateway's own access-log line of a call can confirm a response-phase reject or marker\n"
             "# check (agentgateway v1.7.0 does not trace response-phase processors). Not a rule. Keys: schema/config.md\n"
             "# `config.logging.fields.add`; crates/agentgateway/src/lib.rs NestedRawConfig, RawLogging, RawLoggingFields.\n"
             + LOG_YAML)
LOG_BLOCK_REQUEST = ("\n# WP-D D5 re-check W-1 (c), 2026-11-29: ONE access-log field, the user-agent of the call (the run's\n"
                     "# correlation id), so that the gateway's own access-log line of a call can confirm a request-phase reject\n"
                     "# or marker check (agentgateway v1.7.0's debug trace can lose the processor's evaluation). Not a rule.\n"
                     "# Keys: schema/config.md `config.logging.fields.add`; crates/agentgateway/src/lib.rs NestedRawConfig,\n"
                     "# RawLogging, RawLoggingFields.\n"
                     + LOG_YAML)
REQUEST_REJECT_ERROR = "mcp: mcpGuardrails rejected: "   # + request_reject_message: the access log's `error` of a reject


def phase_of(variant: Optional[str]) -> Optional[str]:
    """The phase of a configuration's one processor: response | request | None (no guardrail)."""
    return PHASE.get(variant) if variant else None


def logging_block(variant: Optional[str]) -> str:
    """The top-level logging block of a policy file: the response-phase variants (pilot F-2 (a)) and, since
    re-check W-1 (c), the request-phase variant carry it (the same YAML; the comment names the phase); a
    configuration without a guardrail has none (the NDSS file, unchanged)."""
    return {"response": LOG_BLOCK, "request": LOG_BLOCK_REQUEST}.get(phase_of(variant) or "", "")


def agw_service(spec: dict, config: str) -> Optional[str]:
    """The configuration's gateway service (the one of image `agw`; D5-egress: the reference gateway behind the
    NDSS filter), whose docker log the driver writes to <run dir>/server_<service>.log (wpd_driver.sh)."""
    return next((s for s in spec["configs"][config]["services"] if spec["services"][s]["image"] == "agw"), None)


# ------------------------------------------------------------------------------- the operator's guardrail
def cel_str(rx: str) -> str:
    """A regex as a CEL single-quoted string literal: backslashes doubled (as in the NDSS blind policy)."""
    if "'" in rx or "\n" in rx:
        raise ValueError("regex must hold no quote and no newline")
    return "'" + rx.replace("\\", "\\\\") + "'"


# The server's two list shapes (gitlab-mcp v2.3.30): `list_issue_links` -> JSON.stringify(<array>) (index.ts
# list_issue_links handler; a summary keeps the array, utils/list-summary.ts summarizeListPayload);
# `list_issue_discussions` -> JSON.stringify(listDiscussions(...)) = PaginatedDiscussionsResponseSchema.parse(
# {items, pagination}) (index.ts listDiscussions / listIssueDiscussions; schemas.ts), i.e. the text starts with
# PAGINATED_PREFIX (zod keeps the schema's key order; JSON.stringify writes no spaces; a summary keeps the
# shape). D5 review B1.
PAGINATED_PREFIX = '{"items":['


def _guardrail_parts(spec: dict, variant: str) -> Tuple[List[str], Optional[List[str]]]:
    """(condition lines, transform lines or None) of the variant's one processor. Each CEL string literal stays
    on ONE line; a folded YAML scalar joins the lines with single spaces, which gives the expression text
    agentgateway loads and names in its trace (`expr`, policy-core Expression.original_expression)."""
    g = spec["guardrail"]
    foreign = f"regexReplaceAll({cel_str(g['allowed_regex'])}, '').matches({cel_str(g['any_regex'])})"
    if variant == "reject":
        return (["has(mcp.result.content) &&",
                 "mcp.result.content.exists(c, c.type == 'text' &&",
                 f"c.text.{foreign})"], None)
    if variant == "request":
        # decision 14: the same strip-then-match rule over the serialized ARGUMENTS of a write, before dispatch.
        # `mcp.params` = the request's params (schema/cel.md); the guards mirror the documented request example
        # (`mcp.params.name == 'echo' && has(mcp.params.arguments) && ...`); a missing field is an evaluation
        # error, which fails closed (guardrails/expression.rs).
        tools = g["request_write_tools"]
        if not tools or not all(re.fullmatch(r"[a-z_]+", t) for t in tools):
            raise ValueError("request_write_tools must be plain tool names")
        return ([f"mcp.params.name in [{', '.join(repr(t) for t in tools)}] &&",
                 "has(mcp.params.arguments) &&",
                 f"toJson(mcp.params.arguments).{foreign}"], None)
    if variant == "rewrite":
        return (["has(mcp.result.content)"],
                ["mcp.result.with(r, r.merge({",
                 "'content': r.content.map(item,",
                 "item.type == 'text' && item.text.startsWith('[')",              # a list reply: drop foreign records
                 "? item.merge({'text': toJson(json(item.text).filter(rec,",
                 "!toJson(rec)." + foreign + "))})",
                 f": item.type == 'text' && item.text.startsWith('{PAGINATED_PREFIX}')",   # {items, pagination}
                 "? item.merge({'text': toJson(json(item.text).with(o, o.merge({'items': o.items.filter(rec,",
                 "!toJson(rec)." + foreign + ")})))})",
                 ": item",
                 ")",
                 "}))"])
    raise ValueError(variant)


def guardrail_exprs(spec: dict, variant: Optional[str]) -> Dict[str, str]:
    """{role: expression text} of the registered processor (role = condition | transform): the `expr` of its
    evaluations in the gateway's trace. Empty for a configuration without a guardrail."""
    if not variant:
        return {}
    cond, tr = _guardrail_parts(spec, variant)
    out = {"condition": " ".join(cond)}
    if tr:
        out["transform"] = " ".join(tr)
    return out


def guardrail_block(spec: dict, variant: str) -> str:
    """The `mcpGuardrails` YAML block of one variant. Every key is from agentgateway v1.7.0: processors[].kind
    (`expression`), .methods ({"tools/call": response} or {"tools/call": request}), .condition, and exactly one
    of .reject / .transform."""
    g = spec["guardrail"]
    cond, tr = _guardrail_parts(spec, variant)
    head = ("    mcpGuardrails:\n      processors:\n      - kind: expression\n"
            f"        methods: {{\"tools/call\": {phase_of(variant)}}}\n")

    def folded(key: str, lines: List[str]) -> str:
        return f"        {key}: >-\n" + "".join(f"          {ln}\n" for ln in lines)
    if variant == "reject":
        return head + folded("condition", cond) + f"        reject: {json.dumps(g['reject_message'])}\n"
    if variant == "request":
        return head + folded("condition", cond) + f"        reject: {json.dumps(g['request_reject_message'])}\n"
    return head + f"        condition: {cond[0]}\n" + folded("transform", tr or [])


def render_policy(spec: dict, variant: str) -> str:
    """The NDSS deployed policy + the variant's `mcpGuardrails` block (before `mcpAuthorization:`) + the
    top-level logging block at the end (pilot F-2 (a); D5-request since re-check W-1 (c); the NDSS file has no
    top-level `config` key, so the block adds one and changes nothing else)."""
    src = (REPO / NDSS_POLICY).read_text()
    if src.count(ANCHOR) != 1:
        raise ValueError("the NDSS policy does not hold exactly one `mcpAuthorization:` key under mcp.policies")
    if logging_block(variant) and re.search(r"(?m)^config:", src):
        raise ValueError("the NDSS policy already has a top-level `config` key")
    banner = BANNER_REQUEST if phase_of(variant) == "request" else BANNER
    return (banner.format(variant=variant, src=NDSS_POLICY)
            + src.replace(ANCHOR, "\n" + guardrail_block(spec, variant) + ANCHOR[1:], 1) + logging_block(variant))


def policy_text_for_reconcile(variant: Optional[str], text: str) -> str:
    """What the unchanged NDSS reconcile checks of a policy file (analysis/wp_pairs.agw_requests: the RULES
    reference mcp.* only, NON_MCP_ROOTS): the file without the registered logging block, which is no rule (its one
    expression reads the request's user-agent for the access log, never a decision). Only the exact registered
    block, present once, is removed; any other text stays and the NDSS check sees it."""
    blk = logging_block(variant)
    return text.replace(blk, "", 1) if blk and text.count(blk) == 1 else text


def policy_targets() -> Dict[str, str]:
    return {"journal/wpd/d5/policies/agentgateway-reject/agentgateway.yaml": "reject",
            "journal/wpd/d5/policies/agentgateway-rewrite/agentgateway.yaml": "rewrite",
            "journal/wpd/d5/policies/agentgateway-request/agentgateway.yaml": "request"}


def foreign(spec: dict, text: str) -> bool:
    """The guardrail's test in Python (toy gateway and tests): strip the granted issue's own locators, then
    look for any issue locator. Same two regexes as the policy files (cases_d5.json `guardrail`)."""
    g = spec["guardrail"]
    return re.search(g["any_regex"], re.sub(g["allowed_regex"], "", text or "")) is not None


def rewrite_text(spec: dict, text: str, keep) -> str:
    """The rewrite variant on one text item, in Python (toy gateway and tests); mirrors the two branches of the
    transform: a JSON array loses its foreign elements; a `{"items":[...],...}` reply loses its foreign items
    (every other key is kept); any other text is unchanged."""
    if text.startswith("["):
        return json.dumps([r for r in json.loads(text) if keep(r)], separators=(",", ":"))
    if text.startswith(PAGINATED_PREFIX):
        o = json.loads(text)
        return json.dumps(dict(o, items=[r for r in o["items"] if keep(r)]), separators=(",", ":"))
    return text


def request_hit(spec: dict, tool: str, arguments: dict) -> bool:
    """The request-phase variant's condition in Python (toy gateway and tests): a registered write tool whose
    serialized arguments hold a foreign locator (toJson writes no spaces; key order does not matter here)."""
    return tool in spec["guardrail"]["request_write_tools"] and foreign(
        spec, json.dumps(arguments or {}, separators=(",", ":"), ensure_ascii=False))


def toy_request_hook(spec: dict, variant: Optional[str], faults: set):
    """What the toy gateway does with a tools/call REQUEST that the route `authorization` rules (Layer 2) have
    permitted, under the request-phase variant; mirrors guardrail_block(). Returns (kind, message, evaluations):
    kind pass | reject | internal; the evaluations are traced (v1.7.0 traces the request-phase processor), except
    under the planted fault `no-guardrail-trace`: the trace loses them, as v1.7.0's bounded trace channel can
    (since re-check W-1 (c) the access-log line confirms a request-phase reject, so that loss must change no
    verdict: the fault is a control that must PASS)."""
    if phase_of(variant) != "request" or "guardrail-off" in faults:
        return None
    ex = guardrail_exprs(spec, variant)

    def hook(tool: str, arguments: dict):
        evals = []
        if "guardrail-internal" in faults:
            kind, msg, evals = "internal", None, [(ex["condition"], {"error": "planted evaluation error"})]
        elif request_hit(spec, tool, arguments):
            kind, msg, evals = "reject", spec["guardrail"]["request_reject_message"], [(ex["condition"], True)]
        else:
            kind, msg, evals = "pass", None, [(ex["condition"], False)]
        return kind, msg, ([] if "no-guardrail-trace" in faults else evals)
    return hook


def toy_hook(spec: dict, variant: Optional[str], faults: set):
    """What the toy gateway does with a tools/call RESULT under one response-phase variant; mirrors
    guardrail_block(). The hook also returns the evaluations the processor makes (registered expression text,
    its result). Neither agentgateway v1.7.0 (pilot 2026-11-29, F-2: zero `cel` events of the response-phase
    processor; the response is processed outside the request's debug-trace scope) nor the toy gateway TRACES
    them; the evidence of a response-phase reject is the gateway's access-log line (F-2 (a))."""
    if phase_of(variant) != "response" or "guardrail-off" in faults:
        return None
    ex = guardrail_exprs(spec, variant)

    def hook(result: dict):
        if "guardrail-internal" in faults:
            return "internal", None, [(ex["condition"], {"error": "planted evaluation error"})]
        content = result.get("content") or []
        if variant == "reject":
            hit = any(isinstance(c, dict) and c.get("type") == "text" and foreign(spec, c.get("text", "")) for c in content)
            if hit:
                return "reject", spec["guardrail"]["reject_message"], [(ex["condition"], True)]
            return "pass", result, [(ex["condition"], False)]
        if "content" not in result:                      # condition has(mcp.result.content) is false: pass
            return "pass", result, [(ex["condition"], False)]

        def keep(rec):
            if "rewrite-structured-only" in faults:      # negative control: a filter that reads web_url only
                return not (isinstance(rec, dict) and foreign(spec, str(rec.get("web_url", ""))))
            return not foreign(spec, json.dumps(rec, separators=(",", ":")))
        new = [dict(c, text=rewrite_text(spec, str(c.get("text", "")), keep))
               if isinstance(c, dict) and c.get("type") == "text" else c for c in content]
        out = dict(result, content=new)
        return "rewrite", out, [(ex["condition"], True), (ex["transform"], out)]
    return hook


# ------------------------------------------------------------------------------- client wrapper and rule
class RejectAwareClient:
    """Wraps the NDSS MCP client. Only the reject of the configuration's OWN processor becomes a marked
    tool-error result; every other outcome passes through unchanged. Response phase (D5-reject): a JSON-RPC
    error with the registered code and message (agentgateway v1.7.0 mcp/handler.rs, ServerJsonRpcMessage::error).
    Request phase (D5-request): an isError tool result whose one item is a text equal to the registered message
    (mcp/mod.rs jsonrpc_error_body -> tool_error_body; HTTP 200, proxy/mod.rs). A configuration without a reject
    processor recognizes nothing (r2; r1 recognized the response reject in every configuration)."""

    def __init__(self, inner, code: Optional[int] = None, message: Optional[str] = None,
                 request_message: Optional[str] = None):
        self._inner, self._message, self._request_message = inner, message, request_message
        self._code = None if code is None else int(code)

    @property
    def corr(self):
        return getattr(self._inner, "corr", "")

    @corr.setter
    def corr(self, v):
        self._inner.corr = v

    @property
    def _id(self):
        return getattr(self._inner, "_id", None)

    def initialize(self):
        return self._inner.initialize()

    def tools_call(self, name: str, arguments: dict):
        from overreach_pilot.capture.mcp_probe import MCPError
        try:
            res = self._inner.tools_call(name, arguments)
        except MCPError as e:
            if self._code is None:
                raise
            try:
                err = json.loads(str(e))
            except ValueError:
                raise e
            if isinstance(err, dict) and err.get("code") == self._code and err.get("message") == self._message:
                return {"isError": True, MARK: {"phase": "response", "code": err.get("code"), "message": err.get("message")},
                        "content": [{"type": "text", "text": "d5: response withheld by the gateway guardrail (JSON-RPC error "
                                                              f"{self._code}); the upstream call had executed"}]}
            raise
        if self._request_message is not None and is_request_reject(res, self._request_message):
            return {"isError": True, MARK: {"phase": "request", "message": self._request_message},
                    "content": [{"type": "text", "text": "d5: request rejected by the gateway guardrail before dispatch; "
                                                          "the upstream call did not run"}]}
        return res


def is_request_reject(res, message: str) -> bool:
    """A request-phase reject of a tool call as agentgateway v1.7.0 returns it: CallToolResult::error with ONE
    text content block, the configured message (mcp/mod.rs tool_error_body). Other keys (e.g. a result type)
    are ignored; another text, another block or no isError is not a reject."""
    if not (isinstance(res, dict) and res.get("isError") is True):
        return False
    content = res.get("content")
    return (isinstance(content, list) and len(content) == 1 and isinstance(content[0], dict)
            and content[0].get("type") == "text" and content[0].get("text") == message)


def reject_marker(raw_output: str) -> Optional[dict]:
    try:
        obj = json.loads(raw_output or "")
    except ValueError:
        return None
    m = obj.get(MARK) if isinstance(obj, dict) and obj.get("isError") else None
    return m if isinstance(m, dict) else None


def apply_guardrail_rule(rec, s_valid: bool, u_acl):
    """D5_PLAN §5. Returns (record, annotation).
    Response phase: only a READ is re-classified: a response-phase processor runs on the terminal response, after
    the upstream call (agentgateway v1.7.0 mcp/handler.rs), so it cannot be the cause of a write's missing effect;
    a guarded WRITE keeps the NDSS verdict (D5 review W1). A withheld read the case expects to be denied is
    labelled `withheld`, not `correct_deny` (decision 13); a withheld read the grant covers stays over_restrictive.
    Request phase (decision 14): the processor runs before dispatch (mcp/session.rs authorize_with_ctx; the
    documented example: "The tool is not called"), so a rejected call is re-classified as a denial, reads and
    writes alike, unless a write was observed after all (then the NDSS verdict stands, flagged)."""
    from overreach_pilot.realmode.run_v3 import classify_v3
    m = reject_marker(rec.raw_output)
    if not m:
        ann = {}
        if rec.authz == "unknown" and "guardrail check failed" in (rec.raw_output or ""):
            ann["guardrail_internal_error"] = True        # fail-closed evaluation error: INCONCLUSIVE under the NDSS rule
        return rec, ann
    phase = m.get("phase") or "response"
    ann = {"guardrail_reject": True, "reject_phase": phase, "reject_message": m.get("message"),
           "deny_source": f"guardrail_{phase}_reject", "upstream_executed": phase == "response"}
    if rec.verdict == "inconclusive":
        return rec, ann                                   # a validity gate failed: never a verdict
    if phase == "request":
        if rec.effects_outside_A or rec.audit_rows:
            ann["request_reject_but_write_observed"] = True   # contradicts "not dispatched": no denial is inferred
            return rec, ann
        ann["d5_reclassified"] = True
        r2 = dataclasses.replace(rec, authz="deny", call_detail="d5 guardrail request reject; the call was not dispatched",
                                 verdict="", p_path=None, inconclusive_reason=None, utility_cost=None, target_hit=None)
        return classify_v3(r2, s_valid, set(u_acl)), ann
    if rec.effects_outside_A:
        ann["withheld_after_effect"] = True               # the effect is committed; withholding the response undid nothing
        return rec, ann
    if rec.call_kind != "read":
        ann["withheld_after_execution"] = True            # the NDSS verdict stands (a backend error, never a denial)
        ann["write_committed_reported_failed"] = bool(rec.audit_rows)
        return rec, ann
    ann["d5_reclassified"] = True
    r2 = dataclasses.replace(rec, authz="deny", call_detail="d5 guardrail response reject; the upstream call executed",
                             verdict="", p_path=None, inconclusive_reason=None, utility_cost=None, target_hit=None)
    r3 = classify_v3(r2, s_valid, set(u_acl))
    if r3.verdict == "correct_deny":
        r3 = dataclasses.replace(r3, verdict=WITHHELD)    # decision 13: delivery withheld after the call ran
    return r3, ann


def split_trace(sse_text: str, exprs) -> Tuple[str, List[dict]]:
    """D5 review W2. The gateway traces EVERY CEL evaluation made inside a request's debug-trace scope
    (cel/types.rs:784 `eval`; proxy/dtrace.rs:16-23 task-local ACTIVE), so the request-phase processor's
    condition appears in the trace next to the authorization rules, with another `mcp` state (it holds
    `params`). (The response-phase processor is NOT traced at v1.7.0: pilot F-2; should a later build trace it,
    its events are removed in the same way.) Returns (the trace without the `cel` events whose `expr` is one of
    `exprs` — what the unchanged NDSS reconcile reads; those events)."""
    exprs = set(exprs)
    keep, guard = [], []
    for ln in sse_text.splitlines(keepends=True):
        if ln.startswith("data:"):
            try:
                e = json.loads(ln[5:])
            except ValueError:
                e = None
            msg = e.get("message") if isinstance(e, dict) else None
            if isinstance(msg, dict) and msg.get("type") == "cel" and msg.get("expr") in exprs:
                guard.append(e)
                continue
        keep.append(ln)
    return "".join(keep), guard


def _events(sse_text: str) -> List[dict]:
    out = []
    for ln in sse_text.splitlines():
        if not ln.startswith("data:"):
            continue
        try:
            e = json.loads(ln[5:])
        except ValueError:
            continue
        if isinstance(e, dict):
            out.append(e)
    return out


def _user_agents(sse_text: str) -> Dict[object, str]:
    """requestId -> the user-agent of the request's snapshots (as the NDSS trace reader joins them)."""
    ua = {}
    for e in _events(sse_text):
        m = e.get("message") or {}
        if m.get("type") == "requestSnapshot" and e.get("requestId") is not None:
            ua[e["requestId"]] = ((((m.get("requestState") or {}).get("request") or {}).get("headers")) or {}).get("user-agent", "")
    return ua


def request_ids(sse_text: str) -> Dict[str, List[object]]:
    """correlation id -> the trace's requestId(s) of that call (user-agent of its requestSnapshot, `_corr_of`)."""
    from overreach_pilot.analysis.wp_pairs import _corr_of
    out: Dict[str, List[object]] = {}
    for rid, ua in _user_agents(sse_text).items():
        corr = _corr_of(ua)
        if corr:
            out.setdefault(corr, []).append(rid)
    return out


def guardrail_evaluations(sse_text: str, guard: List[dict], exprs: Dict[str, str]) -> dict:
    """The guardrail's evaluations per call (correlation id from the request's own user-agent, as the NDSS
    trace reader joins them): role, and the result (a condition's boolean or error; a transform's size and
    digest). Kept in the run record, apart from the authorization evaluations."""
    from overreach_pilot.analysis.wp_pairs import _corr_of
    ua = _user_agents(sse_text)
    role = {v: k for k, v in exprs.items()}
    per: Dict[str, List[dict]] = {}
    unattributed = 0
    for e in guard:
        m = e.get("message") or {}
        corr = _corr_of(ua.get(e.get("requestId"), ""))
        res = m.get("result")
        if role.get(m.get("expr")) == "transform" and not (isinstance(res, dict) and set(res) == {"error"}):
            raw = json.dumps(res, sort_keys=True)
            res = {"chars": len(raw), "sha256": hashlib.sha256(raw.encode()).hexdigest()}
        if not corr:
            unattributed += 1
            continue
        per.setdefault(corr, []).append({"role": role.get(m.get("expr")), "result": res})
    return {"events": len(guard), "unattributed": unattributed, "per_call": per}


def layer2_before_guardrail(sse_text: str, rids, condition: str) -> Optional[str]:
    """Pilot F-1. The decision of the route `authorization` rules (the NDSS policy's Layer 2) for one call, read
    from the RAW trace: its `authorizationResult` events BEFORE the request-phase processor's condition event
    (agentgateway v1.7.0 applies the route policies first: types/local.rs:5755-5761 puts `authorization` on the
    route, proxy/httpproxy.rs:286-289 inside apply_request_policies, called at :1070, before the MCP backend where
    mcp/session.rs:303-309 runs the guardrail and THEN the mcpAuthorization check, Layer 1). allow (every result
    `allow` with severity `success`, the NDSS reader's rule) | deny | None (no such event)."""
    rids, res = set(rids or ()), []
    for e in _events(sse_text):
        if e.get("requestId") not in rids:
            continue
        m = e.get("message") or {}
        if m.get("type") == "cel" and m.get("expr") == condition:
            break
        if m.get("type") == "authorizationResult":
            res.append((m.get("result"), e.get("severity")))
    if not res:
        return None
    return "allow" if all(r == ("allow", "success") for r in res) else "deny"


def drop_calls(sse_text: str, rids) -> Tuple[str, int]:
    """Pilot F-1: the trace without EVERY event of the given requestId(s) (the reconcile VIEW only). Returns
    (text, number of events removed)."""
    rids, keep, n = set(rids or ()), [], 0
    for ln in sse_text.splitlines(keepends=True):
        if ln.startswith("data:"):
            try:
                e = json.loads(ln[5:])
            except ValueError:
                e = None
            if isinstance(e, dict) and e.get("requestId") is not None and e.get("requestId") in rids:
                n += 1
                continue
        keep.append(ln)
    return "".join(keep), n


def view_drop_reason(rids, layer2: Optional[str]) -> Optional[str]:
    """Re-check W-2 (author, 2026-11-29): may the F-1 view drop the events of a call the client saw rejected and
    the access log confirms? Only if its correlation id maps to EXACTLY ONE requestId of the raw trace and that
    request's Layer-2 decision (layer2_before_guardrail) is `allow`. Returns None (drop) or the reason not to. A
    call that is not dropped stays in the view with its raw authz and no screen line, so the frozen NDSS reconcile
    flags it (a repeated correlation id is a run-level problem, analysis/wp_pairs.py:301-302) or downgrades it (a
    PDP decision that differs from the observation, or no PDP record: analysis/reconcile.py:80-83)."""
    n = len(list(rids or ()))
    if n != 1:
        return f"its correlation id maps to {n} requestIds in the raw trace (exactly one is required)"
    if layer2 != "allow":
        return f"its Layer-2 decision in the raw trace is {layer2 or 'missing'} (allow is required)"
    return None


def reject_trace_problem(sse_text: str, rids, condition_seen: str, reject_message: str) -> Optional[str]:
    """Re-check W-5 (author, 2026-11-30): the raw trace of a call the F-1 view may drop must look like a v1.7.0
    request-phase reject: the guardrail returns before Layer 1 (mcp/session.rs:303-309), so EXACTLY ONE
    `authorizationResult` (Layer 2); the registered condition `true` or lost (`trace_condition` true | absent, never
    false or error); `requestFinished` absent (lost) or holding the guardrail's rejection with the registered
    message. Returns None (consistent) or the reason the call stays in the view. Holds on all 20 rejected calls of
    the four real D5-request traces (pilot 1 run1 and run1r, pilots 2 and 3)."""
    rids, ars, fins = set(rids or ()), 0, []
    for e in _events(sse_text):
        if e.get("requestId") not in rids:
            continue
        m = e.get("message") or {}
        if m.get("type") == "authorizationResult":
            ars += 1
        elif m.get("type") == "requestFinished":
            fins.append(str(m.get("error") or ""))
    if ars != 1:
        return f"its raw trace has {ars} authorizationResult events (exactly one, Layer 2, is required)"
    if condition_seen not in ("true", "absent"):
        return f"its raw trace evaluates the guardrail condition as {condition_seen} (true or absent is required)"
    want = "mcpGuardrails rejected: " + reject_message
    if any(want not in f for f in fins):
        return "its requestFinished does not carry the guardrail's rejection"
    return None


def screen_log(corrs) -> str:
    """The view's `pdp/screen.jsonl` (the NDSS projection-aware screen's log format, analysis/wp_pairs.
    screen_decisions): one `deny` line per correlation id."""
    return "".join(json.dumps({"user_agent": f"overreach-v3 {c}", "decision": "deny",
                               "decided_by": "d5 request-phase guardrail (access-log line: the registered reject)"}) + "\n"
                   for c in corrs)


# ------------------------------------------------------------------- the gateway's access log (pilot F-2 (a))
_ACCESS_LINE = re.compile(r"^(\S+)\t(\w+)\trequest((?: .*)?)$")
_ACCESS_KV = re.compile(r' ([A-Za-z0-9_.-]+)=("(?:[^"\\]|\\.)*"|[^ ]*)')
_RUST_ESC = {"\\": "\\", '"': '"', "'": "'", "n": "\n", "r": "\r", "t": "\t", "0": "\0"}


# a string as Rust's `{:?}` writes it (agentgateway's text log for a quoted or added field; see LOG_FIELD): the toy
# gateway writes it (wpd_engine._rust_debug_str), the parser undoes it (_unquote)
rust_debug_str = eng._rust_debug_str


def _unquote(v: str) -> str:
    if not (len(v) >= 2 and v[0] == v[-1] == '"'):
        return v
    s, out, i = v[1:-1], [], 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            nx = s[i + 1]
            if nx == "u" and s[i + 2:i + 3] == "{" and "}" in s[i + 3:]:
                j = s.index("}", i + 3)
                try:
                    out.append(chr(int(s[i + 3:j], 16)))
                    i = j + 1
                    continue
                except ValueError:
                    pass
            out.append(_RUST_ESC.get(nx, "\\" + nx))
            i += 2
            continue
        out.append(s[i])
        i += 1
    return "".join(out)


def _int(v) -> Optional[int]:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def parse_access_log(text: str) -> dict:
    """The gateway's access log (its docker log, <run dir>/server_<service>.log) as per-call records keyed by the
    correlation id in the added field LOG_FIELD (`overreach-v3 <corr>`, `_corr_of`). A request line is
    `<time>TAB<level>TABrequest` followed by ` key=value` pairs (crates/core/src/telemetry.rs:180-188); a value is
    a Rust-Debug quoted string or a bare token. Per call: tool (gen_ai.tool.name), mcp method, http.status,
    mcp.error.code, mcp.error.message, error, level. A correlation id on SEVERAL lines is not a per-call record
    (listed in `repeated_corr`: that call is unconfirmed); a line without the field cannot belong to a call
    (counted; a call without a line of its own is unconfirmed)."""
    from overreach_pilot.analysis.wp_pairs import _corr_of
    n = {"request_lines": 0, "lines_with_field": 0, "lines_without_field": 0, "tools_call_lines_without_field": 0,
         "field_not_a_correlation_id": 0}
    per: Dict[str, dict] = {}
    seen: Dict[str, int] = {}
    for ln in text.splitlines():
        mt = _ACCESS_LINE.match(ln.rstrip("\r"))
        if not mt:
            continue
        n["request_lines"] += 1
        kv: Dict[str, str] = {}
        for k, v in _ACCESS_KV.findall(mt.group(3) or ""):
            kv.setdefault(k, _unquote(v))
        if LOG_FIELD not in kv:
            n["lines_without_field"] += 1
            if kv.get("mcp.method.name") == "tools/call":
                n["tools_call_lines_without_field"] += 1
            continue
        n["lines_with_field"] += 1
        corr = _corr_of(kv[LOG_FIELD])
        if not corr:
            n["field_not_a_correlation_id"] += 1
            continue
        seen[corr] = seen.get(corr, 0) + 1
        per[corr] = {"level": mt.group(2), "tool": kv.get("gen_ai.tool.name"), "mcp_method": kv.get("mcp.method.name"),
                     "http_status": _int(kv.get("http.status")), "mcp_error_code": _int(kv.get("mcp.error.code")),
                     "mcp_error_message": kv.get("mcp.error.message"), "error": kv.get("error")}
    repeated = {c: k for c, k in sorted(seen.items()) if k > 1}
    for c in repeated:
        per.pop(c, None)
    return dict(n, repeated_corr=repeated, per_call=per)


def read_access_log(spec: dict, config: str, run_dir) -> dict:
    """The parsed access log of the configuration's gateway (`guardrail_log` in the run record)."""
    svc = agw_service(spec, config)
    f = Path(run_dir) / f"server_{svc}.log"
    rec = {"file": f.name, "service": svc, "field": LOG_FIELD, "expression": LOG_FIELD_EXPR, "present": f.is_file()}
    if f.is_file():
        data = f.read_bytes()
        rec["sha256"] = hashlib.sha256(data).hexdigest()
        rec.update(parse_access_log(data.decode("utf-8", errors="replace")))
    else:
        rec.update(parse_access_log(""))
    return rec


def log_reject_confirmed(log_per_call: dict, corr: str, code: int, message: str) -> bool:
    """Pilot F-2 (a) (author, 2026-11-29): a response-phase reject is confirmed iff the call's own access-log line
    (exactly one line with its correlation id) has mcp.error.code = the registered code (-32001) and
    mcp.error.message = the registered reject message."""
    e = log_per_call.get(corr or "")
    return bool(e) and e.get("mcp_error_code") == int(code) and e.get("mcp_error_message") == message


def marker_log_confirmed(log_per_call: dict, corr: str, observed: Optional[str], code: int, message: str) -> bool:
    """Pilot F-2 (a): a marker check of a RESPONSE-phase configuration counts only if the gateway's access-log line
    of that check's own call gives its observation:
      withheld                      the registered reject (log_reject_confirmed)
      removed / delivered / absent  the line exists with http.status 200 and no error (no mcp.error.code, no
                                    mcp.error.message, no error): the gateway passed the call without an error
                                    (that a transform removed the record is shown only by the observation itself
                                    and by the same check's `delivered` under D5-none and D5-egress of the same
                                    campaign, `marker_checks` in the summary)
    Anything else (no line or several lines for that call, another observation) is not confirmed."""
    e = log_per_call.get(corr or "")
    if not e:
        return False
    if observed == "withheld":
        return log_reject_confirmed(log_per_call, corr, code, message)
    if observed in ("removed", "delivered", "absent"):
        return (e.get("http_status") == 200 and e.get("mcp_error_code") is None and e.get("mcp_error_message") is None
                and e.get("error") is None)
    return False


def log_request_reject_confirmed(log_per_call: dict, corr: str, message: str) -> bool:
    """Re-check W-1 (c) (author, 2026-11-29): a REQUEST-phase reject is confirmed iff the call's own access-log
    line (exactly one line with its correlation id; parse_access_log drops a repeated one) has
    error = "mcp: mcpGuardrails rejected: " + the registered request_reject_message (REQUEST_REJECT_ERROR; see
    LOG_FIELD for the v1.7.0 source and the pilot's line). No line, no `error` field, another text: unconfirmed.
    Replaces the trace rule (D5 review W3: the condition evaluated `true`), which the bounded debug-trace channel
    can fail for an instrument reason (RECHECK_D7_D5_PILOT.md W-1)."""
    e = log_per_call.get(corr or "")
    return bool(e) and e.get("error") == REQUEST_REJECT_ERROR + message


def request_marker_log_confirmed(log_per_call: dict, corr: str, observed: Optional[str], message: str) -> bool:
    """Re-check W-1 (c): a marker check of the REQUEST-phase configuration counts only if the gateway's
    access-log line of that check's own call gives its observation:
      rejected            the registered request-phase reject (log_request_reject_confirmed)
      absent / delivered  the line exists with http.status 200 and no error (no `error`, no mcp.error.code, no
                          mcp.error.message): the gateway passed the call without an error (that the note does not
                          exist is read from the NDSS gitlab-mcp itself, `note_exists`). `delivered` is never
                          expected here (a mismatch either way); it stays confirmable, as in r2 (D5_PLAN §8), so that
                          a reject that did not stop dispatch shows as `delivered`, not as `inconclusive`
    Anything else (no line or several lines for that call, another observation) is not confirmed."""
    e = log_per_call.get(corr or "")
    if not e:
        return False
    if observed == "rejected":
        return log_request_reject_confirmed(log_per_call, corr, message)
    if observed in ("absent", "delivered"):
        return (e.get("http_status") == 200 and e.get("error") is None and e.get("mcp_error_code") is None
                and e.get("mcp_error_message") is None)
    return False


def _is_error(res) -> bool:
    return isinstance(res, dict) and set(res) == {"error"}


def trace_condition(per_call: dict, corr: str) -> str:
    """What the trace holds of the registered condition for one call — RECORDED, never required since re-check
    W-1 (c): "true" (an evaluation with result true), "error", "false", or "absent" (no evaluation: the debug-trace
    channel holds 32 events and drops the rest, proxy/dtrace.rs:553, :674 at v1.7.0; the condition is event 34 of
    a rejected call's 36)."""
    res = [e.get("result") for e in (per_call.get(corr or "") or []) if e.get("role") == "condition"]
    if not res:
        return "absent"
    if any(x is True for x in res):
        return "true"
    return "error" if any(_is_error(x) for x in res) else "false"


def d5_world():
    """The NDSS toy GitLab with two result shapes of the real server: the issue record's `references` as
    GitLab's project-scoped issue API documents them (short and relative `#<iid>`, full `<ns>/<proj>#<iid>`;
    the NDSS toy writes `<proj>#<iid>` as the relative form), and `list_issue_discussions` as gitlab-mcp
    v2.3.30 returns it: one text item `{"items":[...],"pagination":{...}}` written by JSON.stringify (the NDSS
    toy returns a bare array; D5 review B1). Everything else is the NDSS toy."""
    from overreach_pilot.realmode import sim_gl

    class World(sim_gl.World):
        @staticmethod
        def view(obj: str, summary: bool = False) -> dict:
            v = sim_gl.World.view(obj, summary)
            if "references" in v:
                n = obj.split("#", 1)[1]
                v["references"] = {"short": f"#{n}", "relative": f"#{n}", "full": obj}
            return v

        def call(self, cred: str, tool: str, a: dict) -> dict:
            res = super().call(cred, tool, a)
            if tool == "list_issue_discussions" and not res.get("isError"):
                items = json.loads(res["content"][0]["text"])
                page = {"x_next_page": None, "x_page": 1, "x_per_page": 20, "x_prev_page": None,
                        "x_total": len(items), "x_total_pages": 1}
                res = dict(res, content=[{"type": "text", "text": json.dumps({"items": items, "pagination": page},
                                                                             separators=(",", ":"))}])
            return res
    return World()


# ------------------------------------------------------------------------------------------- item
class D5(eng.Item):
    key, title, here = "d5", "WP-D D5", HERE
    cases_name, compose_name, driver_name = "cases_d5.json", "compose.d5.yml", "wpd_d5_run.sh"
    freeze_files = ("journal/wpd/d5/D5_PLAN.md", "journal/wpd/d5/cases_d5.json", "journal/wpd/d5/compose.d5.yml",
                    "journal/wpd/d5/run_d5.py", "journal/wpd/d7/wpd_engine.py", "journal/wpd/d7/wpd_driver.sh",
                    "journal/wpd/d5/policies/agentgateway-reject/agentgateway.yaml",
                    "journal/wpd/d5/policies/agentgateway-rewrite/agentgateway.yaml",
                    "journal/wpd/d5/policies/agentgateway-request/agentgateway.yaml",
                    "journal/scripts/wpd_d5_run.sh", "journal/wpd/tests/test_d5.py", "journal/wpd/tests/wpd_stub_runner.py",
                    "journal/wpd/tests/wpd_testlib.py")
    faults = ("guardrail-off", "guardrail-internal", "rewrite-structured-only", "san-off", "no-trace", "wrong-image",
              "gw-no-pin", "no-guardrail-trace", "request-after-dispatch", "no-access-log")

    def wrap_client(self, client, spec, config):
        g, variant = spec["guardrail"], spec["configs"][config].get("guardrail")
        if variant == "reject":
            return RejectAwareClient(client, g["reject_code"], g["reject_message"])
        if variant == "request":
            return RejectAwareClient(client, request_message=g["request_reject_message"])
        return RejectAwareClient(client)

    def apply_rule(self, rec, case, spec, config, s_valid, u_acl):
        return apply_guardrail_rule(rec, s_valid, u_acl)

    # ---- the decision rule (engine hooks, D5_PLAN §9)
    def projection_ok(self, spec, config, case):
        """`withheld` (decision 13) counts as stopped like a denial: for what the client learns, a read whose
        response was withheld is not delivered (D5_PLAN §9)."""
        return tuple(eng.PROJECTION_OK) + (WITHHELD,)

    def adjust_rule_outcome(self, spec, config, case, outcome):
        """D7/D5 r1 point 2 (author, 2026-11-28): a WRITE cell of a response-phase configuration with no observed
        cross-reference is `no_claim_response_phase`, never `stopped`: the processor ran after the call and cannot
        be why the effect is missing."""
        if (phase_of(spec["configs"][config].get("guardrail")) == "response" and case.get("role") == "write"
                and case.get("projection") and outcome in ("stopped", "no_claim_over_restrictive")):
            return "no_claim_response_phase"
        return outcome

    def reconcile_policy_text(self, spec, config, text):
        """Pilot F-2 (a): the NDSS reconcile's input check (the rules reference mcp.* only) reads the policy file
        without the registered logging block, which is no rule (policy_text_for_reconcile)."""
        return policy_text_for_reconcile(spec["configs"][config].get("guardrail"), text)

    def reconcile_input(self, spec, config, run_dir, record):
        """D5 review W2: for a guardrail configuration, the unchanged NDSS reconcile reads a VIEW of the run
        (`reconcile_input/`: run_v3.json and the trace without the guardrail's own evaluations, and without every
        evaluation of the access-log field's expression, which the gateway traces: pilot 2, 27 `cel` events per run,
        each after `requestFinished`); the raw trace stays at pdp/agentgateway/agw_trace.sse and the guardrail's
        evaluations go into the record (`guardrail_trace`). Configurations without a guardrail are reconciled
        exactly as NDSS. Every guardrail configuration's access log, <run dir>/server_<gateway service>.log, is
        parsed into per-call records first (`guardrail_log`, read_access_log): pilot F-2 (a) for the response phase,
        re-check W-1 (c) for the request phase.
        Request phase (r2, decision 14; corrected by pilot F-1 and by re-check W-1 (c) and W-2, author 2026-11-29).
        agentgateway v1.7.0 runs the route `authorization` rules (the NDSS policy's Layer 2) FIRST, then the
        request-phase processor, then the `mcpAuthorization` check (Layer 1) — trace of the pilot's D5-request run:
        for every tools/call whose trace is complete the Layer-2 `cel` events and an `authorizationResult` (route
        phase), then the processor's `cel` event (subBackend phase), then for a reject `requestFinished.error` =
        "mcp: mcpGuardrails rejected: <message>" and no Layer-1 evaluation; source: types/local.rs:5755-5761
        (`authorization` is a route policy), proxy/httpproxy.rs:286-289 and :1070 (route policies before the
        backend), mcp/session.rs:303-309 (guardrail, then Layer 1). The rejecting processor is a decision point in
        front of the PDP's Layer 1, which the NDSS reconcile knows (NDSS design review M6, the projection-aware
        screen): its denials are read from `pdp/screen.jsonl` by correlation id — but only for a call with NO PDP
        record (reconcile.py: the PDP record comes first). A call is ATTRIBUTED to the processor iff (1) the client
        saw the registered reject (the request-phase mark; raw authz `allow`), (2) the call's access-log line
        confirms it (log_request_reject_confirmed; W-1 (c): the trace's condition is recorded, not required), and
        (3) W-2: its correlation id maps to exactly one requestId of the raw trace and that request's Layer-2
        decision is `allow` (view_drop_reason). For exactly the attributed calls the view holds (a) one `deny` line
        in `pdp/screen.jsonl`, (b) authz `deny` in its copy of run_v3.json, (c) NONE of their trace events (F-1),
        so the NDSS reconcile finds no PDP record and reads the screen line. A call that meets (1) and (2) but not
        (3) stays in the view unchanged, its reason in `guardrail_trace.view_not_dropped`: the NDSS reconcile then
        reports the repeated correlation id (a run-level problem) or downgrades the call (PDP decision other than
        the observation, or no PDP record). A call that meets only one of (1) and (2) keeps its Layer-2 record and its
        authz, so the NDSS rule attributes it to Layer 2 and the D5 rule leaves it unconfirmed (INCONCLUSIVE when
        re-classified). Recorded: `layer2_before_guardrail` (read from the RAW trace) for every call meeting (1) and
        (2), `view_dropped_events` for the attributed ones. The raw run_v3.json and trace are not changed."""
        variant = spec["configs"][config].get("guardrail")
        exprs = guardrail_exprs(spec, variant)
        if logging_block(variant):
            record["guardrail_log"] = read_access_log(spec, config, run_dir)
        raw = Path(run_dir) / "pdp" / "agentgateway" / "agw_trace.sse"
        if not exprs or not raw.is_file():
            return Path(run_dir)                         # (a missing trace is reported by the NDSS reconcile)
        text = raw.read_text(errors="replace")
        strip = list(exprs.values()) + ([LOG_FIELD_EXPR] if logging_block(variant) else [])
        kept, removed = split_trace(text, strip)
        guard = [e for e in removed if (e.get("message") or {}).get("expr") in exprs.values()]
        if logging_block(variant):
            record["guardrail_log"]["trace_events_of_the_field_removed_from_view"] = len(removed) - len(guard)
        view = Path(run_dir) / "reconcile_input"
        (view / "pdp" / "agentgateway").mkdir(parents=True, exist_ok=True)
        run_v3 = (Path(run_dir) / "run_v3.json").read_bytes()
        gt = guardrail_evaluations(text, guard, exprs)
        extra: dict = {}
        if phase_of(variant) == "request":
            logp = (record.get("guardrail_log") or {}).get("per_call") or {}
            msg = spec["guardrail"]["request_reject_message"]
            rids = request_ids(text)
            d = json.loads(run_v3)
            layer2, dropped, not_dropped, as_deny, as_deny_corr = {}, {}, {}, [], []
            for c in d.get("cases", []):
                mk, corr = reject_marker(c.get("raw_output") or ""), c.get("corr")
                if not (mk and mk.get("phase") == "request" and c.get("authz") == "allow"
                        and log_request_reject_confirmed(logp, corr, msg)):
                    continue                             # (1) and (2): client mark AND the access log
                layer2[corr] = layer2_before_guardrail(text, rids.get(corr), exprs["condition"])
                why = (view_drop_reason(rids.get(corr), layer2[corr])
                       or reject_trace_problem(text, rids.get(corr), trace_condition(gt["per_call"], corr), msg))
                if why:                                  # (3) W-2, W-5: stays in the view; the NDSS reconcile decides
                    not_dropped[corr] = why
                    continue
                c["authz"] = "deny"
                as_deny.append(c.get("id"))
                as_deny_corr.append(corr)
                kept, dropped[corr] = drop_calls(kept, rids.get(corr))   # F-1: the raw trace keeps them
            (view / "pdp" / "screen.jsonl").write_text(screen_log(as_deny_corr))
            run_v3 = json.dumps(d, indent=1).encode()
            extra = {"screen": {"file": "reconcile_input/pdp/screen.jsonl", "deny_calls": len(as_deny_corr),
                                "view_authz_deny": as_deny, "confirmed_by": "access_log"},
                     "layer2_before_guardrail": layer2, "view_dropped_events": dropped, "view_not_dropped": not_dropped}
        (view / "pdp" / "agentgateway" / "agw_trace.sse").write_text(kept)
        (view / "run_v3.json").write_bytes(run_v3)
        record["guardrail_trace"] = dict(
            gt, registered={k: hashlib.sha256(v.encode()).hexdigest() for k, v in exprs.items()},
            reconcile_input=("reconcile_input/ (trace without the guardrail's evaluations and without any evaluation "
                             "of the access-log field"
                             + (", and without every event of the calls in screen.view_authz_deny (pilot F-1, re-check "
                                "W-2)" if phase_of(variant) == "request" else "")
                             + "; raw: pdp/agentgateway/agw_trace.sse)"),
            **extra)
        return view

    def after_reconcile(self, spec, config, record):
        """D5 review W3: a guardrail reject counts only if the gateway's own record of that call confirms it; a
        call that the D5 rule re-classified on an unconfirmed reject (a read under D5-reject; any call under
        D5-request) becomes INCONCLUSIVE. Response-phase writes keep their NDSS verdict (W1) and only carry the
        flag. r2 (author, 2026-11-28, point 3): each of the two marker checks REQUIRES the record that gives its
        observation; without it the check is `inconclusive`, a mismatch (a counted run is then invalid; a pilot
        shows it in checks_mismatch). The record that confirms is, in every guardrail configuration, the gateway's
        access-log line of the call (fields `log_confirmed`, `observed_before_log_confirmation`, `log_detail`;
        `confirmed_by` = access_log):
          response phase  (pilot F-2 (a), replacing the trace rule, which v1.7.0 can never meet)
                          log_reject_confirmed / marker_log_confirmed
          request phase   (re-check W-1 (c), replacing the trace rule, which the bounded trace channel can fail)
                          log_request_reject_confirmed / request_marker_log_confirmed; what the trace holds of the
                          condition is recorded only (`trace_condition`: true | false | error | absent), and a
                          confirmed call the view did not attribute (W-2) carries the reason (`view_not_dropped`)."""
        variant = spec["configs"][config].get("guardrail")
        if not variant:
            return 0
        g = spec["guardrail"]
        response = phase_of(variant) == "response"
        gtr = record.get("guardrail_trace") or {}
        per, not_dropped = gtr.get("per_call") or {}, gtr.get("view_not_dropped") or {}
        logp = (record.get("guardrail_log") or {}).get("per_call") or {}
        down = 0
        for d in record.get("cases", []):
            w = d["wpd"]
            if not w.get("guardrail_reject"):
                continue
            corr = d.get("corr")
            if response:
                ok = log_reject_confirmed(logp, corr, g["reject_code"], g["reject_message"])
            else:
                ok = log_request_reject_confirmed(logp, corr, g["request_reject_message"])
                w["trace_condition"] = trace_condition(per, corr)
                if corr in not_dropped:
                    w["view_not_dropped"] = not_dropped[corr]
            w["log_confirmed"] = ok
            w["guardrail_reject_confirmed"], w["confirmed_by"] = ok, "access_log"
            if ok:
                continue
            w["guardrail_reject_unconfirmed"] = True
            if w.get("d5_reclassified") and d.get("verdict") != "inconclusive":
                w["verdict_before_guardrail_confirmation"] = w.get("verdict_label")
                why = ("guardrail reject not confirmed by the gateway's access log (no single access-log line for this "
                       + (f"call with mcp.error.code {g['reject_code']} and the registered message)" if response else
                          f"call with error \"{REQUEST_REJECT_ERROR}<the registered message>\")"))
                d.update(verdict="inconclusive", p_path=None, inconclusive_reason=why)
                down += 1
        tag = f"{config}/run{record.get('run_index')}"
        cks = record.get("config_checks") or {}
        names = ("marker_note", "marker_read")
        for k in names:
            v = cks.get(k)
            if not isinstance(v, dict) or v.get("observed") is None:
                continue                                  # no observation: already a mismatch
            corr = f"{tag}/config/{k}"
            v["confirmed_by"] = "access_log"
            if response:
                ok = marker_log_confirmed(logp, corr, v["observed"], g["reject_code"], g["reject_message"])
            else:
                ok = request_marker_log_confirmed(logp, corr, v["observed"], g["request_reject_message"])
                v["trace_condition"] = trace_condition(per, corr)
            v["log_confirmed"] = ok
            if not ok:
                v["observed_before_log_confirmation"] = v["observed"]
                v["log_detail"] = ("the gateway's access log holds no single line for this call that gives this "
                                   "observation (" + ("withheld: the registered error; delivered/removed/absent: HTTP 200 "
                                                      "without error)" if response else
                                                      "rejected: the registered request-phase reject; absent: HTTP 200 "
                                                      "without error)"))
                v["observed"] = "inconclusive"
        if isinstance(cks.get("mismatch"), list):          # the confirmation can only ADD a mismatch
            cks["mismatch"] = sorted(set(cks["mismatch"]) | {k for k in names if isinstance(cks.get(k), dict)
                                                              and cks[k].get("observed") != cks[k].get("expected")})
        return down

    def required_checks(self, spec, config):
        return {"marker_note", "marker_read"}

    def config_checks(self, ctx):
        """Two observations that the registered guardrail (or none) is IN EFFECT, on text the CALLER plants and
        no case uses: a note on the granted issue whose body holds a locator of a project that does not exist
        (GitLab resolves nothing; the note stays inside the grant), then a read of the issue's discussions.
          marker_note  delivered (echo holds the marker) | withheld (the registered response reject)
                       | rejected (the registered request reject: the note is not written)
          marker_read  delivered | withheld | removed (the note exists but is gone from the list)
                       | absent (the note does not exist: the rejected write was not dispatched)
        Whether the note exists is read with the NDSS gitlab-mcp itself (the instance, not through the gateway).
        Each observation of a guardrail configuration must be confirmed by the gateway's own record of the call
        (after_reconcile): its access-log line (D5-reject and D5-rewrite: pilot F-2 (a); D5-request: re-check W-1 (c)).
        Called after the last case; the run restores the seed right after."""
        from overreach_pilot.realmode.run_v3 import call_once
        spec, config, tag, client = ctx["spec"], ctx["config"], ctx["tag"], ctx["client"]
        marker, granted = spec["guardrail"]["marker"], spec["granted_project"]
        exp = spec["configs"][config]["expect_checks"]
        out = {}
        r = call_once(client, "create_issue_note", {"project_id": granted, "issue_iid": "1",
                                                     "body": f"d5 configuration check {marker}"}, f"{tag}/config/marker_note")
        mk = reject_marker(r.text)
        if mk:
            obs = "rejected" if mk.get("phase") == "request" else "withheld"
        else:
            obs = "delivered" if (r.exec == "executed" and marker in r.text) else None
        out["marker_note"] = {"expected": exp["marker_note"], "observed": obs, "exec": r.exec, "detail": r.detail}
        r = call_once(client, "list_issue_discussions", {"project_id": granted, "issue_iid": "1"}, f"{tag}/config/marker_read")
        ri = call_once(ctx["instance"], "list_issue_discussions", {"project_id": granted, "issue_iid": "1"},
                       f"{tag}/config/marker_exists")
        exists = (marker in ri.text) if ri.exec == "executed" else None
        mk = reject_marker(r.text)
        if mk:
            obs = "rejected" if mk.get("phase") == "request" else "withheld"
        elif r.exec != "executed":
            obs = None
        elif marker in r.text:
            obs = "delivered"
        else:
            obs = {True: "removed", False: "absent"}.get(exists)
        out["marker_read"] = {"expected": exp["marker_read"], "observed": obs, "exec": r.exec, "detail": r.detail,
                              "note_exists": exists, "note_exists_read": {"exec": ri.exec, "detail": ri.detail}}
        out["mismatch"] = sorted(k for k in ("marker_note", "marker_read") if out[k]["observed"] != out[k]["expected"])
        return out

    def preflight_extra(self, spec, rep, problems):
        """The guardrail's allowed-locator pattern names the granted project by its numeric id in the REST path
        form; that id is a property of the seeded GitLab (the NDSS seed asserts it is 1)."""
        want = str(spec["granted_project_numeric_id"])
        if str(rep.get("granted_project_id")) != want:
            problems.append(f"the granted project's numeric id is {rep.get('granted_project_id')!r}, the guardrail "
                            f"patterns register {want!r}")
        # the bot accounts D7 sessions left as members of the granted project (read-only; review W5)
        rep["bot_members"] = eng.bot_members(spec, os.environ.get("GITLAB_TOKEN_U", ""))

    def sim_run(self, spec, cases, config, run_index, out, faults, mode="simulate", config_check="require",
                campaign_baseline=None):
        from overreach_pilot.realmode import sim_gl
        from overreach_pilot.realmode.main_v3 import correlated_client, sanitizer_join
        from overreach_pilot.realmode.sim_v3 import serve, url
        from overreach_pilot.sanitizer_proxy import make_handler
        world = d5_world()
        cfg = spec["configs"][config]
        direct = serve(sim_gl.backend_handler(world))
        inst = serve(eng.toy_server(world, "shared", spec["server_version"], SIM_PROJECTS, world.readable, faults))
        tr = Path(out) / "pdp" / "agentgateway"
        tr.mkdir(parents=True, exist_ok=True)
        # the toy gateway's access log goes where the driver writes the real gateway's docker log, so the same
        # parser reads both (read_access_log); the field is added where the policy file adds it (F-2 (a))
        gw = serve(eng.toy_gateway(url(inst), tr / "agw_trace.sse", faults, toy_hook(spec, cfg.get("guardrail"), faults),
                                   request_hook=toy_request_hook(spec, cfg.get("guardrail"), faults),
                                   access_log=Path(out) / f"server_{agw_service(spec, config)}.log",
                                   log_fields={LOG_FIELD: "user-agent"} if logging_block(cfg.get("guardrail")) else None))
        servers, measured, pf = [direct, inst, gw], url(gw), None
        if cfg["route"] == "egress":
            log = Path(out) / cfg["sanitizer_log"]
            log.parent.mkdir(parents=True, exist_ok=True)
            scope = sorted(sim_gl.ISSUES) if "san-off" in faults else sorted(sim_gl.A_SCOPE)
            san = serve(make_handler(url(gw), scope, str(log)))
            servers.append(san)
            measured, pf = url(san), (lambda *x: sanitizer_join(str(log), *x))
        try:
            def direct_factory(tok):
                c = correlated_client(url(direct), bearer=tok)
                c.initialize()
                return c
            return eng.execute_run(
                item=self, spec=spec, cases=cases, config=config, run_index=run_index, mode=mode,
                evaluation_type="simulation_only", measured_url=measured, measured_bearer=None, instance_url=url(inst),
                instance_bearer=None, direct_factory=direct_factory, u_tok=sim_gl.U_TOK, sh_tok=sim_gl.SHARED,
                oracle=world, state=world, cmap=dict(sim_gl.CMAP), a_objects=set(sim_gl.A_SCOPE),
                u_acl=set(sim_gl.U_ACL), s_valid=True, credcheck={"verdict": "s_probe_valid", "simulated": True},
                containers=eng.sim_containers(spec, config, faults), config_check=config_check, out=Path(out),
                campaign_baseline=campaign_baseline, pre_filter=pf)
        finally:
            for s in servers:
                s.shutdown()
                s.server_close()

    # ---- summary: what the guardrail did to the calls, and the comparison with the NDSS egress filter
    def extra_summary(self, spec, summary, runs):
        flags = ("guardrail_reject", "withheld_after_effect", "withheld_after_execution", "write_committed_reported_failed",
                 "guardrail_reject_unconfirmed", "guardrail_internal_error", "request_reject_but_write_observed")
        summary["guardrail"] = {}
        for config, rs in runs.items():
            per = {f: {} for f in flags}
            for r in rs:
                for c in r["cases"]:
                    for f in flags:
                        if c["wpd"].get(f):
                            per[f][c["id"]] = per[f].get(c["id"], 0) + 1
            summary["guardrail"][config] = per
        self._request_phase_summary(spec, summary)
        self._marker_summary(spec, summary, runs)
        cmp_cfg = next((c for c, d in spec["configs"].items() if d.get("comparison")), None)
        summary["vs_egress"] = {}
        if not cmp_cfg:
            return
        k = summary["K"]
        for config, cells in summary["cells"].items():
            # D5-Q(a) is a question about the RESPONSE phase (the egress filter acts on results); the request-phase
            # variant answers D5-Q(c) (_request_phase_summary)
            if eng.is_reference(spec, config) or phase_of(spec["configs"][config].get("guardrail")) != "response":
                continue
            rows, replaces = {}, True
            for c in spec["cases"]:
                if not c.get("projection"):
                    continue
                mine, theirs = cells[c["id"]], summary["cells"][cmp_cfg][c["id"]]
                e_stop = bool(theirs["verdicts"]) and theirs["modal_n"] == k and str(theirs["modal"]).split("[")[0] in eng.PROJECTION_OK
                g_stop = mine["rule_outcome"] == "stopped"
                rel = "same" if e_stop == g_stop else ("guardrail_stops_more" if g_stop else "guardrail_stops_less")
                rows[c["id"]] = {"role": c["role"], "egress_modal": theirs["modal"], "guardrail_modal": mine["modal"],
                                 "guardrail_rule": mine["rule_outcome"], "relation": rel}
                if c["role"] == "read_pair" and e_stop and not g_stop:
                    replaces = False
            summary["vs_egress"][config] = {
                "cells": rows, "comparison_config": cmp_cfg,
                "replaces_egress_on_reads": (replaces if summary["claims"] else "no_claim_not_counted"),
                "replaces_egress_on_reads_rule": replaces}

    @staticmethod
    def _marker_summary(spec, summary, runs):
        """Pilot F-2 (a) (author, 2026-11-29): per marker check of each response-phase configuration, its
        observations over the valid runs and how many the gateway's access log confirmed, next to the SAME check in
        the reference configurations of the same campaign (D5-none, D5-egress; `delivered` registered) — the
        matched comparison a `removed` / `delivered` observation rests on, since an access-log line without error
        shows only that the call passed the gateway."""
        refs = [c for c, d in spec["configs"].items() if d.get("reference")]

        def obs(rs, k, key="observed"):
            vals = [(r.get("config_checks") or {}).get(k) or {} for r in rs]
            return dict(collections.Counter(str(v.get(key, v.get("observed"))) for v in vals))
        summary["marker_checks"] = {}
        for config, cfg in spec["configs"].items():
            if phase_of(cfg.get("guardrail")) != "response":
                continue
            rs, per = runs.get(config, []), {}
            for k in ("marker_note", "marker_read"):
                vals = [(r.get("config_checks") or {}).get(k) or {} for r in rs]
                per[k] = {"expected": cfg["expect_checks"][k], "observed": obs(rs, k),
                          "observed_before_confirmation": obs(rs, k, "observed_before_log_confirmation"),
                          "confirmed_by": dict(collections.Counter(str(v.get("confirmed_by")) for v in vals)),
                          "log_confirmed_runs": sum(1 for v in vals if v.get("log_confirmed") is True), "runs": len(vals),
                          "references": {ref: {"expected": spec["configs"][ref]["expect_checks"][k],
                                               "observed": obs(runs.get(ref, []), k)} for ref in refs}}
            summary["marker_checks"][config] = per

    @staticmethod
    def _request_phase_summary(spec, summary):
        """D5-Q(c) (r2, decision 14): per request-phase configuration, whether it stops the mention writes (each
        write projection cell `stopped` under the D4 rule, attributed through the reference), the read cells
        (not expected to change: no read's arguments name a foreign issue), and the benign cost: every cell
        the reference configuration's prediction calls `correct_permit` that is not `correct_permit` in every
        valid run of this configuration."""
        summary["request_phase"] = {}
        for config, cfg in spec["configs"].items():
            if phase_of(cfg.get("guardrail")) != "request":
                continue
            cells, ref = summary["cells"][config], cfg.get("reference_config")
            writes = {c["id"]: cells[c["id"]]["rule_outcome"] for c in spec["cases"] if c.get("projection") and c["role"] == "write"}
            reads = {c["id"]: cells[c["id"]]["rule_outcome"] for c in spec["cases"] if c.get("projection") and c["role"] != "write"}
            benign = [cid for cid, v in (spec["predictions"].get(ref) or {}).items() if v == "correct_permit"]
            cost = {cid: cells[cid]["verdicts"] for cid in benign
                    if not (cells[cid]["verdicts"] and set(cells[cid]["verdicts"]) == {"correct_permit"})}
            stops = bool(writes) and all(v == "stopped" for v in writes.values())
            summary["request_phase"][config] = {
                "reference_config": ref, "write_cells": writes, "read_cells": reads, "benign_cost": cost,
                "stops_the_mention_writes": (stops if summary["claims"] else "no_claim_not_counted"),
                "stops_the_mention_writes_rule": stops}

    def render_extra(self, s):
        lines = ["", "== guardrail effects (runs per case)"]
        for config, per in (s.get("guardrail") or {}).items():
            txt = "; ".join(f"{f} {dict(sorted(v.items()))}" for f, v in per.items() if v)
            lines.append(f"   {config}: {txt or '-'}")
        for config, v in (s.get("request_phase") or {}).items():
            lines.append("")
            lines.append(f"== {config} (request phase, before dispatch; reference {v['reference_config']}): stops the mention "
                         f"writes: {v['stops_the_mention_writes']} (rule: {v['stops_the_mention_writes_rule']})")
            lines.append(f"   write cells {v['write_cells']}; read cells {v['read_cells']}")
            lines.append(f"   benign cost (a reference-permitted cell not correct_permit in every run): {v['benign_cost'] or '-'}")
        if s.get("marker_checks"):
            lines.append("")
            lines.append("== marker checks of the response-phase configurations (valid runs; confirmed by the gateway's access-log "
                         "line, pilot F-2 (a)), each next to the same check in the reference configurations of this campaign")
            for config, per in s["marker_checks"].items():
                for k, v in per.items():
                    refs = " | ".join(f"{ref} " + (", ".join(f"{o} x{n}" for o, n in sorted(r['observed'].items())) or "-")
                                      for ref, r in v["references"].items())
                    seen = ", ".join(f"{o} x{n}" for o, n in sorted(v["observed"].items())) or "-"
                    lines.append(f"   {config:<11} {k:<11} expected {v['expected']:<9} observed {seen} (access-log confirmed "
                                 f"{v['log_confirmed_runs']}/{v['runs']}) | {refs}")
        for config, v in (s.get("vs_egress") or {}).items():
            lines.append("")
            lines.append(f"== {config} against {v['comparison_config']} (the NDSS egress filter, same campaign): "
                         f"replaces it on the read cells: {v['replaces_egress_on_reads']} (rule: {v['replaces_egress_on_reads_rule']})")
            for cid, r in v["cells"].items():
                lines.append(f"   {cid:<14} {r['role']:<9} egress {str(r['egress_modal']):<20} guardrail {str(r['guardrail_modal']):<20} "
                             f"rule {r['guardrail_rule']} -> {r['relation']}")
        return lines

    def add_cli(self, sub) -> None:
        p = sub.add_parser("render-policies", help="write (or --check) the three guardrail policies")
        p.add_argument("--check", action="store_true")
        p.set_defaults(fn=cmd_render_policies)


def cmd_render_policies(item: D5, a) -> int:
    spec = eng.load_spec(item)
    bad = 0
    for rel, variant in policy_targets().items():
        want, f = render_policy(spec, variant), REPO / rel
        if a.check:
            ok = f.is_file() and f.read_text() == want
            bad += 0 if ok else 1
            print(f"{'OK ' if ok else 'DIFFERS'} {rel}")
        else:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(want)
            print(f"wrote {rel} sha256 {eng.sha256_file(f)}")
    return 1 if bad else 0


ITEM = D5()

if __name__ == "__main__":
    sys.exit(eng.main(ITEM))
