"""Tests for pilot/evidence/upstream/upstream_snapshot.py (upstream source evidence)."""
import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest

_P = Path(__file__).resolve().parents[2] / "evidence" / "upstream" / "upstream_snapshot.py"
_spec = importlib.util.spec_from_file_location("upstream_snapshot", _P)
us = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(us)


def _git(cwd, *a):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@t", GIT_AUTHOR_DATE="2026-01-01T00:00:00Z",
               GIT_COMMITTER_DATE="2026-01-01T00:00:00Z")
    return subprocess.run(["git", *a], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture()
def repo(tmp_path):
    r = tmp_path / "up"
    r.mkdir()
    _git(r, "init", "-q")
    (r / "pkg").mkdir()
    (r / "pkg" / "authz.go").write_text("package authz\n// arg_issue_number\n")
    (r / "run.sh").write_text("#!/bin/sh\necho hi\n")
    (r / "run.sh").chmod(0o755)
    (r / "a-b").write_text("dash sorts before dir 'a'\n")
    (r / "a").mkdir()
    (r / "a" / "x").write_text("x\n")
    (r / "crlf.txt").write_bytes(b"line\r\n")
    (r / ".gitattributes").write_text("secret.txt export-ignore\n*.txt text eol=crlf\n")
    (r / "secret.txt").write_text("kept verbatim despite export-ignore\n")
    os.symlink("pkg/authz.go", r / "link")
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "-m", "c")
    return r, _git(r, "rev-parse", "HEAD"), _git(r, "rev-parse", "HEAD^{tree}")


def _make(repo, out, **kw):
    r, commit, _ = repo
    args = ["make", "--git-dir", str(r / ".git"), "--commit", commit, "--name", "up", "--out", str(out),
            "--meta", json.dumps({"version": "1"}), "--excerpt", "pkg/authz.go"]
    if "split_mb" in kw:
        args += ["--split-mb", str(kw["split_mb"])]
    assert us.main(args) == 0


def test_make_verify_roundtrip_matches_upstream_tree(repo, tmp_path):
    _, commit, tree = repo
    out = tmp_path / "snap"
    _make(repo, out)
    src = json.loads((out / "SOURCE.json").read_text())
    assert src["commit"] == commit and src["tree"] == tree
    assert us.verify_dir(out) == []                      # archive hashes back to the git tree
    assert (out / "excerpts" / "pkg" / "authz.go").read_text().startswith("package authz")


def test_archive_is_deterministic(repo, tmp_path):
    _make(repo, tmp_path / "s1")
    _make(repo, tmp_path / "s2")
    a = json.loads((tmp_path / "s1" / "SOURCE.json").read_text())["archive"]["sha256"]
    b = json.loads((tmp_path / "s2" / "SOURCE.json").read_text())["archive"]["sha256"]
    assert a == b


def test_split_parts_roundtrip(repo, tmp_path):
    out = tmp_path / "snap"
    _make(repo, out, split_mb=0.0002)                    # ~200 B parts
    src = json.loads((out / "SOURCE.json").read_text())
    assert len(src["archive"]["parts"]) > 1
    assert us.verify_dir(out) == []


def test_tampered_archive_fails(repo, tmp_path):
    out = tmp_path / "snap"
    _make(repo, out)
    p = out / "source.tar.gz"
    b = bytearray(p.read_bytes())
    b[len(b) // 2] ^= 0xFF
    p.write_bytes(bytes(b))
    errs = us.verify_dir(out)
    assert any("sha256 mismatch" in e for e in errs)


def test_rebuilt_archive_with_changed_file_fails_tree_check(repo, tmp_path):
    """Even if someone re-computes the sha256 fields, a changed file breaks the git tree hash."""
    import gzip, hashlib, io, tarfile
    out = tmp_path / "snap"
    _make(repo, out)
    src = json.loads((out / "SOURCE.json").read_text())
    old = gzip.decompress((out / "source.tar.gz").read_bytes())
    buf = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(old)) as tin, tarfile.open(fileobj=buf, mode="w") as tout:
        for m in tin.getmembers():
            data = tin.extractfile(m).read() if m.isfile() else None
            if m.name == "up/pkg/authz.go":
                data = b"package authz\n// patched\n"
                m.size = len(data)
            tout.addfile(m, io.BytesIO(data) if data is not None else None)
    blob = gzip.compress(buf.getvalue(), mtime=0)
    (out / "source.tar.gz").write_bytes(blob)
    h = hashlib.sha256(blob).hexdigest()
    src["archive"]["sha256"] = h
    src["archive"]["parts"] = [{"file": "source.tar.gz", "sha256": h, "bytes": len(blob)}]
    (out / "SOURCE.json").write_text(json.dumps(src))
    errs = us.verify_dir(out)
    assert any("TREE MISMATCH" in e for e in errs)


def test_edited_excerpt_fails(repo, tmp_path):
    out = tmp_path / "snap"
    _make(repo, out)
    (out / "excerpts" / "pkg" / "authz.go").write_text("edited\n")
    assert any("excerpt differs" in e for e in us.verify_dir(out))
