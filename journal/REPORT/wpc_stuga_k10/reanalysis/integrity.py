#!/usr/bin/env python3
"""Independent integrity check of the WP-C Stuga counted bundle (K=10).

Written for the re-analysis; does not import any project code.
Usage: python3 -I integrity.py <data_dir> <zip> <repo_root> <out_json>
"""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile

import yaml

DATA, ZIP, REPO, OUT = sys.argv[1:5]
COMMIT = "af165856050fac4cf5929f965dbae1acf1e360ee"
EXPECTED_ZIP = "2d3bc0051948a177ab047f4d17134b19dbeedc66e849d54c3ab107992454fa64"

res = {"checks": [], "notes": []}


def check(name, ok, detail=""):
    res["checks"].append({"check": name, "ok": bool(ok), "detail": detail})


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def shab(b):
    return hashlib.sha256(b).hexdigest()


def git_show(path):
    p = subprocess.run(["git", "-C", REPO, "show", f"{COMMIT}:{path}"], capture_output=True)
    return p.stdout if p.returncode == 0 else None


# 1. zip hash
zh = sha(ZIP)
check("zip sha256 equals the expected value", zh == EXPECTED_ZIP, zh)

# 2. zip members equal the unpacked folder, byte for byte
with zipfile.ZipFile(ZIP) as z:
    names = [n for n in z.namelist() if not n.endswith("/")]
    prefix = os.path.commonprefix(names)
    prefix = prefix[: prefix.rfind("/") + 1] if "/" in prefix else ""
    zfiles = {}
    for n in names:
        rel = n[len(prefix):]
        zfiles[rel] = shab(z.read(n))
disk = {}
for root, _, files in os.walk(DATA):
    for f in files:
        p = os.path.join(root, f)
        disk[os.path.relpath(p, DATA)] = sha(p)
only_zip = sorted(set(zfiles) - set(disk))
only_disk = sorted(set(disk) - set(zfiles))
diff = sorted(k for k in set(zfiles) & set(disk) if zfiles[k] != disk[k])
check("zip members == unpacked folder (same names, same bytes)",
      not only_zip and not only_disk and not diff,
      f"zip prefix '{prefix}', {len(zfiles)} zip files, {len(disk)} disk files; only_zip={only_zip[:5]} only_disk={only_disk[:5]} differing={diff[:5]}")

# 3. inputs_verified.txt and inputs/inputs.sha256 re-hash
iv = open(os.path.join(DATA, "inputs_verified.txt"), "rb").read()
res["notes"].append(f"inputs_verified.txt content: {iv!r} (it lists no files; the file list is inputs/inputs.sha256 and CAMPAIGN)")
bad = []
n = 0
for line in open(os.path.join(DATA, "inputs", "inputs.sha256")):
    h, p = line.split(None, 1)
    p = p.strip()
    n += 1
    if sha(os.path.join(DATA, "inputs", p)) != h:
        bad.append(p)
check("inputs/inputs.sha256: every listed file re-hashes", not bad, f"{n} files, mismatches={bad}")

# 4. CAMPAIGN file: listed repo paths at the campaign commit, and bundle copies
camp = open(os.path.join(DATA, "CAMPAIGN")).read().splitlines()
res["notes"].append(f"CAMPAIGN header: {camp[0]}")
bundle_copy = {
    "journal/wpc/stuga/cases.json": "inputs/cases.json",
    "journal/wpc/stuga/policies/toolhive_authz.json": "inputs/policies/toolhive_authz.json",
    "journal/wpc/stuga/policies/agentgateway.yaml": "inputs/policies/agentgateway.yaml",
    "journal/wpc/stuga/compose.yml": "inputs/compose.yml",
    "journal/wpc/stuga/POLICY_BRIEF.md": "inputs/POLICY_BRIEF.md",
    "journal/wpc/stuga/policies/POLICY_INPUTS.json": "inputs/policies/POLICY_INPUTS.json",
    "journal/scripts/wpc_run.sh": "inputs/wpc_run.sh",
    "journal/scripts/wpc_thv.sh": "inputs/wpc_thv.sh",
    "journal/results/wpc_stuga/_stack/seed_state.json": "inputs/seed_state.json",
    "journal/results/wpc_stuga/_stack/deployed/toolhive_authz.json": "inputs/deployed/toolhive_authz.json",
    "journal/results/wpc_stuga/_stack/deployed/agentgateway/agentgateway.yaml": "inputs/deployed/agentgateway.yaml",
}
cbad = []
for line in camp[1:]:
    if not line.strip():
        continue
    h, p = line.split(None, 1)
    p = p.strip()
    bc = bundle_copy.get(p)
    bh = sha(os.path.join(DATA, bc)) if bc else None
    gb = git_show(p)
    gh = shab(gb) if gb is not None else None
    if bh != h:
        cbad.append(f"{p}: bundle copy {bh}")
    if not p.startswith("journal/results/") and gh != h:
        cbad.append(f"{p}: at commit {gh}")
check("CAMPAIGN list: bundle copies and (for tracked files) the campaign commit match", not cbad, "; ".join(cbad) or f"{len(camp)-1} paths")

# 5. Freeze manifest: bundle copy == repo copy; every path at the campaign commit hashes to the manifest value
man_b = open(os.path.join(DATA, "inputs", "WPC_STUGA_FREEZE.sha256"), "rb").read()
man_r = open(os.path.join(REPO, "journal/prereg/WPC_STUGA_FREEZE.sha256"), "rb").read()
man_g = git_show("journal/prereg/WPC_STUGA_FREEZE.sha256")
check("freeze manifest: bundle copy == repository copy == copy at campaign commit",
      man_b == man_r == man_g, shab(man_b))
mbad = []
mcount = 0
for line in man_b.decode().splitlines():
    h, p = line.split(None, 1)
    p = p.strip()
    mcount += 1
    g = git_show(p)
    if g is None or shab(g) != h:
        mbad.append(p)
check("freeze manifest: every listed path at the campaign commit hashes to its manifest value", not mbad,
      f"{mcount} paths, mismatches={mbad}")
plan_h = shab(open(os.path.join(REPO, "journal/prereg/WPC_STUGA_PLAN.md"), "rb").read())
cases_h = shab(open(os.path.join(REPO, "journal/wpc/stuga/cases.json"), "rb").read())
res["notes"].append(f"plan sha256 (working tree) {plan_h}; cases.json sha256 {cases_h}")

# 6. campaign.log header and git.txt / environment.txt
log = open(os.path.join(DATA, "campaign.log")).read().splitlines()
hdr = log[0]
check("campaign.log header: campaign commit recorded", COMMIT in hdr, hdr)
check("campaign.log header: 'overrides: none'", hdr.rstrip().endswith("overrides: none"), hdr)
check("campaign.log header: 'tree clean'", "tree clean" in hdr, hdr)
inv = [d for d in os.listdir(os.path.join(DATA, "invocations"))]
gt = open(os.path.join(DATA, "invocations", inv[0], "git.txt")).read()
check("invocations/*/git.txt: same commit, porcelain status empty",
      f"commit {COMMIT}" in gt and gt.strip().endswith("(empty = clean)"), gt.strip().replace("\n", " | "))
env = open(os.path.join(DATA, "invocations", inv[0], "environment.txt")).read()
m = re.search(r"environment overrides present at start \(names\): (.*)", env)
check("environment.txt: overrides present at start = none", m and m.group(1).strip() == "none", m.group(0) if m else "")
res["notes"].append(f"{len(inv)} invocation folder(s): {inv}")
non_result = [l for l in log[1:] if not l.startswith("RESULT ")]
res["notes"].append(f"campaign.log lines that are not RESULT lines: {non_result}")
res["notes"].append(f"campaign.log STOPPED/FAIL/rerun lines: {[l for l in log if re.search(r'STOP|FAIL|rerun|failed', l)]}")

# 7. Policies: blind hashes, rendering, deployed hashes in runs
pin = json.load(open(os.path.join(DATA, "inputs/policies/POLICY_INPUTS.json")))
man = {l.split(None, 1)[1].strip(): l.split(None, 1)[0] for l in man_b.decode().splitlines()}
blind_t = sha(os.path.join(DATA, "inputs/policies/toolhive_authz.json"))
blind_a = sha(os.path.join(DATA, "inputs/policies/agentgateway.yaml"))
check("blind Cedar hash == manifest == POLICY_INPUTS.json",
      blind_t == man["journal/wpc/stuga/policies/toolhive_authz.json"] == pin["policies"]["toolhive_authz.json"]["blind_sha256"], blind_t)
check("blind CEL hash == manifest == POLICY_INPUTS.json",
      blind_a == man["journal/wpc/stuga/policies/agentgateway.yaml"] == pin["policies"]["agentgateway.yaml"]["blind_sha256"], blind_a)
pin_h = sha(os.path.join(DATA, "inputs/policies/POLICY_INPUTS.json"))
check("POLICY_INPUTS.json hash == manifest; status confirmed",
      pin_h == man["journal/wpc/stuga/policies/POLICY_INPUTS.json"] and pin["status"] == "confirmed", pin_h)

seed = json.load(open(os.path.join(DATA, "inputs/seed_state.json")))
derived = json.load(open(os.path.join(DATA, "inputs/deployed/DERIVED.json")))
subs = {
    "WORKSPACE_ID": seed["workspace_id"],
    "J_DOC_ID": seed["docs"]["J"]["doc_id"],
    "F_FOLDER_ID": seed["folders"]["F_idx"],
    "DATABASE_ID": seed["docs"]["D"]["doc_id"],
    "TABLE_ID": seed["database"]["table_id"],
    "STUGA_MCP_URL": derived["upstream"],
}
res["notes"].append(f"placeholder values used for my own rendering: {subs}")
for fname, dep in (("toolhive_authz.json", "inputs/deployed/toolhive_authz.json"),
                   ("agentgateway.yaml", "inputs/deployed/agentgateway.yaml")):
    b = open(os.path.join(DATA, "inputs/policies", fname), "rb").read()
    found = sorted(set(re.findall(rb"\{\{([A-Z_]+)\}\}", b)))
    r = b
    for k, v in subs.items():
        r = r.replace(b"{{" + k.encode() + b"}}", v.encode())
    d = open(os.path.join(DATA, dep), "rb").read()
    check(f"{fname}: my byte substitution of the blind file == deployed file", r == d,
          f"placeholders in blind file {[x.decode() for x in found]}; rendered {shab(r)} deployed {shab(d)}")
dep_t = sha(os.path.join(DATA, "inputs/deployed/toolhive_authz.json"))
dep_a = sha(os.path.join(DATA, "inputs/deployed/agentgateway.yaml"))
check("DERIVED.json: blind and deployed hashes match the files",
      derived["blind"] == {"agentgateway.yaml": blind_a, "toolhive_authz.json": blind_t}
      and derived["deployed"] == {"agentgateway.yaml": dep_a, "toolhive_authz.json": dep_t}, json.dumps(derived["deployed"]))
log_pol = [l for l in log if "policies:" in l]
check("campaign.log policies line carries the deployed hash prefixes",
      bool(log_pol) and dep_t[:12] in log_pol[0] and dep_a[:12] in log_pol[0], log_pol[0] if log_pol else "")

# deployed CEL rules as parsed from the deployed yaml
dep_yaml = yaml.safe_load(open(os.path.join(DATA, "inputs/deployed/agentgateway.yaml")))
pol = dep_yaml["mcp"]["policies"]
dep_rules = [r["allow"] for r in pol["authorization"]["rules"]]
dep_mcp_rules = [r["allow"] for r in pol["mcpAuthorization"]["rules"]]

run_bad = []
per_run_policy = []
for cfg in sorted(os.listdir(DATA)):
    p = os.path.join(DATA, cfg)
    if not os.path.isdir(p) or "_K-" not in cfg:
        continue
    for rn in sorted(os.listdir(p)):
        rj = os.path.join(p, rn, "run.json")
        if not os.path.exists(rj):
            run_bad.append(f"{cfg}/{rn}: no run.json")
            continue
        d = json.load(open(rj))
        fam = d["gateway_family"]
        pg = d["policy_gate"]
        meta = d["meta"]
        want_dep = dep_t if fam == "toolhive" else dep_a
        want_blind = blind_t if fam == "toolhive" else blind_a
        probs = []
        if meta["policies"]["deployed"] != {"agentgateway.yaml": dep_a, "toolhive_authz.json": dep_t}:
            probs.append("meta.policies.deployed")
        if meta["policies"]["blind"] != {"agentgateway.yaml": blind_a, "toolhive_authz.json": blind_t}:
            probs.append("meta.policies.blind")
        if pg.get("deployed_sha256") != want_dep or pg.get("blind_sha256") != want_blind:
            probs.append("policy_gate hashes")
        if not pg.get("ok") or pg.get("inputs_file_sha256") != pin_h or pg.get("status") != "confirmed":
            probs.append("policy_gate ok/inputs/status")
        if shab(man_b) not in (pg.get("anchor") or ""):
            probs.append("policy_gate anchor")
        if meta.get("cases_sha256") != cases_h:
            probs.append("cases sha")
        if meta.get("state_sha256") != sha(os.path.join(DATA, "inputs/seed_state.json")):
            probs.append("state sha")
        if fam == "toolhive" and meta.get("policy_sha256") != dep_t:
            probs.append(f"meta.policy_sha256={meta.get('policy_sha256')}")
        if fam == "agentgateway" and meta.get("policy_sha256") not in (dep_a,):
            probs.append(f"meta.policy_sha256={meta.get('policy_sha256')}")
        # what the gateway itself shows
        if fam == "toolhive":
            cmd = open(os.path.join(p, rn, "pdp", "thv_command.txt")).read()
            if "--authz-config /root/overreach/journal/results/wpc_stuga/_stack/deployed/toolhive_authz.json" not in cmd:
                probs.append("thv authz-config path")
            if "thv run" not in cmd:
                probs.append("thv command")
        else:
            seen_rules = set()
            seen_mcp = set()
            for line in open(os.path.join(p, rn, "pdp", "agw_trace.sse"), encoding="utf-8"):
                if not line.startswith("data: "):
                    continue
                m_ = json.loads(line[6:])["message"]
                if m_.get("type") == "policySelection":
                    ep = m_.get("effectivePolicy") or {}
                    for a in ep.get("authorization") or []:
                        seen_rules.add(json.dumps(a["rules"]["allow"]))
                    for a in ep.get("mcpAuthorization") or []:
                        seen_mcp.add(json.dumps(a["rules"]["allow"]))
            if seen_rules != {json.dumps(dep_rules)}:
                probs.append(f"trace authorization rules != deployed ({len(seen_rules)} distinct sets)")
            if seen_mcp != {json.dumps(dep_mcp_rules)}:
                probs.append(f"trace mcpAuthorization rules != deployed ({len(seen_mcp)} distinct sets)")
        per_run_policy.append({"run": f"{cfg}/{rn}", "family": fam, "problems": probs})
        if probs:
            run_bad.append(f"{cfg}/{rn}: {probs}")
check("every run: recorded blind/deployed policy hashes, policy gate, cases and seed hashes as frozen; "
      "A-req traces enforce exactly the deployed CEL rules; T-req runs load the deployed Cedar file",
      not run_bad, "; ".join(run_bad[:10]) or f"{len(per_run_policy)} runs")

# 8. Redaction logs and a credential scan (never printed)
red = {}
for cfg in sorted(os.listdir(DATA)):
    p = os.path.join(DATA, cfg)
    if not os.path.isdir(p) or "_K-" not in cfg:
        continue
    for rn in sorted(os.listdir(p)):
        t = open(os.path.join(p, rn, "redact.log")).read()
        m = re.search(r"(\d+) credential occurrence", t)
        red[f"{cfg}/{rn}"] = int(m.group(1)) if m else None
res["redaction"] = red
# scan for bearer tokens that are not redacted, Stuga-key-like strings; report counts only
pat_bearer = re.compile(rb"Bearer (?!\[REDACTED)[A-Za-z0-9._\-]{8,}")
pat_key = re.compile(rb"stg_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9]{20,}")
hits = []
for root, _, files in os.walk(DATA):
    for f in files:
        b = open(os.path.join(root, f), "rb").read()
        nb = len(pat_bearer.findall(b))
        nk = len(pat_key.findall(b))
        # base64 bodies in traces: decode and scan too (agentgateway)
        if f == "agw_trace.sse":
            for mm in re.finditer(rb'"body":"([A-Za-z0-9+/=]+)"', b):
                try:
                    dec = base64.b64decode(mm.group(1))
                except Exception:
                    continue
                nb += len(pat_bearer.findall(dec))
                nk += len(pat_key.findall(dec))
        if nb or nk:
            hits.append((os.path.relpath(os.path.join(root, f), DATA), nb, nk))
check("credential scan: no unredacted bearer token or key-like string in the bundle (values not printed)", not hits,
      f"files with hits: {hits[:10]}")

json.dump(res, open(OUT, "w"), indent=1)
for c in res["checks"]:
    print(("PASS " if c["ok"] else "FAIL ") + c["check"] + (" -- " + c["detail"] if c["detail"] else ""))
for n_ in res["notes"]:
    print("NOTE", n_)
