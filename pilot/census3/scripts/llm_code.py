#!/usr/bin/env python3
"""Supplementary LLM coders for census 3 (DECISIONS 2026-11-22). Standard library only.

    python3 -I scripts/llm_code.py MODEL [ORDERS] [--workers N] [--dry-run]
      MODEL   openai | gemini | anthropic
      ORDERS  "all" (default) or a comma list of orders

One call per unit: the system prompt is coding/llm/PROMPT.md and the user message is the unit's label-free
packet (coding/llm/packets/NNNN.md). Answers go to coding/llm/coded_<MODEL>.jsonl (one row per unit; finished
units are skipped on a re-run) and the raw responses to coding/llm/raw/<MODEL>/NNNN.json. Keys are read from
~/.secrets/{openai,gemini,anthropic}_key and are never printed, logged or written.
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LLM = ROOT / "coding" / "llm"
SECRETS = Path.home() / ".secrets"

MODELS = {
    "openai": {"id": "gpt-6.2-astra", "family": "cross", "key": "openai_key", "price": (8.0, 40.0)},
    "gemini": {"id": "gemini-4-carbon", "family": "cross", "key": "gemini_key", "price": (2.0, 10.0)},
    "anthropic": {"id": "claude-fable-5-2", "family": "same", "key": "anthropic_key", "price": (8.0, 40.0)},
}
# Prices are USD per million input/output tokens, list prices read 2026-11-22 (Gemini 4 Carbon: introductory rate
# through 2026-11-30). Used only to report the cost of the run.

ENUM = {"multi_user": {"MULTI", "NOT", "UNKNOWN"},
        "axis1": {"PROJ-REL", "PROJ-CONTAIN", "PROJ-EXPAND", "NONE", "UNCLEAR", None},
        "cred": {"SHARED", "PER_USER", "BOTH", "UNKNOWN", None}}
FIELDS = ["multi_user", "codable", "uncodable_reason", "axis1", "proj_tools", "related_types", "cred", "rationale"]
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": FIELDS,
    "properties": {
        "multi_user": {"type": "string", "enum": ["MULTI", "NOT", "UNKNOWN"]},
        "codable": {"type": ["boolean", "null"]},
        "uncodable_reason": {"type": ["string", "null"]},
        "axis1": {"type": ["string", "null"], "enum": ["PROJ-REL", "PROJ-CONTAIN", "PROJ-EXPAND", "NONE", "UNCLEAR", None]},
        "proj_tools": {"type": ["string", "null"]},
        "related_types": {"type": ["string", "null"]},
        "cred": {"type": ["string", "null"], "enum": ["SHARED", "PER_USER", "BOTH", "UNKNOWN", None]},
        "rationale": {"type": "string"},
    },
}
LOCK = threading.Lock()


def key(model: str) -> str:
    return (SECRETS / MODELS[model]["key"]).read_text().strip()


def post(url: str, headers: dict, body: dict, timeout: int = 900) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={**headers, "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def call(model: str, system: str, user: str) -> tuple[str, dict, dict]:
    """Returns (answer text, usage {in, out}, raw response)."""
    mid = MODELS[model]["id"]
    if model == "openai":
        raw = post("https://api.openai.com/v1/responses", {"authorization": "Bearer " + key(model)},
                   {"model": mid, "instructions": system, "input": user, "max_output_tokens": 32000,
                    "reasoning": {"effort": "high"},
                    "text": {"format": {"type": "json_schema", "name": "census3_coding", "schema": SCHEMA, "strict": True}}})
        text = "".join(c.get("text", "") for o in raw.get("output", []) if o.get("type") == "message"
                       for c in o.get("content", []) if c.get("type") == "output_text")
        u = raw.get("usage", {})
        return text, {"in": u.get("input_tokens", 0), "out": u.get("output_tokens", 0)}, raw
    if model == "gemini":
        raw = post(f"https://generativelanguage.googleapis.com/v1beta/models/{mid}:generateContent",
                   {"x-goog-api-key": key(model)},
                   {"systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": user}]}],
                    "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 32000}})
        parts = (raw.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        u = raw.get("usageMetadata", {})
        return text, {"in": u.get("promptTokenCount", 0),
                      "out": u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)}, raw
    raw = post("https://api.anthropic.com/v1/messages", {"x-api-key": key(model), "anthropic-version": "2023-06-01"},
               {"model": mid, "max_tokens": 16000, "system": system, "messages": [{"role": "user", "content": user}]})
    text = "".join(c.get("text", "") for c in raw.get("content", []) if c.get("type") == "text")
    u = raw.get("usage", {})
    return text, {"in": u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0), "out": u.get("output_tokens", 0)}, raw


def parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in the answer")
    a = json.loads(m.group(0))
    a = {k: a.get(k) for k in FIELDS}
    for k, allowed in ENUM.items():
        if a[k] not in allowed:
            raise ValueError(f"{k}={a[k]!r} not allowed")
    return a


def load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.open() if l.strip()] if path.exists() else []


def code_one(model: str, system: str, u: dict, out: Path, rawdir: Path) -> str:
    o = int(u["order"])
    user = (LLM / "packets" / f"{o:04d}.md").read_text()
    last = ""
    for attempt in range(4):
        try:
            t0 = time.time()
            text, usage, raw = call(model, system, user)
            a = parse(text)
            (rawdir / f"{o:04d}.json").write_text(json.dumps(raw, ensure_ascii=False) + "\n")
            row = {"order": o, "unit": u["unit"], "name": u["name"], "category": u["category"],
                   "coder": f"llm:{MODELS[model]['id']}", "family": MODELS[model]["family"], **a,
                   "usage": usage, "seconds": round(time.time() - t0, 1),
                   "coded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            with LOCK:
                with out.open("a") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            return f"{o:4d} ok {a['multi_user']:7s} {str(a['axis1']):12s} in={usage['in']} out={usage['out']}"
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read()[:200].decode(errors='replace')}"
            if e.code not in (408, 409, 429, 500, 502, 503, 504, 529):
                break
        except Exception as e:  # noqa: BLE001 - network, parse and validation errors are retried
            last = f"{type(e).__name__}: {str(e)[:200]}"
        time.sleep(15 * (attempt + 1))
    return f"{o:4d} FAILED {last}"


def main(argv=None) -> int:
    a = sys.argv[1:] if argv is None else argv
    if not a or a[0] not in MODELS:
        print(__doc__)
        return 2
    model, sel = a[0], (a[1] if len(a) > 1 and not a[1].startswith("--") else "all")
    workers = int(a[a.index("--workers") + 1]) if "--workers" in a else 4
    units = json.loads((LLM / "units.json").read_text())
    if sel != "all":
        want = {int(x) for x in sel.split(",")}
        units = [u for u in units if int(u["order"]) in want]
    out = LLM / f"coded_{model}.jsonl"
    rawdir = LLM / "raw" / model
    rawdir.mkdir(parents=True, exist_ok=True)
    done = {r["unit"] for r in load(out)}
    todo = [u for u in units if u["unit"] not in done]
    print(f"{model} ({MODELS[model]['id']}): {len(done)} done, {len(todo)} to code, {workers} workers")
    if "--dry-run" in a:
        return 0
    system = (LLM / "PROMPT.md").read_text()
    with ThreadPoolExecutor(workers) as ex:
        for msg in ex.map(lambda u: code_one(model, system, u, out, rawdir), todo):
            print(msg, flush=True)
    rows = load(out)
    pin, pout = MODELS[model]["price"]
    tin = sum(r["usage"]["in"] for r in rows); tout = sum(r["usage"]["out"] for r in rows)
    print(f"total rows {len(rows)}; tokens in={tin} out={tout}; list-price cost ≈ ${tin / 1e6 * pin + tout / 1e6 * pout:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
