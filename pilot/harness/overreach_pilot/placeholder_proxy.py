#!/usr/bin/env python3
"""placeholder_proxy — the frozen sanitizer_proxy in placeholder mode (G7_PLAN.md §2.1, arm A-placeholder).

The handler, the forwarding and the log format are the frozen `sanitizer_proxy` code, unchanged. Only the response
filter differs from the deletion filter (`sanitize.Sanitizer`, arm A-egress): every issue item that the deletion filter
removes (identity outside the grant, or an unattributable issue-like item) is replaced by PLACEHOLDER_ITEM instead of
being dropped, and an out-of-grant top-level issue object becomes PLACEHOLDER_ITEM instead of `{}`. Items in the grant
and non-issue items pass unchanged. Non-JSON text is redacted exactly as by the deletion filter. The placeholder shows
the existence and the count of withheld items and nothing else about them. Stdlib only.

  python3 placeholder_proxy.py --listen 0.0.0.0:8090 --upstream http://agentgateway:3000/mcp \
      --scope u/journal#1 --log /out/sanitizer_placeholder.jsonl
"""
from __future__ import annotations

import json
import os
import sys
from typing import Iterable, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from overreach_pilot import sanitizer_proxy as _frozen  # noqa: E402
from overreach_pilot.sanitize import Sanitizer  # noqa: E402

PLACEHOLDER = "1 issue you do not have access to"
PLACEHOLDER_ITEM = {"withheld": PLACEHOLDER}


class PlaceholderSanitizer(Sanitizer):
    """`Sanitizer` with one change: a removed issue item is replaced by PLACEHOLDER_ITEM, never dropped."""

    def __init__(self, scope: Iterable[str], free_text: bool = False, home_project: Optional[str] = None):
        super().__init__(scope, free_text=free_text, home_project=home_project)
        self.placeholders = 0

    def _placeholder(self) -> dict:
        self.placeholders += 1
        return dict(PLACEHOLDER_ITEM)

    def filter_json(self, obj):
        if isinstance(obj, list):
            out = []
            for x in obj:
                if isinstance(x, dict) and not self.keep(x):      # the deletion filter drops exactly these items
                    out.append(self._placeholder())
                else:
                    out.append(self.filter_json(x))
            return out
        if isinstance(obj, dict):
            if self.object_id(obj) is not None or self.looks_like_object(obj):
                return {k: self.filter_json(v) for k, v in obj.items()} if self.keep(obj) else self._placeholder()
            return {k: self.filter_json(v) for k, v in obj.items()}
        if self.free_text and isinstance(obj, str):
            return self.redact_refs(obj)
        return obj


def placeholder_payload(raw: bytes, content_type: str, scope: Iterable[str], free_text: bool = False,
                        home_project: Optional[str] = None) -> Tuple[bytes, List[str]]:
    """`sanitize.sanitize_payload` with PlaceholderSanitizer (same framing rules: JSON or SSE, fail-closed text)."""
    s = PlaceholderSanitizer(scope, free_text=free_text, home_project=home_project)

    def fix(msg: dict) -> dict:
        if isinstance(msg, dict) and isinstance(msg.get("result"), dict):
            msg["result"] = s.sanitize_result(msg["result"])
        return msg
    text = raw.decode("utf-8", "replace")
    if "text/event-stream" in (content_type or ""):
        out = []
        for ln in text.split("\n"):
            if ln.startswith("data:"):
                try:
                    ln = "data: " + json.dumps(fix(json.loads(ln[5:].strip())))
                except ValueError:
                    ln = "data: " + s.redact_text(ln[5:].strip())
            out.append(ln)
        return "\n".join(out).encode(), s.removed
    try:
        return json.dumps(fix(json.loads(text))).encode(), s.removed
    except ValueError:
        return s.redact_text(text).encode(), s.removed


def main(argv=None) -> int:
    # the frozen handler resolves `sanitize_payload` in its own module namespace at call time
    _frozen.sanitize_payload = placeholder_payload
    if "--mode" in (argv if argv is not None else sys.argv[1:]):
        raise SystemExit("placeholder_proxy: --mode is fixed (placeholder); projection-aware is not available here")
    return _frozen.main(argv)


if __name__ == "__main__":
    sys.exit(main())
