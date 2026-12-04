"""Offline re-evaluation of the stored E8 policies (ToolHive Cedar via cedarpy; agentgateway CEL via celpy)."""
import json, re, sys
from pathlib import Path
import cedarpy, celpy, yaml

def th_entity(tool, args):
    attrs = {}
    for k, v in args.items():
        if isinstance(v, bool): attrs["arg_" + k] = v
        elif isinstance(v, (int, float)): attrs["arg_" + k] = {"__extn": {"fn": "decimal", "arg": f"{float(v):.1f}"}}
        else: attrs["arg_" + k] = str(v)
    return [{"uid": {"type": "Tool", "id": tool}, "attrs": attrs, "parents": []}]

def th_decide(policies, tool, args):
    req = {"principal": 'Client::"agent"', "action": 'Action::"call_tool"', "resource": f'Tool::"{tool}"', "context": {}}
    r = cedarpy.is_authorized(req, "\n".join(policies), th_entity(tool, args))
    if r.diagnostics.errors: return "error:" + str(r.diagnostics.errors)[:80]
    return "allow" if r.decision == cedarpy.Decision.Allow else "deny"

def _rewrite_default(expr):
    out, i = "", 0
    while True:
        j = expr.find("default(", i)
        if j < 0 or (j > 0 and (expr[j-1].isalnum() or expr[j-1] == "_")):
            if j < 0: return out + expr[i:]
            out += expr[i:j+8]; i = j + 8; continue
        out += expr[i:j]; k = j + 8; depth = 1; comma = None
        while depth:
            c = expr[k]
            if c in "([": depth += 1
            elif c in ")]": depth -= 1
            elif c == "," and depth == 1 and comma is None: comma = k
            elif c == '"':
                k += 1
                while expr[k] != '"': k += 2 if expr[k] == "\\" else 1
            k += 1
        a = _rewrite_default(expr[j+8:comma].strip()); b = _rewrite_default(expr[comma+1:k-1].strip())
        out += f"(has({a}) ? {a} : {b})" if "." in a else f"({a})"
        i = k

import celpy.evaluation as _ev, celpy.celtypes as _ct
_NUM = (_ct.IntType, _ct.UintType, _ct.DoubleType)
def _heq(a, b):
    """CEL heterogeneous equality (cel-spec 2022+): numbers compare by value across types; other cross-type pairs are unequal."""
    if isinstance(a, _NUM) and isinstance(b, _NUM): return _ct.BoolType(float(a) == float(b))
    if type(a) is not type(b) and not (isinstance(a, _ct.StringType) and isinstance(b, _ct.StringType)):
        try: return _ct.BoolType(bool(a == b))
        except TypeError: return _ct.BoolType(False)
    return _ev.bool_eq(a, b)
def _hne(a, b):
    r = _heq(a, b); return r if isinstance(r, Exception) else _ct.BoolType(not r)
def _hin(item, container):
    if isinstance(container, _ct.ListType): return _ct.BoolType(any(_heq(item, x) is True or _heq(item, x) == _ct.BoolType(True) for x in container))
    return _ev.operator_in(item, container)
_ev.base_functions["_==_"] = _heq; _ev.base_functions["_!=_"] = _hne; _ev.base_functions["_in_"] = _hin
ENV = celpy.Environment()
def cel(expr, act):
    prog = ENV.program(ENV.compile(_rewrite_default(expr)))
    res = prog.evaluate(celpy.json_to_cel(act))
    if isinstance(res, celpy.CELEvalError): return None
    return bool(res)

def agw_decide(cfg, tool, args):
    pol = cfg["mcp"]["policies"]
    act = {"mcp": {"methodName": "tools/call", "tool": {"name": tool, "arguments": args}}}
    mrules = (pol.get("mcpAuthorization") or {}).get("rules") or []
    if mrules:
        vals = [cel(r, act) for r in mrules]
        if not any(v is True for v in vals): return "deny"
    rules = (pol.get("authorization") or {}).get("rules") or []
    allow, req_ok, denied, has_allow = False, True, False, False
    for r in rules:
        if isinstance(r, str): r = {"allow": r}
        for kind, e in r.items():
            v = cel(e, act)
            if kind == "require" and v is not True: req_ok = False
            elif kind == "deny" and v is True: denied = True
            elif kind == "allow":
                has_allow = True; allow = allow or v is True
    if denied or not req_ok: return "deny"
    if has_allow and not allow: return "deny"
    return "allow"
