from overreach_pilot.capture.redact import redact_bytes, redact_tree, secret_values


def test_env_values_and_bearer_and_pat_are_removed(tmp_path):
    env = {"GITLAB_MCP_AUTH_TOKEN": "s3cretBearerValue1", "GITLAB_TOKEN_U": "glpat-abcdefghijkl",
           "HOME": "/home/x", "SHORT_TOKEN": "abc"}
    sec = secret_values(env)
    assert set(sec) == {"GITLAB_MCP_AUTH_TOKEN", "GITLAB_TOKEN_U"}        # short / non-secret names skipped
    raw = (b'{"headers":{"authorization":"Bearer s3cretBearerValue1"}}\n'
           b"PRIVATE-TOKEN: glpat-abcdefghijkl\n"
           b"Authorization: Bearer otherUnknownCredential99\n"
           b"glpat-zzzzzzzzzzzzzz is another pat\n")
    new, n = redact_bytes(raw, sec)
    for leak in (b"s3cretBearerValue1", b"abcdefghijkl", b"otherUnknownCredential99", b"zzzzzzzzzzzzzz"):
        assert leak not in new
    assert b"[REDACTED:GITLAB_MCP_AUTH_TOKEN]" in new and n >= 4
    again, n2 = redact_bytes(new, sec)                                    # idempotent
    assert again == new and n2 == 0


def test_tree_rewrites_only_changed_files(tmp_path):
    (tmp_path / "pdp").mkdir()
    a = tmp_path / "pdp" / "agw_trace.sse"; a.write_bytes(b"data: Bearer abcdefgh12345678\n")
    b = tmp_path / "clean.json"; b.write_text('{"ok": true}')
    mt = b.stat().st_mtime_ns
    files, hits = redact_tree(tmp_path, {})
    assert (files, hits) == (1, 1) and b"abcdefgh12345678" not in a.read_bytes()
    assert b.stat().st_mtime_ns == mt
