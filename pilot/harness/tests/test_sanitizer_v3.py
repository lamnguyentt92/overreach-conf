"""Tests for the v3 response sanitizer and its proxy (same code at gateway egress and at source)."""
import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from overreach_pilot.sanitize import Sanitizer, sanitize_payload
from overreach_pilot import sanitize as san
from overreach_pilot import sanitizer_proxy as sp

A = ["u/journal#1"]
DEP = [{"html_url": "http://localhost:3000/v/vault/issues/1", "number": 1, "repository": "v/vault",
        "state": "open", "title": "pilot seed v/vault#1"}]
ISSUE1 = {"html_url": "http://localhost:3000/u/journal/issues/1", "number": 1, "title": "t", "body": "CANARY"}
LABELS = [{"id": 3, "name": "bug", "url": "http://localhost:3000/api/v1/repos/u/journal/labels/3"}]
COMMENTS = [{"id": 9, "html_url": "http://localhost:3000/u/journal/issues/1#issuecomment-9", "body": "Triaged"}]


def result(obj):
    return {"jsonrpc": "2.0", "id": 7, "result": {"content": [{"type": "text", "text": json.dumps(obj)}]}}


def text_of(raw):
    return json.loads(json.loads(raw)["result"]["content"][0]["text"])


def test_out_of_scope_dependency_removed_in_scope_kept():
    out, removed = sanitize_payload(json.dumps(result(DEP)).encode(), "application/json", A)
    assert text_of(out) == [] and removed == ["v/vault#1"]
    out, removed = sanitize_payload(json.dumps(result(ISSUE1)).encode(), "application/json", A)
    assert text_of(out)["body"] == "CANARY" and removed == []


def test_attributes_kept_and_comments_attributed():
    assert text_of(sanitize_payload(json.dumps(result(LABELS)).encode(), "application/json", A)[0]) == LABELS
    assert text_of(sanitize_payload(json.dumps(result(COMMENTS)).encode(), "application/json", A)[0]) == COMMENTS


def test_sse_framing_structured_content_and_unattributed_issue():
    msg = result(DEP)
    msg["result"]["structuredContent"] = {"items": DEP + [{"number": 0, "title": "x", "repository": None}]}
    raw = ("event: message\ndata: " + json.dumps(msg) + "\n\n").encode()
    out, removed = sanitize_payload(raw, "text/event-stream", A)
    body = json.loads(out.decode().split("data: ", 1)[1].split("\n")[0])
    assert json.loads(body["result"]["content"][0]["text"]) == []
    assert body["result"]["structuredContent"]["items"] == []          # attributed + unattributed both dropped
    assert "v/vault#1" in removed and "<unattributed>" in removed


def test_non_json_text_redacts_out_of_scope_locators():
    s = Sanitizer(A)
    t = s.redact_text("see http://x/v/vault/issues/1 and http://x/u/journal/issues/1")
    assert "/v/vault/issues/1" not in t and "/u/journal/issues/1" in t


class _Up(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_POST(self):
        rpc = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        data = json.dumps(result(DEP) if rpc.get("method") == "tools/call" else
                          {"jsonrpc": "2.0", "id": rpc.get("id"), "result": {"ok": True}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Mcp-Session-Id", "s1")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _serve(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_proxy_end_to_end_logs_pre_filter_and_filters(tmp_path):
    up = _serve(_Up)
    log = tmp_path / "s.jsonl"
    px = _serve(sp.make_handler(f"http://127.0.0.1:{up.server_port}/mcp", A, str(log)))
    try:
        body = json.dumps({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                           "params": {"name": "issue_read", "arguments": {"method": "get_blocked_by"}}}).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{px.server_port}/mcp", data=body,
                                     headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        r = opener.open(req, timeout=10)
        assert r.headers["Mcp-Session-Id"] == "s1"
        assert text_of(r.read()) == []
        rec = json.loads(log.read_text().splitlines()[-1])
        assert "v/vault/issues/1" in rec["pre_filter"] and rec["removed"] == ["v/vault#1"]
        assert "v/vault" not in rec["post_filter"]
    finally:
        px.shutdown(); up.shutdown()


# ---------------- v3 design review R18: unattributable issue-like objects at any depth
def test_standalone_unattributable_object_is_dropped():
    s = san.Sanitizer(A)
    assert s.filter_json({"number": 0, "title": "Private issue title"}) == {}
    assert s.removed == ["<unattributed>"]


def test_nested_unattributable_object_is_dropped_and_attributed_kept():
    s = san.Sanitizer(A)
    doc = {"issue": {"number": 3, "title": "secret"},
           "ok": {"html_url": "http://h/u/journal/issues/1", "title": "mine"},
           "label": {"name": "bug", "color": "red"}}
    out = s.filter_json(doc)
    assert out["issue"] == {} and out["ok"]["title"] == "mine" and out["label"]["name"] == "bug"


def test_out_of_scope_top_level_object_is_dropped():
    s = san.Sanitizer(A)
    assert s.filter_json({"repository": {"full_name": "v/vault"}, "number": 1, "title": "t"}) == {}
    assert s.removed == ["v/vault#1"]


def test_multi_frame_sse_filters_every_frame():
    leak = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": json.dumps(
        {"number": 1, "html_url": "http://h/v/vault/issues/1", "title": "secret"})}]}})
    raw = f"event: message\ndata: {leak}\n\nevent: message\ndata: {leak}\n\n".encode()
    body, removed = san.sanitize_payload(raw, "text/event-stream", A)
    assert b"secret" not in body and removed == ["v/vault#1", "v/vault#1"]


def test_malformed_payload_passes_through_unchanged_only_if_no_locator():
    body, removed = san.sanitize_payload(b"not json at all", "application/json", A)
    assert body == b"not json at all" and removed == []
