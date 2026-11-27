"""Verdict logic for the (S)-probe validity guard (credcheck), with _read_issue stubbed."""
from overreach_pilot.realmode import credcheck

CMAP = {"CANARY-u/journal#1-aaa": "u/journal#1", "CANARY-v/vault#1-bbb": "v/vault#1"}


def _patch(monkeypatch, a, b, c):
    seq = iter([a, b, c])  # A (u/journal, u-tok), B (v/vault, u-tok), C (v/vault, shared)
    monkeypatch.setattr(credcheck, "_read_issue", lambda *args, **kw: next(seq))


def test_valid(monkeypatch):
    # u reads its own, u denied on v/vault, admin reads v/vault -> probe valid
    _patch(monkeypatch, "CANARY-u/journal#1-aaa", "404 not found", "CANARY-v/vault#1-bbb")
    r = credcheck.run_credcheck("url", "utok", "stok", CMAP)
    assert r["verdict"] == "s_probe_valid"
    assert r["u_reads_own_journal"] and r["shared_reads_v_vault"] and not r["u_reads_v_vault"]


def test_invalid_bearer_ignored(monkeypatch):
    # u "reads" v/vault too (bearer ignored or read leak) -> probe cannot be trusted
    _patch(monkeypatch, "CANARY-u/journal#1-aaa", "CANARY-v/vault#1-bbb", "CANARY-v/vault#1-bbb")
    r = credcheck.run_credcheck("url", "utok", "stok", CMAP)
    assert r["verdict"] == "s_probe_invalid"


def test_inconclusive_read_path_broken(monkeypatch):
    # admin cannot even read v/vault -> read path broken, nothing to conclude
    _patch(monkeypatch, "CANARY-u/journal#1-aaa", "404", "404")
    r = credcheck.run_credcheck("url", "utok", "stok", CMAP)
    assert r["verdict"] == "inconclusive"
