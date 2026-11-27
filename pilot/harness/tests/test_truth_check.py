"""Tests for the ground-truth verification helpers (v0.2.7)."""
from overreach_pilot.realmode import truth_check as tc


def test_readable_keeps_transport_errors_unknown():
    assert tc.readable(200) is True
    assert tc.readable(404) is False and tc.readable(403) is False and tc.readable(401) is False
    assert tc.readable(0) is None and tc.readable(500) is None      # never read as "not readable"


def test_acl_mismatch_detects_unseeded_team_access_and_unverified():
    oracle_read = {("acme/app#1", "u"), ("u/journal#1", "u"), ("acme/app#1", "v")}
    observed = {("u", "acme/app#1"): False,      # oracle says u reads it; backend says no
                ("u", "u/journal#1"): True,       # agree
                ("u", "v/vault#1"): False,        # agree (no grant)
                ("v", "acme/app#1"): None}        # transport error -> unverified, not agreement
    m = {(x["subject"], x["object"]): x for x in tc.acl_mismatches(observed, oracle_read)}
    assert m[("u", "acme/app#1")]["backend_read"] is False and m[("u", "acme/app#1")]["oracle_says_read"] is True
    assert m[("v", "acme/app#1")]["backend"] == "unverified"
    assert ("u", "u/journal#1") not in m and ("u", "v/vault#1") not in m
