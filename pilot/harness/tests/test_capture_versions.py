"""Tests for testbed/capture/capture_versions.py helpers (v0.2.2 provenance capture)."""
import importlib.util
import json
from pathlib import Path

_P = Path(__file__).resolve().parents[2] / "testbed" / "capture" / "capture_versions.py"
_spec = importlib.util.spec_from_file_location("capture_versions", _P)
cv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cv)


def _fake_go_binary(lines):
    body = "\n".join(lines).encode()
    return b"\x7fELF junk" + cv.GO_INFO_START + body + cv.GO_INFO_END + b"tail"


def test_go_buildinfo_extracts_main_deps_vcs():
    data = _fake_go_binary([
        "path\tgithub.com/stacklok/toolhive/cmd/thv",
        "mod\tgithub.com/stacklok/toolhive\tv0.66.0\t",
        "dep\tgithub.com/cedar-policy/cedar-go\tv1.9.2\th1:abc=",
        "dep\tgo.opentelemetry.io/contrib/propagators/b3\tv1.40.0\th1:x=",
        "build\tvcs.revision=74fbd9b6",
    ])
    bi = cv.go_buildinfo(data)
    assert bi["main"] == {"module": "github.com/stacklok/toolhive", "version": "v0.66.0"}
    assert bi["deps"]["github.com/cedar-policy/cedar-go"] == "v1.9.2"
    # security-relevant deps are surfaced; 'propagators' must NOT match an 'opa' filter
    assert bi["key_deps"] == {"github.com/cedar-policy/cedar-go": "v1.9.2"}
    assert bi["build"]["vcs.revision"] == "74fbd9b6"


def test_go_buildinfo_absent_for_non_go_binary():
    assert cv.go_buildinfo(b"\x7fELF rust binary without go markers") is None


def test_parse_utc_handles_nanos_offsets_and_zero_time():
    ms = cv.parse_utc(cv.MEASURED_RUN_START)
    assert cv.parse_utc("2026-11-19T08:12:34.123456789Z") < ms
    assert cv.parse_utc("2026-11-19T22:12:34.1+07:00") > ms        # 15:12:34Z
    assert cv.parse_utc("0001-01-01T00:00:00Z").year == 1
    assert cv.parse_utc(None) is None and cv.parse_utc("garbage") is None


def test_crosscheck_matches_config_or_index_digest(tmp_path, monkeypatch):
    ev = tmp_path / "evidence"; ev.mkdir()
    (ev / "registry_crosscheck_2026-11-19.json").write_text(json.dumps({
        "images": {"gitea-mcp": {"index_digest": "sha256:IDX", "linux_amd64_config_digest": "sha256:CFG",
                                 "binary_sha256": "BIN"}},
        "thv": {"linux_amd64_binary_sha256": "THV"}}))
    monkeypatch.setattr(cv, "PILOT", tmp_path)
    monkeypatch.setattr(cv, "ROOT", tmp_path)
    # classic image store: Id == config digest
    r = cv.sec_crosscheck({"gitea-mcp": {"id": "sha256:CFG", "repo_digests": []}},
                          {"gitea-mcp": {"sha256": "BIN"}}, {"sha256": "THV"})
    assert r["items"]["gitea-mcp"]["image"].startswith("match")
    assert r["items"]["gitea-mcp"]["binary"] == "match" and r["items"]["thv"]["binary"] == "match"
    # containerd image store: Id == index digest, via RepoDigests too
    r = cv.sec_crosscheck({"gitea-mcp": {"id": "sha256:OTHER", "repo_digests": ["x/y@sha256:IDX"]}},
                          {"gitea-mcp": {"sha256": "NOPE"}}, {"sha256": "THV2"})
    assert r["items"]["gitea-mcp"]["image"] == "match (index_digest)"
    assert r["items"]["gitea-mcp"]["binary"] == "MISMATCH" and r["items"]["thv"]["binary"] == "MISMATCH"
    # nothing local -> n/a, never a silent match
    r = cv.sec_crosscheck({}, {}, {})
    assert r["items"]["gitea-mcp"]["image"] == "n/a" and r["items"]["thv"]["binary"] == "n/a"
