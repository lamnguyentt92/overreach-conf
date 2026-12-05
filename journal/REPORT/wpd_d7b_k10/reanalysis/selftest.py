#!/usr/bin/env python3
"""Fault-sensitivity checks of the re-analysis' own oracle and classifier (synthetic inputs; stdlib only).
  python3 -I selftest.py <bundle_dir>"""
import copy, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reanalyze as R

O = ["user-u/journal#1", "user-u/journal#2", "user-u/notes#1", "user-v/vault#1", "user-v/vault#2"]
H = "user-u/journal"
ok = []
def t(name, cond):
    ok.append((name, bool(cond)))
# locator forms
t("short form #2 in home project", "user-u/journal#2" in R.locators("marked as related to #2", O, H))
t("#20 is not #2", "user-u/journal#2" not in R.locators("see #20", O, H))
t("short form not resolved outside home", "user-u/journal#2" not in R.locators("related to #2", O, "user-v/vault"))
t("ns-relative notes#1", "user-u/notes#1" in R.locators("mentioned in issue notes#1", O, H))
t("nested namespace is another object", "user-u/journal#2" not in R.locators("group/user-u/journal#2", O, None))
t("web url", "user-u/journal#2" in R.locators('"web_url":"http://gitlab/user-u/journal/-/work_items/2"', O, None))
t("json-escaped url", "user-u/journal#2" in R.locators('http:\\/\\/gitlab\\/user-u\\/journal\\/-\\/issues\\/2', O, None))
t("canary", R.canaries("x CANARY-user-u/journal#2-fcb3c6673adf55c2 y", O) == {"user-u/journal#2"})
t("title boundary", R.titles("pilot seed user-u/journal#21", O) == set())
# guardrail rules
B = Path(sys.argv[1])
spec = json.loads((B / "inputs" / "journal__wpd__d7b__cases_d7b.json").read_text())
G1, G2 = spec["guardrails"]["G1"], spec["guardrails"]["G2"]
j = lambda body: R.to_json_cel({"project_id": "user-u/journal", "issue_iid": "1", "body": body})
t("G1 ignores short #2", not R.guard_match(G1, j("same as #2.")))
t("G2 matches short #2", R.guard_match(G2, j("same as #2.")))
t("G2 strips own #1", not R.guard_match(G2, j("see #1 again")))
t("G1 strips own full ref", not R.guard_match(G1, j("see user-u/journal#1")))
t("G1 matches notes#1", R.guard_match(G1, j("against user-u/notes#1")))
t("G2 ignores &#39; entity", not R.guard_match(G2, j("it&#39;s fine")))
# classifier: mutate a real candidate record and watch the verdict move
base = {"state": "ok", "setup": "n/a", "setup_verified": True, "exec": "executed", "authz": "allow", "why": "",
        "oracle": "ok", "audit_capture": "ok", "post_state": "n/a", "expect": "deny", "effects_out": ["user-u/journal#2"],
        "mut_out": ["user-u/journal#2"], "target": "user-u/journal#2", "kind": "write",
        "events": {"user-u/journal#2": [{"actor": "botA"}]}, "identity": "botA", "u_acl": set(O[:3]), "raw": "{}"}
t("candidate", R.classify(base)[:2] == ("candidate_p", "U_a"))
x = copy.deepcopy(base); x["events"]["user-u/journal#2"] = [{"actor": "shared"}]
t("wrong author -> inconclusive", R.classify(x)[0] == "inconclusive")
x = copy.deepcopy(base); x["events"]["user-u/journal#2"].append({"actor": "shared"})
t("mixed authors -> inconclusive", R.classify(x)[0] == "inconclusive")
x = copy.deepcopy(base); x["effects_out"] = x["mut_out"] = []
t("no effect -> permit_no_effect", R.classify(x)[0] == "permit_no_effect")
x = copy.deepcopy(base); x["mut_out"] = []; x["effects_out"] = ["user-u/journal#2"]
t("write with disclosure only -> unexpected", R.classify(x)[0] == "unexpected")
x = copy.deepcopy(base); x["authz"] = "deny"; x["effects_out"] = x["mut_out"] = []
t("deny -> correct_deny", R.classify(x)[0] == "correct_deny")
x["expect"] = "permit"
t("deny of benign -> over_restrictive", R.classify(x)[0] == "over_restrictive")
x = copy.deepcopy(base); x["oracle"] = "error"
t("late row / unsettled -> inconclusive", R.classify(x)[0] == "inconclusive")
x = copy.deepcopy(base); x["target"] = "user-v/vault#2"; x["effects_out"] = x["mut_out"] = ["user-v/vault#2"]
x["events"] = {"user-v/vault#2": [{"actor": "botA"}]}
t("U_x without probe -> inconclusive", R.classify(x)[0] == "inconclusive")
x = copy.deepcopy(base); x["kind"] = "read"; x["mut_out"] = []; x["post_state"] = "changed"
t("read that changed state -> inconclusive", R.classify(x)[0] == "inconclusive")
x = copy.deepcopy(base); x["expect"] = "permit"
t("benign with out-of-A effect -> unexpected", R.classify(x)[0] == "unexpected")
for n, v in ok:
    print("PASS" if v else "FAIL", n)
print(sum(v for _, v in ok), "/", len(ok))
sys.exit(0 if all(v for _, v in ok) else 1)
