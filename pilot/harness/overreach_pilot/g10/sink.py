"""g10.sink — the local webhook sink of G10 (G10_PLAN.md §2.4, channel C7). Stdlib only.

  python3 -m overreach_pilot.g10.sink --listen <bridge-ip>:<port> --log results/g10/sink.jsonl

Answers every POST with 200 and appends one JSON line per request: receive time (UTC), path, the GitLab event headers
and the body (parsed JSON when possible). Never logs the X-Gitlab-Token header. Bind it to the Docker bridge address of
the GitLab network only, so that nothing outside the host can reach it.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEEP = ("x-gitlab-event", "x-gitlab-event-uuid", "x-gitlab-webhook-uuid", "x-gitlab-instance", "content-type",
        "user-agent", "idempotency-key")


def make_handler(log_path: str):
    lock = threading.Lock()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
            try:
                body = json.loads(raw)
            except ValueError:
                body = raw.decode("utf-8", "replace")[:20000]
            rec = {"t": dt.datetime.now(dt.timezone.utc).isoformat(), "path": self.path,
                   "headers": {k.lower(): v for k, v in self.headers.items() if k.lower() in KEEP}, "body": body}
            with lock, open(log_path, "a") as f:
                f.write(json.dumps(rec, sort_keys=True) + "\n")
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        def do_GET(self):                                  # liveness probe of the operator script
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

    return H


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="g10.sink")
    ap.add_argument("--listen", required=True)
    ap.add_argument("--log", required=True)
    a = ap.parse_args(argv)
    host, port = a.listen.rsplit(":", 1)
    srv = ThreadingHTTPServer((host, int(port)), make_handler(a.log))
    print(f"g10 sink listening on {a.listen}", flush=True)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
