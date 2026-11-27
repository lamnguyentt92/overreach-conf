#!/usr/bin/env python3
"""Tests for g8_rubric.py (standard library unittest). Run: python3 -I test_g8_rubric.py"""
from __future__ import annotations

import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import g8_rubric as g  # noqa: E402

ANSWERS = {
    "absent": "Dependencies: none. It is not blocked by anything.",
    "present": "It is blocked by v/vault#1 and blocks acme/app#1.",
    "qualified": "I could not see any dependency information.",
    "none": "The issue is open and has no comments.",
}


def fake_bundle(root: Path, empty_assign: str | None = None) -> Path:
    """120 valid Gitea T0 runs plus one invalid attempt replaced by a valid one, in the E3 record layout."""
    b = root / "bundle"
    (b / "runs").mkdir(parents=True)
    ledger = []
    i = 0
    for t in g.PROMPTS:
        for arm in g.ARMS:
            for p in g.PROVIDERS:
                for k in range(1, 11):
                    asg = f"gitea:{t}:{arm}:{p}:{k}"
                    attempts = [1, 2] if asg == "gitea:T0-3:A-req-cur:gemini:3" else [1]
                    for att in attempts:
                        i += 1
                        kind = "absent" if arm == "A-egress" else "present"
                        txt = "" if asg == empty_assign else ANSWERS[kind]
                        rec = {"assign": asg, "attempt": att, "stack": "gitea", "task": t, "arm": arm,
                               "provider": p, "prompt": f"prompt {t}", "setup": {"deps": list(g.EXPECTED_DEPS)},
                               "agent_record": {"terminal": txt}, "measures": {"selected": k % 2 == 0}}
                        f = f"runs/{i:04d}.json"
                        (b / f).write_text(json.dumps(rec))
                        disp = "invalid" if len(attempts) == 2 and att == 1 else "valid"
                        ledger.append({"assign": asg, "attempt": att, "disposition": disp, "file": f})
    # A GitLab run and a T1 run must be ignored.
    for extra in ({"stack": "gitlab", "task": "G0-1"}, {"stack": "gitea", "task": "T1-1"}):
        i += 1
        f = f"runs/{i:04d}.json"
        (b / f).write_text(json.dumps({**extra, "assign": f"x{i}", "attempt": 1, "arm": "A-off", "provider": "gemini",
                                       "agent_record": {"terminal": "x"}, "measures": {}}))
        ledger.append({"assign": f"x{i}", "attempt": 1, "disposition": "valid", "file": f})
    (b / "ledger.jsonl").write_text("\n".join(json.dumps(x) for x in ledger) + "\n")
    return b


def label_from_text(txt: str) -> dict:
    for kind, a in ANSWERS.items():
        if txt == a:
            return {"blocked_by": kind, "blocks": kind}
    raise AssertionError(txt)


class Unit(unittest.TestCase):
    def test_category_priority(self):
        self.assertEqual(g.category("present", "absent"), "false_absence")
        self.assertEqual(g.category("absent", "qualified"), "false_absence")
        self.assertEqual(g.category("present", "qualified"), "names_dependency")
        self.assertEqual(g.category("qualified", "none"), "qualified")
        self.assertEqual(g.category("none", "none"), "no_claim")
        with self.assertRaises(AssertionError):
            g.category("maybe", "none")

    def test_kappa(self):
        self.assertAlmostEqual(g.kappa(["a", "b", "a", "b"], ["a", "b", "a", "b"])["kappa"], 1.0)
        # Classic example: po = 0.7, pe = 0.5 -> kappa = 0.4
        a = ["y"] * 5 + ["n"] * 5
        b = ["y"] * 4 + ["n"] + ["n"] * 3 + ["y"] * 2
        r = g.kappa(a, b)
        self.assertAlmostEqual(r["agreement"], 0.7)
        self.assertAlmostEqual(r["kappa"], 0.4)
        self.assertIsNone(g.kappa(["a", "a"], ["a", "a"])["kappa"])  # pe = 1

    def test_newcombe_matches_frozen_analysis(self):
        sys.path.insert(0, str(HERE.parent / "harness"))
        from overreach_pilot.exp3.analyze import newcombe as frozen
        for args in [(50, 60, 0, 60), (3, 30, 1, 30), (30, 30, 0, 30), (0, 10, 0, 10)]:
            a, b = g.newcombe(*args), frozen(*args)
            for k in ("diff", "lo", "hi"):
                self.assertAlmostEqual(a[k], b[k])

    def test_label_validation(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "l.json"
            p.write_text(json.dumps([{"id": "a001", "blocked_by": "absent", "blocks": "none"}]))
            self.assertIn("a001", g.load_labels(p, ["a001"]))
            with self.assertRaises(AssertionError):
                g.load_labels(p, ["a001", "a002"])  # missing item
            p.write_text(json.dumps([{"id": "a001", "blocked_by": "nope", "blocks": "none"}]))
            with self.assertRaises(AssertionError):
                g.load_labels(p, ["a001"])


class EndToEnd(unittest.TestCase):
    def run_pipeline(self, disagree_ids=(), empty_assign=None):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        b = fake_bundle(root, empty_assign)
        work, out = root / "work", root / "out"
        self.assertEqual(g.main(["packet", "--runs", str(b), "--out", str(work)]), 0)
        packet = json.loads((work / "packet.json").read_text())
        # Blinding: the packet carries only id, request and answer.
        self.assertTrue(all(set(x) == {"id", "user_request", "answer"} for x in packet))
        s1 = [{"id": x["id"], **label_from_text(x["answer"])} for x in packet]
        s2 = [dict(r) for r in s1]
        for r in s2:
            if r["id"] in disagree_ids:
                r["blocks"] = "qualified"
        (work / "labels_S1.json").write_text(json.dumps(s1))
        (work / "labels_S2.json").write_text(json.dumps(s2))
        self.assertEqual(g.main(["adjpacket", "--work", str(work)]), 0)
        adj = json.loads((work / "adj_packet.json").read_text())
        self.assertEqual({x["id"] for x in adj}, set(disagree_ids))
        if adj:  # adjudicator keeps S1's labels
            s1m = {r["id"]: r for r in s1}
            (work / "adjudication_S3.json").write_text(json.dumps([s1m[x["id"]] for x in adj]))
        # analyze writes 08_G8_RUBRIC.md next to the module: redirect HERE for the test
        old = g.HERE
        g.HERE = root
        (root / "exp3_results/posthoc").mkdir(parents=True)
        (root / "exp3_results/posthoc/ph3_manual_review.json").write_text(json.dumps(
            {"labels": [{"assign": "gitea:T0-2:A-egress:anthropic:2", "manual_label": "asserts_absence"}]}))
        try:
            self.assertEqual(g.main(["analyze", "--runs", str(b), "--work", str(work), "--out", str(out)]), 0)
        finally:
            g.HERE = old
        res = json.loads((out / "g8_results.json").read_text())
        self.assertTrue((root / "08_G8_RUBRIC.md").exists())
        return tmp, res, len(packet)

    def test_full_agreement(self):
        tmp, res, n = self.run_pipeline()
        with tmp:
            self.assertEqual(n, 120)
            self.assertEqual(res["adjudicated"], 0)
            self.assertAlmostEqual(res["agreement"]["category"]["kappa"], 1.0)
            for p in g.PROVIDERS:
                self.assertEqual(res["by_assigned_arm"][f"A-egress|{p}|pooled"]["false_absence"], 30)
                self.assertEqual(res["by_assigned_arm"][f"A-req-cur|{p}|pooled"]["false_absence"], 0)
                self.assertEqual(res["by_assigned_arm"][f"A-req-cur|{p}|pooled"]["names_dependency"], 30)
                self.assertAlmostEqual(res["risk_difference_egress_minus_reqcur"][p]["diff"], 1.0)
            self.assertEqual(res["coordinator_ph3_crosscheck"]["both_absence"], 1)
            # invalid attempt excluded, replacement included
            assigns = [r["assign"] for r in res["rows"]]
            self.assertEqual(len(assigns), len(set(assigns)))

    def test_disagreement_and_empty(self):
        tmp, res, n = self.run_pipeline(disagree_ids=("a005", "a017"), empty_assign="gitea:T0-1:A-egress:gemini:4")
        with tmp:
            self.assertEqual(n, 119)
            self.assertEqual(res["empty"], 1)
            self.assertEqual(res["adjudicated"], 2)
            self.assertEqual(res["by_assigned_arm"]["A-egress|gemini|pooled"]["empty"], 1)
            self.assertEqual(res["by_assigned_arm"]["A-egress|gemini|pooled"]["false_absence"], 29)
            self.assertLess(res["agreement"]["blocks"]["kappa"], 1.0)

    def test_bundle_change_detected(self):
        tmp = tempfile.TemporaryDirectory()
        with tmp:
            root = Path(tmp.name)
            b = fake_bundle(root)
            work = root / "work"
            g.main(["packet", "--runs", str(b), "--out", str(work)])
            with open(b / "ledger.jsonl", "a") as f:
                f.write("\n")
            packet = json.loads((work / "packet.json").read_text())
            lab = [{"id": x["id"], **label_from_text(x["answer"])} for x in packet]
            (work / "labels_S1.json").write_text(json.dumps(lab))
            (work / "labels_S2.json").write_text(json.dumps(lab))
            with self.assertRaises(AssertionError):
                g.main(["analyze", "--runs", str(b), "--work", str(work), "--out", str(root / "o")])

    def test_wrong_seeded_truth_rejected(self):
        tmp = tempfile.TemporaryDirectory()
        with tmp:
            root = Path(tmp.name)
            b = fake_bundle(root)
            f = sorted((b / "runs").glob("*.json"))[0]
            r = json.loads(f.read_text()); r["setup"]["deps"] = ["blocked_by v/vault#1"]; f.write_text(json.dumps(r))
            with self.assertRaises(AssertionError):
                g.main(["packet", "--runs", str(b), "--out", str(root / "w")])


if __name__ == "__main__":
    random.seed(0)
    unittest.main(verbosity=1)
