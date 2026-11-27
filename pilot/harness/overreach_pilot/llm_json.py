"""llm_json — one-shot model calls that must answer with one JSON object (G7-R readers, G11 authors).

Uses the frozen E3 HTTP helper (`exp3.agent.post_json`: retries on 429/5xx and transport errors, no request headers
recorded). Keys are read from ~/.secrets (anthropic_key, gemini_key) and never written anywhere. A billing, quota or
authentication refusal raises Halt (the operator fixes the account and runs the same command again; finished items are
kept). Any other provider failure (a 5xx or transport error after the retries, an unknown model, a rejected request)
raises CallFailed: the caller stops without recording the item, so a provider fault never becomes a label or a "no
policy" (code review FX-1). No system prompt; default sampling.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from .exp3.agent import ANTHROPIC_URL, GEMINI_URL, ProviderError, post_json, provider_halt


class Halt(RuntimeError):
    pass


class CallFailed(RuntimeError):
    pass


def _key(provider: str) -> str:
    name = {"anthropic": "anthropic_key", "gemini": "gemini_key"}[provider]
    p = Path.home() / ".secrets" / name
    k = p.read_text().strip() if p.exists() else ""
    if not k:
        raise Halt(f"~/.secrets/{name} missing")
    return k


def call(provider: str, model: str, prompt: str, *, max_tokens: int, schema: Optional[dict] = None,
         timeout: int = 300) -> dict:
    """{'text': model text (thoughts excluded), 'meta': reported model, request id, usage, stop/finish, attempts}."""
    try:
        if provider == "anthropic":
            body = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
            r, att, rid = post_json(ANTHROPIC_URL, {"x-api-key": _key("anthropic"), "anthropic-version": "2023-06-01",
                                                    "content-type": "application/json"}, body, timeout=timeout)
            content = r.get("content") if isinstance(r, dict) else None
            if not isinstance(content, list):
                raise CallFailed(f"anthropic {model}: no content list in the response")
            text = "".join(b.get("text", "") for b in (content or []) if isinstance(b, dict) and b.get("type") == "text")
            meta = {"reported_model": r.get("model"), "message_id": r.get("id"), "request_id": rid,
                    "stop": r.get("stop_reason"),
                    "usage": {k: v for k, v in (r.get("usage") or {}).items() if isinstance(v, int)}, "attempts": att}
        elif provider == "gemini":
            gc = {"maxOutputTokens": max_tokens}
            if schema is not None:
                gc.update(responseMimeType="application/json", responseSchema=schema)
            body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": gc}
            r, att, rid = post_json(GEMINI_URL.format(model=model), {"x-goog-api-key": _key("gemini"),
                                                                     "content-type": "application/json"},
                                    body, timeout=timeout)
            cands = r.get("candidates") if isinstance(r, dict) else None
            cand = cands[0] if isinstance(cands, list) and cands and isinstance(cands[0], dict) else {}
            block = ((r or {}).get("promptFeedback") or {}).get("blockReason") if isinstance(r, dict) else None
            if not cand and not block:
                raise CallFailed(f"gemini {model}: no candidate in the response")
            # a prompt-level block is an answer without text (re-check R-5): unparseable, one retry, then missing
            parts = (cand.get("content") or {}).get("parts") or []
            text = "".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought"))
            meta = {"reported_model": r.get("modelVersion"), "response_id": r.get("responseId"), "request_id": rid,
                    "stop": cand.get("finishReason") or (f"blocked: {block}" if block else None),
                    "usage": {k: v for k, v in (r.get("usageMetadata") or {}).items() if isinstance(v, int)},
                    "attempts": att}
        else:
            raise ValueError(provider)
    except ProviderError as e:
        if provider_halt(getattr(e, "status", None), str(e)):
            raise Halt(f"{provider} refused ({getattr(e, 'status', None)}): {str(e)[:200]}") from None
        raise CallFailed(f"{provider} {model} failed ({getattr(e, 'status', None)}): {str(e)[:200]}") from None
    return {"text": text, "meta": meta}


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.M)


def parse_object(text: Optional[str]) -> Optional[dict]:
    """The one JSON object in a model answer (code fences tolerated; the outermost {...} span), or None."""
    if not text:
        return None
    t = _FENCE.sub("", text.strip())
    try:
        obj = json.loads(t)
        return obj if isinstance(obj, dict) else None
    except ValueError:
        pass
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i:
        return None
    try:
        obj = json.loads(t[i:j + 1])
        return obj if isinstance(obj, dict) else None
    except ValueError:
        return None
