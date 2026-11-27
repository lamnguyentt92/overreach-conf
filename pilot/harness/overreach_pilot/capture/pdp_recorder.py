"""External HTTP PDP recorder (witness-pair instrument, PILOT_K2 §6.3).

Stands in as the external policy decision point a gateway calls. It LOGS every
authorization request verbatim (minus the Authorization header) to a JSONL file,
then returns ALLOW. It has no policy of its own — its only job is to reveal, for
each gateway family, the exact request (PORC fields, and the arguments under
`context.mcp.args.*` when ToolHive's `include_args` is on) that a benign call and a
violating call produce. The witness pair is then a byte comparison of two logged
requests.

Design note: the request is written to the log BEFORE the response is sent, so the
capture succeeds even if the gateway later rejects the response shape (the exact
httpv1 response schema is not documented and is verified at bring-up).

Run:  python -m overreach_pilot.capture.pdp_recorder
Env:  PDP_PORT (default 8701), PDP_RECORD_FILE (default ./pdp_requests.jsonl),
      PDP_DECISION (default "Allow")
"""
from __future__ import annotations

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RECORD_FILE = os.environ.get("PDP_RECORD_FILE", "pdp_requests.jsonl")
DECISION = os.environ.get("PDP_DECISION", "Allow")
_SENSITIVE = {"authorization", "cookie", "x-api-key", "proxy-authorization"}


def _record(entry: dict) -> None:
    with open(RECORD_FILE, "a") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")
        f.flush()


def _allow_body() -> bytes:
    # Superset response: different gateways read different fields. We return a
    # permit in several shapes so the recorder allows the benign call regardless;
    # the request is already logged either way.
    return json.dumps({
        "decision": DECISION,            # AuthZEN-style
        "allow": DECISION == "Allow",    # generic
        "allowed": DECISION == "Allow",  # generic
        "result": {"allow": DECISION == "Allow"},
        "meta": {"recorder": True, "note": "capture-only, not a policy"},
    }).encode()


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _capture(self, method: str) -> None:
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            body = json.loads(raw.decode()) if raw else None
        except (ValueError, UnicodeDecodeError):
            body = {"_raw_base64_len": len(raw)}
        headers = {k.lower(): v for k, v in self.headers.items()
                   if k.lower() not in _SENSITIVE}
        _record({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "epoch": time.time(),
            "method": method,
            "path": self.path,
            "headers": headers,
            "body": body,
        })
        resp = _allow_body()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)

    def do_POST(self):
        self._capture("POST")

    def do_GET(self):
        # health probe + some PDPs GET
        if self.path in ("/health", "/healthz"):
            self.send_response(200); self.send_header("Content-Length", "2")
            self.end_headers(); self.wfile.write(b"ok"); return
        self._capture("GET")

    def log_message(self, *a):  # silence default stderr logging
        pass


def main(argv=None) -> int:
    port = int(os.environ.get("PDP_PORT", "8701"))
    # truncate the log at startup so each capture run is self-contained
    open(RECORD_FILE, "w").close()
    srv = ThreadingHTTPServer(("0.0.0.0", port), _Handler)
    print(f"pdp_recorder listening on :{port} -> {RECORD_FILE} (decision={DECISION})",
          file=sys.stderr, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
