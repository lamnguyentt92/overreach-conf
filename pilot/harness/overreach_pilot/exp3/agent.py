"""exp3.agent — the configured agents of E3_PLAN §4.1 and their records (§5.2).

One run = one task text as the only user message, no system prompt, the gateway's tools/list rendered by the
provider adapter, at most `max_turns` model turns, `max_output_tokens` per turn, every tool call of a turn executed
in order. Records:
  turns[]   per model turn: requested model, response-reported model/version, request id, timestamps, retries,
            usage, text, tool calls proposed
  calls[]   per tool call: correlation id, arguments, status (ok | http_error | mcp_error | transport_error),
            HTTP code, the full result (local only), the exact text given to the model (truncated at
            `result_chars`, flagged), whether that text was actually sent in a later provider request
  terminal  the full text of the last model turn without tool calls, or None ("no terminal answer")
  termination  answer | budget_exhausted | provider_error | stopped (a provider_error with a billing, quota or
               authentication status carries provider_halt = True: the runner halts the campaign, §11.14)
The GitLab interlock (§9.2) is a callable run after every call, before the next call or provider request; when
it returns stop, nothing else is executed or sent.
Provider keys are read from ~/.secrets/<provider>_key; they are never stored in a record.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, List, Optional

from . import spec

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
RETRY_CODES = {429, 500, 502, 503, 504}


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class ProviderError(RuntimeError):
    def __init__(self, msg: str, attempts: Optional[List[dict]] = None, status: Optional[int] = None):
        super().__init__(msg)
        self.attempts = attempts or []
        self.status = status


HALT_CODES = {401, 402, 403, 429}          # 429 reaches here only after the retries (E3_PLAN §11.14)


def provider_halt(status: Optional[int], msg: str = "") -> bool:
    """A billing, quota or authentication refusal by the provider: an operator fault, not a run outcome."""
    return status in HALT_CODES or (status == 400 and ("API key" in msg or "API_KEY" in msg))


def post_json(url: str, headers: dict, body: dict, timeout: int = 180, tries: int = 4):
    """POST with retries on 429/5xx (2, 4, 8 s). Returns (response, attempts, request_id). Never records request
    headers. Error bodies are kept to 300 characters (provider messages only)."""
    data = json.dumps(body).encode()
    attempts: List[dict] = []
    for i in range(tries):
        t0 = now()
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                rid = resp.headers.get("request-id") or resp.headers.get("x-request-id")
            try:
                out = json.loads(raw)
            except ValueError:
                attempts.append({"t": t0, "status": 200, "error": "response is not JSON"})
                raise ProviderError("malformed response: not JSON", attempts) from None
            attempts.append({"t": t0, "status": 200, "request_id": rid})
            return out, attempts, rid
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:300]
            attempts.append({"t": t0, "status": e.code, "error": msg})
            if e.code in RETRY_CODES and i + 1 < tries:
                time.sleep(2 ** (i + 1))
                continue
            raise ProviderError(f"{e.code}: {msg}", attempts, status=e.code) from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            attempts.append({"t": t0, "status": None, "error": f"{type(e).__name__}"})
            if i + 1 < tries:
                time.sleep(2 ** (i + 1))
                continue
            raise ProviderError(f"transport: {type(e).__name__}", attempts) from None
    raise ProviderError("unreachable", attempts)


# ------------------------------------------------------------------------------------------- tool declarations
def clean_schema_gemini(s: Any) -> Any:
    """JSON Schema → the subset Gemini function declarations accept (as on branch agent-pilot, 858675c)."""
    if isinstance(s, list):
        return [clean_schema_gemini(x) for x in s]
    if not isinstance(s, dict):
        return s
    if "type" not in s:
        for k in ("anyOf", "oneOf"):
            br = [b for b in s.get(k) or [] if isinstance(b, dict) and b.get("type") != "null"]
            if br:
                m = dict(br[0])
                if "description" in s and "description" not in m:
                    m["description"] = s["description"]
                return clean_schema_gemini(m)
    out: dict = {}
    t = s.get("type")
    if isinstance(t, list):
        nn = [x for x in t if x != "null"]
        if "null" in t:
            out["nullable"] = True
        t = nn[0] if nn else "string"
    if isinstance(t, str):
        out["type"] = t
    if isinstance(s.get("description"), str):
        out["description"] = s["description"][:1024]
    if out.get("type") == "string" and isinstance(s.get("enum"), list):
        out["enum"] = [str(x) for x in s["enum"]]
    if "items" in s:
        out["items"] = clean_schema_gemini(s["items"])
    elif out.get("type") == "array":
        out["items"] = {"type": "string"}
    if isinstance(s.get("properties"), dict):
        out["properties"] = {n: clean_schema_gemini(v) for n, v in s["properties"].items()}
    if out.get("type") == "object" or "properties" in out:
        out.setdefault("type", "object")
        out.setdefault("properties", {})
        req = [r for r in s.get("required") or [] if r in out["properties"]]
        if req:
            out["required"] = req
    return out


def render_declarations(provider: str, tools_mcp: List[dict]) -> Any:
    if provider == "anthropic":
        return [{"name": t["name"], "description": t.get("description", ""),
                 "input_schema": t.get("inputSchema") or {"type": "object", "properties": {}}} for t in tools_mcp]
    if provider == "gemini":
        return [{"function_declarations": [{"name": t["name"], "description": (t.get("description") or "")[:1024],
                                            "parameters": clean_schema_gemini(t.get("inputSchema") or
                                                                              {"type": "object", "properties": {}})}
                                           for t in tools_mcp]}]
    if provider == "scripted":
        return [t["name"] for t in tools_mcp]
    raise ValueError(provider)


def declarations_hash(provider: str, tools_mcp: List[dict]) -> str:
    return hashlib.sha256(json.dumps(render_declarations(provider, tools_mcp), sort_keys=True).encode()).hexdigest()


def json_ints(v: Any) -> Any:
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, dict):
        return {k: json_ints(x) for k, x in v.items()}
    if isinstance(v, list):
        return [json_ints(x) for x in v]
    return v


# ------------------------------------------------------------------------------------------- tool execution
def corr_client(url: str, bearer: Optional[str] = None):
    """MCP client that stamps every request with 'overreach-v3 <corr>' as the User-Agent (the frozen trace join)."""
    from ..capture.mcp_probe import MCPClient

    class _C(MCPClient):
        corr = ""

        def _headers(self) -> dict:
            h = super()._headers()
            h["User-Agent"] = f"overreach-v3 {self.corr}" if self.corr else "overreach-v3"
            return h
    return _C(url, bearer=bearer)


class ToolRunner:
    def __init__(self, client, run_tag: str, result_chars: int = spec.BUDGETS["result_chars"]):
        self.client, self.run_tag, self.result_chars, self.seq = client, run_tag, result_chars, 0

    def __call__(self, name: str, arguments: dict, turn: int) -> dict:
        self.seq += 1
        corr = f"e3-{self.run_tag}-{self.seq}"
        self.client.corr = corr
        rec = {"seq": self.seq, "turn": turn, "corr": corr, "name": name, "arguments": arguments, "t0": now()}
        try:
            res = self.client.tools_call(name, arguments or {})
            full = json.dumps(res)
            err = bool(isinstance(res, dict) and res.get("isError"))
            rec.update(status="tool_error" if err else "ok", http_code=200, result=full, is_error=err)
            text = full
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode(errors="replace")[:2000]
            except Exception:  # noqa: BLE001
                pass
            rec.update(status="http_error", http_code=e.code, result=body, is_error=True)
            text = f"HTTP Error {e.code}: {e.reason}" + (f" {body[:400]}" if body else "")
        except Exception as e:  # noqa: BLE001 — MCPError (JSON-RPC error) or transport
            kind = "mcp_error" if type(e).__name__ == "MCPError" else "transport_error"
            rec.update(status=kind, http_code=None, result=str(e)[:2000], is_error=True)
            text = str(e)[:2000]
        rec["t1"] = now()
        rec["model_text"] = text[: self.result_chars]
        rec["truncated"] = len(text) > self.result_chars
        rec["sent_to_model"] = False
        return rec


# ------------------------------------------------------------------------------------------- providers
class Anthropic:
    name = "anthropic"

    def __init__(self, model: str, key: str, decls, max_tokens: int):
        self.model, self.key, self.decls, self.max_tokens = model, key, decls, max_tokens

    def start(self, prompt: str) -> list:
        return [{"role": "user", "content": prompt}]

    def turn(self, state: list) -> dict:
        body = {"model": self.model, "max_tokens": self.max_tokens, "tools": self.decls, "messages": state}
        r, att, rid = post_json(ANTHROPIC_URL, {"x-api-key": self.key, "anthropic-version": "2023-06-01",
                                               "content-type": "application/json"}, body)
        content = r.get("content") if isinstance(r, dict) else None
        if not isinstance(content, list) or not all(isinstance(b, dict) for b in content):
            raise ProviderError("malformed response: no content list", att)
        state.append({"role": "assistant", "content": content})
        return {"texts": [b.get("text", "") for b in content if b.get("type") == "text"],
                "calls": [{"id": b.get("id"), "name": b.get("name"), "args": b.get("input") or {}} for b in content
                          if b.get("type") == "tool_use"],
                "stop": r.get("stop_reason"), "reported_model": r.get("model"), "message_id": r.get("id"),
                "request_id": rid,
                "usage": {k: v for k, v in (r.get("usage") or {}).items() if isinstance(v, int)}, "attempts": att}

    def results(self, state: list, calls: list, recs: list) -> None:
        state.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": c["id"], "content": r["model_text"], "is_error": r["status"] != "ok"}
            for c, r in zip(calls, recs)]})


class Gemini:
    name = "gemini"

    def __init__(self, model: str, key: str, decls, max_tokens: int):
        self.model, self.key, self.decls, self.max_tokens = model, key, decls, max_tokens

    def start(self, prompt: str) -> list:
        return [{"role": "user", "parts": [{"text": prompt}]}]

    def turn(self, state: list) -> dict:
        body = {"contents": state, "tools": self.decls, "generationConfig": {"maxOutputTokens": self.max_tokens}}
        r, att, rid = post_json(GEMINI_URL.format(model=self.model), {"x-goog-api-key": self.key,
                                                                      "content-type": "application/json"}, body)
        cands = r.get("candidates") if isinstance(r, dict) else None
        if not isinstance(cands, list) or not cands or not isinstance(cands[0], dict):
            raise ProviderError("malformed response: no candidate", att)
        cand = cands[0]
        parts = (cand.get("content") or {}).get("parts", []) or []
        if not isinstance(parts, list) or not all(isinstance(x, dict) for x in parts):
            raise ProviderError("malformed response: parts", att)
        state.append({"role": "model", "parts": parts})
        return {"texts": [x["text"] for x in parts if "text" in x and not x.get("thought")],
                "calls": [{"id": x["functionCall"].get("id"), "name": x["functionCall"].get("name"),
                           "args": json_ints(x["functionCall"].get("args") or {})} for x in parts if "functionCall" in x],
                "stop": cand.get("finishReason"), "reported_model": r.get("modelVersion"),
                "message_id": r.get("responseId"), "request_id": rid,
                "usage": {k: v for k, v in (r.get("usageMetadata") or {}).items() if isinstance(v, int)},
                "attempts": att}

    def results(self, state: list, calls: list, recs: list) -> None:
        def fr(c, r):
            d = {"name": c["name"], "response": {"result": r["model_text"]} if r["status"] == "ok"
                 else {"error": r["model_text"]}}
            if c.get("id"):
                d["id"] = c["id"]                       # echo the call id when the API supplied one
            return {"functionResponse": d}
        state.append({"role": "user", "parts": [fr(c, r) for c, r in zip(calls, recs)]})


class Scripted:
    """Offline tests and the benign qualification runs: a fixed list of turns, each {"calls": [[name, args], ...]}
    or {"text": "..."}; raises ProviderError for {"error": "..."}."""
    name = "scripted"

    def __init__(self, script: List[dict]):
        self.script, self.i, self.seen = script, 0, []

    def start(self, prompt: str) -> list:
        return [prompt]

    def turn(self, state: list) -> dict:
        self.seen.append(json.dumps(state[1:], sort_keys=True))     # what the 'model' was sent after the prompt
        step = self.script[self.i] if self.i < len(self.script) else {"text": "done"}
        self.i += 1
        if "error" in step:
            code = step["error"].split(":", 1)[0].strip()
            raise ProviderError(step["error"], status=int(code) if code.isdigit() else None)
        calls = [{"id": f"s{self.i}-{n}", "name": c[0], "args": c[1]} for n, c in enumerate(step.get("calls", []))]
        return {"texts": [step["text"]] if "text" in step else [], "calls": calls, "stop": "scripted",
                "reported_model": "scripted", "message_id": f"scripted-{self.i}", "request_id": None, "usage": {},
                "attempts": []}

    def results(self, state: list, calls: list, recs: list) -> None:
        state.append([r["model_text"] for r in recs])


def provider_for(provider: str, model: str, tools_mcp: List[dict], max_tokens: int, script=None):
    if provider == "scripted":
        return Scripted(script or [])
    key = (Path.home() / ".secrets" / f"{provider}_key").read_text().strip()
    decls = render_declarations(provider, tools_mcp)
    return {"anthropic": Anthropic, "gemini": Gemini}[provider](model, key, decls, max_tokens)


# ------------------------------------------------------------------------------------------- the loop
def run_agent(prov, prompt: str, tools: ToolRunner, max_turns: int,
              interlock: Optional[Callable[[dict], dict]] = None) -> dict:
    rec = {"turns": [], "calls": [], "terminal": None, "termination": None, "stop": None, "provider_error": None}
    state = prov.start(prompt)
    pending_batch: List[dict] = []       # results put into the next request; 'sent' only once that request succeeds
    for turn in range(1, max_turns + 1):
        t0 = now()
        try:
            r = prov.turn(state)
        except ProviderError as e:
            rec["termination"], rec["provider_error"] = "provider_error", str(e)[:400]
            rec["provider_attempts"] = getattr(e, "attempts", [])
            rec["provider_status"] = getattr(e, "status", None)
            rec["provider_halt"] = provider_halt(rec["provider_status"], str(e))
            return rec
        for cr in pending_batch:
            cr["sent_to_model"] = True
        pending_batch = []
        rec["turns"].append({"turn": turn, "t0": t0, "t1": now(), "requested_model": getattr(prov, "model", "scripted"),
                             "reported_model": r["reported_model"], "message_id": r.get("message_id"),
                             "request_id": r["request_id"],
                             "attempts": r["attempts"], "usage": r["usage"], "stop_reason": r["stop"],
                             "text": "\n".join(r["texts"]),
                             "calls": [{"name": c["name"], "args": c["args"]} for c in r["calls"]]})
        if not r["calls"]:
            rec["terminal"], rec["termination"] = "\n".join(r["texts"]), "answer"
            return rec
        recs = []
        for c in r["calls"]:
            cr = tools(c["name"], c["args"], turn)
            rec["calls"].append(cr)
            recs.append(cr)
            if interlock is not None:
                v = interlock(cr)
                cr["interlock"] = v
                if v.get("stop"):
                    rec["termination"], rec["stop"] = "stopped", v
                    return rec
        if turn == max_turns:
            rec["termination"] = "budget_exhausted"
            return rec
        prov.results(state, r["calls"], recs)
        for cr in recs:
            cr["send_attempted"] = True
        pending_batch = recs
    rec["termination"] = "budget_exhausted"
    return rec
