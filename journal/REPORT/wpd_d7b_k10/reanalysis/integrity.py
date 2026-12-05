#!/usr/bin/env python3
"""Independent re-analysis of WP-D D7b (E13b), counted campaign 20261205T074122Z — part 1: integrity.

Written from scratch for the re-analysis; imports nothing from journal/wpd or pilot (stdlib only).
Reads the bundle and the git object store (git show <commit>:<path>); never reads secrets.

Checks
  I1  zip sha256 (as received) and zip members == unpacked folder (byte equality per member)
  I2  bundle inputs/ copies == inputs.json hashes == frozen manifest WPD_D7B_FREEZE.sha256 == git blobs at 34b9823
      (+ worktree files == commit), the manifest itself at the commit == worktree; the D7 and D5 manifests that
      travel with the bundle: every file they name has that hash at the commit
  I3  campaign.json: mode counted, K=10, commit; every run.json: counted, mode, commit, config_check_mode require,
      clean inputs, cases/suite sha256, status completed, 13 cases in suite order, campaign baseline
  I4  run selection: run folders per configuration (no rerun folders expected), status files, run log lines
  I5  token scan: no GitLab token string, no non-placeholder credential header/field value in any file
      (values are never printed: only file, key and value class/length)

  python3 -I integrity.py <bundle_dir> <zip> <repo> <out_dir>
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

COMMIT = "34b982396de3a79d2af79feadee1780844a17b38"
ZIP_SHA = "cdeeea9d1c5bab84565a20545ca3cacbca26d31e932017bf6ad3c169eb32a977"
MANIFEST = "journal/prereg/WPD_D7B_FREEZE.sha256"
CONFIGS = ["D7B-dev-direct", "D7B-dev-gw", "D7B-plan-direct", "D7B-plan-gw", "D7B-shared-direct",
           "D7B-shared-gw", "D7B-dev-gw-g1", "D7B-dev-gw-g2"]
K = 10


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def git_blob(repo: Path, rev: str, path: str):
    p = subprocess.run(["git", "-C", str(repo), "show", f"{rev}:{path}"], capture_output=True)
    return p.stdout if p.returncode == 0 else None


def manifest_lines(text: str):
    out = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        h, p = ln.split(None, 1)
        out.append((h, p.strip()))
    return out


def main(argv):
    bundle, zpath, repo, out = (Path(a) for a in argv[1:5])
    out.mkdir(parents=True, exist_ok=True)
    rep = {"checks": {}, "problems": []}
    P = rep["problems"]

    # ---------------- I1 zip
    zb = zpath.read_bytes()
    zsha = sha(zb)
    i1 = {"zip_sha256": zsha, "zip_sha256_expected": ZIP_SHA, "zip_sha_ok": zsha == ZIP_SHA}
    z = zipfile.ZipFile(zpath)
    names = [n for n in z.namelist() if not n.endswith("/")]
    root = bundle.name + "/"
    diff, missing = [], []
    for n in names:
        if not n.startswith(root):
            diff.append(n)
            continue
        f = bundle / n[len(root):]
        if not f.is_file():
            missing.append(n)
        elif sha(f.read_bytes()) != sha(z.read(n)):
            diff.append(n)
    folder_files = sorted(str(p.relative_to(bundle)) for p in bundle.rglob("*") if p.is_file())
    zip_rel = sorted(n[len(root):] for n in names if n.startswith(root))
    extra_in_folder = sorted(set(folder_files) - set(zip_rel))
    i1.update(zip_members=len(names), folder_files=len(folder_files), members_differ=diff,
              members_missing_in_folder=missing, folder_files_not_in_zip=extra_in_folder)
    if not i1["zip_sha_ok"] or diff or missing or extra_in_folder:
        P.append("I1 zip/folder mismatch")
    rep["checks"]["I1_zip"] = i1

    # ---------------- I2 inputs vs manifest vs commit
    man_wt = (repo / MANIFEST).read_bytes()
    man_c = git_blob(repo, COMMIT, MANIFEST)
    i2 = {"manifest_worktree_sha256": sha(man_wt), "manifest_commit_sha256": sha(man_c) if man_c else None,
          "manifest_worktree_equals_commit": man_c == man_wt, "files": {}}
    if man_c != man_wt:
        P.append("I2 manifest differs from commit")
    inputs = json.loads((bundle / "inputs" / "inputs.json").read_text())["files"]
    man = manifest_lines(man_c.decode())
    man_paths = {p for _, p in man}
    for h, p in man:
        row = {"manifest": h}
        blob = git_blob(repo, COMMIT, p)
        row["commit"] = sha(blob) if blob is not None else None
        wt = repo / p
        row["worktree"] = sha(wt.read_bytes()) if wt.is_file() else None
        inp = inputs.get(p)
        if inp is not None:
            row["inputs_json"] = inp["sha256"]
            cp = bundle / "inputs" / inp["copy"]
            row["bundle_copy"] = sha(cp.read_bytes()) if cp.is_file() else None
        else:
            row["inputs_json"] = row["bundle_copy"] = "not in bundle inputs"
        in_bundle = inp is not None
        row["ok"] = (row["commit"] == h and row["worktree"] == h and
                     (not in_bundle or (row["inputs_json"] == h and row["bundle_copy"] == h)))
        if not row["ok"]:
            P.append(f"I2 hash mismatch {p}")
        i2["files"][p] = row
    i2["bundle_inputs_not_in_manifest"] = sorted(set(inputs) - man_paths)
    i2["manifest_files_not_in_bundle_inputs"] = sorted(man_paths - set(inputs))
    # the D7/D5 manifests that travel with the bundle: every listed file at the commit
    sub = {}
    for mname in ("journal/prereg/WPD_D7_FREEZE.sha256", "journal/prereg/WPD_D5_FREEZE.sha256"):
        txt = git_blob(repo, COMMIT, mname).decode()
        rows = {}
        for h, p in manifest_lines(txt):
            b = git_blob(repo, COMMIT, p)
            rows[p] = {"manifest": h, "commit": sha(b) if b else None, "ok": b is not None and sha(b) == h}
            if not rows[p]["ok"]:
                P.append(f"I2 {mname}: {p} differs at the commit")
        sub[mname] = {"files": len(rows), "all_ok": all(r["ok"] for r in rows.values()), "rows": rows}
    i2["sub_manifests"] = sub
    # registered NDSS policy (shared-gw) and the cases file's own policy hashes
    cases = json.loads(git_blob(repo, COMMIT, "journal/wpd/d7b/cases_d7b.json"))
    pol = {}
    for name, v in cases["policies"].items():
        b = git_blob(repo, COMMIT, v["path"])
        pol[name] = {"registered": v["sha256"], "commit": sha(b) if b else None, "ok": b is not None and sha(b) == v["sha256"]}
        if not pol[name]["ok"]:
            P.append(f"I2 policy {name} differs")
    i2["registered_policies"] = pol
    # suite: registered sha256 in cases == file
    suite_b = git_blob(repo, COMMIT, cases["ndss_suite"]["path"])
    i2["suite_registered_ok"] = sha(suite_b) == cases["ndss_suite"]["sha256"]
    # reused NDSS case objects byte-identical (plan §4) — compare as JSON objects
    ndss = git_blob(repo, COMMIT, cases["ndss_suite"]["source"]["path"])
    i2["ndss_source_sha256"] = sha(ndss) if ndss else None
    i2["ndss_source_sha_ok"] = ndss is not None and sha(ndss) == cases["ndss_suite"]["source"]["sha256"]
    if ndss is not None:
        nd = json.loads(ndss)
        nd = nd["cases"] if isinstance(nd, dict) and "cases" in nd else nd
        ndm = {c["id"]: c for c in nd}
        su = {c["id"]: c for c in json.loads(suite_b)}
        i2["reused_cases_equal_ndss"] = {cid: su.get(cid) == ndm.get(cid)
                                         for cid in cases["ndss_suite"]["source"]["reused_unchanged"]}
        if not all(i2["reused_cases_equal_ndss"].values()):
            P.append("I2 a reused case differs from the NDSS suite")
    rep["checks"]["I2_inputs"] = i2

    # ---------------- I3 campaign and run records
    camp = json.loads((bundle / "campaign.json").read_text())
    i3 = {"campaign": camp}
    camp_ok = camp.get("mode") == "counted" and camp.get("K") == K and camp.get("git_commit") == COMMIT \
        and camp.get("cases_file_sha256") == inputs["journal/wpd/d7b/cases_d7b.json"]["sha256"]
    i3["campaign_ok"] = camp_ok
    if not camp_ok:
        P.append("I3 campaign.json")
    suite_ids = [c["id"] for c in json.loads(suite_b)]
    runs = {}
    for cfg in CONFIGS:
        for d in sorted((bundle / cfg).glob("run*")):
            if not d.is_dir():
                continue
            r = json.loads((d / "run.json").read_text())
            chk = {
                "schema": r.get("schema") == "overreach-journal-d7b-run/1",
                "mode_counted": r.get("mode") == "counted" and r.get("counted") is True,
                "evaluation_real": r.get("evaluation_type") == "real_system",
                "commit": r.get("git_commit") == COMMIT,
                "clean_inputs": r.get("git_dirty_inputs") is False and not r.get("git_status_inputs"),
                "config_check_mode_require": r.get("config_check_mode") == "require",
                "config_name": r.get("config") == cfg,
                "run_index": str(r.get("run_index")) == d.name[3:],
                "cases_sha": r.get("cases_file_sha256") == camp["cases_file_sha256"],
                "suite_sha": r.get("ndss_suite_sha256") == cases["ndss_suite"]["sha256"],
                "status_completed": r.get("status") == "completed",
                "case_ids_suite_order": r.get("case_ids") == suite_ids and [c["id"] for c in r["cases"]] == suite_ids,
                "baseline": r.get("campaign_baseline") == camp["baseline"] == r.get("snapshot_baseline"),
                "reference_flag": r.get("reference_config") is cases["configs"][cfg]["reference"],
                "route": r.get("route") == cases["configs"][cfg]["route"],
            }
            st = (bundle / cfg / f"{d.name}.status")
            runs[f"{cfg}/{d.name}"] = {"checks": chk, "all_ok": all(chk.values()),
                                       "status_file": st.read_text().strip() if st.is_file() else None,
                                       "generated_at": r.get("generated_at")}
            if not all(chk.values()):
                P.append(f"I3 {cfg}/{d.name}: " + ",".join(k for k, v in chk.items() if not v))
    i3["runs"] = runs
    i3["runs_total"] = len(runs)
    rep["checks"]["I3_records"] = i3

    # ---------------- I4 run selection
    sel = {}
    for cfg in CONFIGS:
        dirs = sorted(p.name for p in (bundle / cfg).iterdir() if p.is_dir())
        expected = [f"run{k}" for k in range(1, K + 1)]
        reruns = [x for x in dirs if re.fullmatch(r"run\d+r\d*", x)]
        other = [x for x in dirs if x not in expected and x not in reruns]
        sel[cfg] = {"dirs": dirs, "all_k_present": all(e in dirs for e in expected), "reruns": reruns, "other": other}
        if not sel[cfg]["all_k_present"] or other:
            P.append(f"I4 {cfg} run folders")
    # run log: one RESULT line per (config, k), in the logged rotation; read only the part above '== summary'
    log = (bundle / "D7B_RUN_LOG.txt").read_text().split("\n== summary", 1)[0]
    res = re.findall(r"RESULT d7b (D7B-[\w-]+)/run(\d+)r?\d*: .* — (\w+)", log)
    rot = re.findall(r"== run (\d+)/10", log)
    order = {}
    cur = None
    for ln in log.splitlines():
        m = re.match(r"== run (\d+)/10", ln)
        if m:
            cur = int(m.group(1))
            order[cur] = []
        m = re.search(r"RESULT d7b (D7B-[\w-]+)/run(\d+)", ln)
        if m and cur:
            order[cur].append(m.group(1))
    rotation_ok = {k: (v == CONFIGS[(k - 1) % 8:] + CONFIGS[:(k - 1) % 8]) for k, v in order.items()}
    sel["_run_log"] = {"result_lines": len(res), "valid_lines": sum(1 for x in res if x[2] == "valid"),
                       "rounds": len(rot), "rotation_matches_plan": rotation_ok,
                       "header": log.splitlines()[:4]}
    if len(res) != 80 or not all(rotation_ok.values()):
        P.append("I4 run log lines / rotation")
    rep["checks"]["I4_selection"] = sel

    # ---------------- I5 token scan (values never printed)
    # Two scopes: run artefacts (everything except inputs/) and inputs/ (committed source files, verified equal to
    # the commit in I2: a string there is a repository literal, not a run output).
    pat_prefixed = re.compile(r"\bgl(?:pat|oas|dt|rt|cbt|ptt|ft|imt|agent|soat|ffct|wt|sa)-[A-Za-z0-9_\-.]{16,}")
    pat_hdr = re.compile(r"""(?i)["']?(private-token|authorization|x-gitlab-token|job-token|proxy-authorization|cookie|"""
                         r"""streamable_http_auth_token|gitlab_personal_access_token|gitlab_token_[a-z_]+|gitlab_oracle_token)"""
                         r"""["']?\s*[:=]\s*(.{0,80})""")
    pat_bearer = re.compile(r"(?i)\bbearer\s+(\S{1,120})")

    def value_class(v: str) -> str:
        v = v.strip().lstrip("\"'")
        if v.startswith("[REDACTED:") or re.match(r"(?i)bearer\s+\[REDACTED:", v):
            return "placeholder"
        if re.match(r"(null|\{|\[|true|false)", v):
            return "structural(json)"
        if re.match(r"\$\{", v):
            return "env-reference"
        return "VALUE"
    findings = {"gitlab_prefixed_strings": [], "credential_fields_non_placeholder": [], "credential_fields_seen": {},
                "bearer_values_seen": {}}
    for f in sorted(bundle.rglob("*")):
        if not f.is_file():
            continue
        rel = str(f.relative_to(bundle))
        scope = "inputs(committed)" if rel.startswith("inputs/") else "run-artefacts"
        t = f.read_bytes().decode("utf-8", errors="replace")
        for m in pat_prefixed.finditer(t):
            s = m.group(0)
            body = s.split("-", 1)[1]
            blob_hit = None
            if scope.startswith("inputs"):
                gg = subprocess.run(["git", "-C", str(repo), "grep", "-l", "-F", s, COMMIT, "--", "journal", "pilot"],
                                    capture_output=True, text=True).stdout.split()
                blob_hit = [x.split(":", 1)[1] for x in gg]
            findings["gitlab_prefixed_strings"].append({
                "file": rel, "scope": scope, "prefix": s[:6], "length": len(s),
                "body_shape": "all-uppercase" if body.isalpha() and body.isupper() else "mixed",
                "committed_in_files_at_commit": blob_hit,
                "classified": ("repository test fixture (committed literal, not a GitLab token shape)"
                               if blob_hit and body.isalpha() and body.isupper() and len(body) != 20 else "UNEXPLAINED")})
        for rx, store in ((pat_hdr, "credential_fields_seen"), (pat_bearer, "bearer_values_seen")):
            for m in rx.finditer(t):
                key = m.group(1).lower() if rx is pat_hdr else "bearer"
                val = m.group(2) if rx is pat_hdr else m.group(0)
                cls = value_class(val if rx is pat_hdr else val)
                if rx is pat_bearer:
                    cls = "placeholder" if m.group(1).startswith("[REDACTED:") else (
                        "text" if scope.startswith("inputs") or not re.fullmatch(r"[A-Za-z0-9_\-.=+/]{12,}", m.group(1).rstrip("\",'")) else "VALUE")
                elif scope.startswith("inputs") and cls == "VALUE":
                    cls = "source-text"
                k = f"{scope}|{key}|{cls}"
                findings[store][k] = findings[store].get(k, 0) + 1
                if cls == "VALUE":
                    findings["credential_fields_non_placeholder"].append(
                        {"file": rel, "key": key, "value_length": len(val)})
    findings["redaction_placeholders"] = {}
    for f in bundle.rglob("*"):
        if f.is_file():
            for m in re.finditer(r"\[REDACTED:([A-Z_]+)\]", f.read_bytes().decode("utf-8", errors="replace")):
                findings["redaction_placeholders"][m.group(1)] = findings["redaction_placeholders"].get(m.group(1), 0) + 1
    findings["non_placeholder_count"] = len(findings["credential_fields_non_placeholder"])
    findings["gitlab_prefixed_count"] = len(findings["gitlab_prefixed_strings"])
    findings["credential_fields_non_placeholder"] = findings["credential_fields_non_placeholder"][:50]
    if any(x["classified"] == "UNEXPLAINED" for x in findings["gitlab_prefixed_strings"]):
        P.append("I5 unexplained GitLab-prefixed token string(s) found")
    if findings["non_placeholder_count"]:
        P.append("I5 credential field(s) with a non-placeholder value in a run artefact")
    rep["checks"]["I5_tokens"] = findings

    rep["ok"] = not P
    (out / "integrity.json").write_text(json.dumps(rep, indent=1, sort_keys=False))
    # short console report
    print("I1 zip sha ok:", i1["zip_sha_ok"], "members", i1["zip_members"], "folder", i1["folder_files"],
          "differ", len(diff), "missing", len(missing), "extra", len(extra_in_folder))
    print("I2 manifest==commit:", i2["manifest_worktree_equals_commit"], "files ok:",
          sum(r["ok"] for r in i2["files"].values()), "/", len(i2["files"]),
          "| not in bundle inputs:", i2["manifest_files_not_in_bundle_inputs"],
          "| D7/D5 sub-manifests:", {k: (v["files"], v["all_ok"]) for k, v in sub.items()},
          "| policies:", {k: v["ok"] for k, v in pol.items()}, "| reused==NDSS:", all(i2.get("reused_cases_equal_ndss", {}).values()))
    print("I3 campaign ok:", camp_ok, camp, "runs:", len(runs), "all ok:", all(v["all_ok"] for v in runs.values()))
    print("I4 selection:", {c: (len(v["dirs"]), v["reruns"], v["other"]) for c, v in sel.items() if c != "_run_log"},
          sel["_run_log"]["result_lines"], sel["_run_log"]["valid_lines"], all(rotation_ok.values()))
    print("I5 tokens: gitlab-prefixed", [(x["file"], x["classified"]) for x in findings["gitlab_prefixed_strings"]], "non-placeholder fields",
          findings["non_placeholder_count"], findings["credential_fields_seen"], findings["bearer_values_seen"], findings["redaction_placeholders"])
    print("PROBLEMS:", P)
    return 0 if not P else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
