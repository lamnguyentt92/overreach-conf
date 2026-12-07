#!/usr/bin/env python3
"""Independent re-analysis of WP-D D8 — part 1: integrity (stdlib only; imports nothing from journal/wpd or pilot).

Reads the four zips, their unpacked folders and the git object store at commit 46df7be ONLY (git show 46df7be:<path>,
git grep at 46df7be). Never reads secrets; token-shaped values are never printed (file, key, class and length only).

  I1  each zip's sha256 equals its .sha256 file; every zip member equals the unpacked file byte for byte; no extra file
  I2  every input copy and hash the bundles record equals the blob at 46df7be (GitLab inputs/inputs.json + copies, Gitea
      inputs/SHA256SUMS + copies, the preflight's screen sha256, the late records' plan sha256); the D8 freeze manifest:
      worktree copy == blob at the commit, every listed file has its hash at the commit and in the worktree; the D7, D5,
      D7b, D4 manifests and the NDSS FREEZE.lock verified at the commit; registered policies and suites at the commit;
      reused case objects equal their source suites at the commit; the bundles' own freeze-check files all OK
  I3  campaign records and dirty flags (inputs.json, every run record, d8_meta, run_v3, the late logs)
  I4  run folders: run1..run10 per configuration, no rerun folders, no other folder
  I5  token scan of all four bundles (values never printed)

  python3 -I integrity.py <repo> <out_dir> <gl_zip> <gl_dir> <gt_zip> <gt_dir> <late_gl_zip> <late_gl_dir> <late_gt_zip> <late_gt_dir>
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

D8_MANIFEST = "journal/prereg/WPD_D8_FREEZE.sha256"
SUB_MANIFESTS = {"journal/prereg/WPD_D7_FREEZE.sha256": "", "journal/prereg/WPD_D5_FREEZE.sha256": "",
                 "journal/prereg/WPD_D7B_FREEZE.sha256": "", "journal/prereg/WPD_D4_FREEZE.sha256": "",
                 "pilot/prereg/FREEZE.lock": "pilot/"}


def zip_check(zpath: Path, folder: Path):
    zb = zpath.read_bytes()
    zsha = C.sha(zb)
    side = Path(str(zpath) + ".sha256")
    expected = side.read_text().split()[0] if side.is_file() else None
    z = zipfile.ZipFile(zpath)
    names = [n for n in z.namelist() if not n.endswith("/")]
    root = folder.name + "/"
    differ, missing, outside = [], [], []
    for n in names:
        if not n.startswith(root):
            outside.append(n)
            continue
        f = folder / n[len(root):]
        if not f.is_file():
            missing.append(n)
        elif C.sha(f.read_bytes()) != C.sha(z.read(n)):
            differ.append(n)
    folder_files = sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file())
    zip_rel = sorted(n[len(root):] for n in names if n.startswith(root))
    extra = sorted(set(folder_files) - set(zip_rel))
    ok = zsha == expected and not differ and not missing and not outside and not extra
    return {"zip": zpath.name, "sha256": zsha, "sha256_file": expected, "sha_ok": zsha == expected, "members": len(names),
            "folder_files": len(folder_files), "members_differ": differ, "members_missing": missing,
            "members_outside_root": outside, "folder_files_not_in_zip": extra, "ok": ok}


def main(argv):
    repo, out = Path(argv[1]), Path(argv[2])
    gl_zip, gl, gt_zip, gt, lgl_zip, lgl, lgt_zip, lgt = (Path(a) for a in argv[3:11])
    out.mkdir(parents=True, exist_ok=True)
    rep, P = {"commit": C.COMMIT, "checks": {}}, []
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    tracked_dirty = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=no"],
                                   capture_output=True, text=True).stdout.splitlines()
    rep["worktree"] = {"head": head, "head_is_commit": head == C.COMMIT, "tracked_changes": tracked_dirty}

    # ---------------- I1
    i1 = {name: zip_check(z, f) for name, z, f in (("gitlab_counted", gl_zip, gl), ("gitea_counted", gt_zip, gt),
                                                    ("gitlab_late", lgl_zip, lgl), ("gitea_late", lgt_zip, lgt))}
    for k, v in i1.items():
        if not v["ok"]:
            P.append(f"I1 {k}")
    rep["checks"]["I1_zips"] = i1

    # ---------------- I2 inputs and manifests at the commit
    man_c = C.git_blob(repo, D8_MANIFEST)
    man_wt = (repo / D8_MANIFEST).read_bytes()
    man = C.manifest_lines(man_c.decode())
    man_paths = [p for _, p in man]
    i2 = {"d8_manifest_sha256": C.sha(man_c), "d8_manifest_worktree_equals_commit": man_c == man_wt, "d8_manifest_files": len(man),
          "files": {}}
    if man_c != man_wt:
        P.append("I2 D8 manifest worktree != commit")
    for h, p in man:
        b = C.git_blob(repo, p)
        wt = repo / p
        row = {"manifest": h, "commit": C.sha(b) if b is not None else None, "worktree": C.sha(wt.read_bytes()) if wt.is_file() else None}
        row["ok"] = row["commit"] == h == row["worktree"]
        if not row["ok"]:
            P.append(f"I2 D8 manifest file {p}")
        i2["files"][p] = row
    # sub-manifests verified at the commit
    sub = {}
    for mpath, prefix in SUB_MANIFESTS.items():
        txt = C.git_blob(repo, mpath)
        rows, bad = 0, []
        for h, p in C.manifest_lines(txt.decode()):
            b = C.git_blob(repo, p)
            if b is None and prefix:
                b = C.git_blob(repo, prefix + p)
            rows += 1
            if b is None or C.sha(b) != h:
                bad.append(p)
        sub[mpath] = {"files": rows, "mismatch": bad, "manifest_sha256_at_commit": C.sha(txt),
                      "worktree_equals_commit": (repo / mpath).read_bytes() == txt}
        if bad or not sub[mpath]["worktree_equals_commit"]:
            P.append(f"I2 sub-manifest {mpath}")
    i2["sub_manifests"] = sub
    # GitLab bundle inputs
    inputs = json.loads((gl / "inputs" / "inputs.json").read_text())
    gl_in = {}
    for p, v in inputs["files"].items():
        cp = gl / "inputs" / v["copy"]
        b = C.git_blob(repo, p)
        row = {"recorded": v["sha256"], "copy": C.sha(cp.read_bytes()) if cp.is_file() else None, "commit": C.sha(b) if b is not None else None,
               "manifest": dict((pp, hh) for hh, pp in man).get(p)}
        row["ok"] = row["recorded"] == row["copy"] == row["commit"] == row["manifest"]
        if not row["ok"]:
            P.append(f"I2 gitlab input {p}")
        gl_in[p] = row
    copies = sorted(x.name for x in (gl / "inputs").iterdir() if x.name != "inputs.json")
    i2["gitlab_inputs"] = {"files": gl_in, "count": len(gl_in), "equals_manifest_list": sorted(gl_in) == sorted(man_paths),
                           "unlisted_copies": sorted(set(copies) - {v["copy"] for v in inputs["files"].values()}),
                           "git": inputs.get("git"), "ndss_suite_sha256_now": inputs.get("ndss_suite_sha256_now")}
    if not i2["gitlab_inputs"]["equals_manifest_list"] or i2["gitlab_inputs"]["unlisted_copies"]:
        P.append("I2 gitlab inputs list")
    # Gitea bundle inputs
    gt_in = {}
    for h, p in C.manifest_lines((gt / "inputs" / "SHA256SUMS").read_text()):
        cp = gt / "inputs" / p.replace("/", "_")
        b = C.git_blob(repo, p)
        row = {"recorded": h, "copy": C.sha(cp.read_bytes()) if cp.is_file() else None, "commit": C.sha(b) if b is not None else None,
               "manifest": dict((pp, hh) for hh, pp in man).get(p)}
        row["ok"] = row["recorded"] == row["copy"] == row["commit"] and (row["manifest"] in (None, h))
        if not row["ok"]:
            P.append(f"I2 gitea input {p}")
        gt_in[p] = row
    gcopies = sorted(x.name for x in (gt / "inputs").iterdir() if x.name != "SHA256SUMS")
    i2["gitea_inputs"] = {"files": gt_in, "count": len(gt_in),
                          "unlisted_copies": sorted(set(gcopies) - {p.replace("/", "_") for p in gt_in})}
    if i2["gitea_inputs"]["unlisted_copies"]:
        P.append("I2 gitea unlisted copies")
    # registrations: policies, suites, reused case objects, screen sha
    spec = json.loads(C.git_blob(repo, "journal/wpd/d8/cases_d8.json"))
    gspec = json.loads(C.git_blob(repo, "journal/wpd/d8/cases_d8_gitea.json"))
    reg = {}
    for name, v in spec["policies"].items():
        b = C.git_blob(repo, v["path"])
        reg[f"policy {name}"] = b is not None and C.sha(b) == v["sha256"]
    b = C.git_blob(repo, gspec["policy"]["path"])
    reg["policy gitea backend-1"] = b is not None and C.sha(b) == gspec["policy"]["sha256"]
    for label_, path, shav in (("suite gitlab", spec["ndss_suite"]["path"], spec["ndss_suite"]["sha256"]),
                               ("suite gitea", gspec["suite"]["path"], gspec["suite"]["sha256"]),
                               ("NDSS source suite", spec["ndss_suite"]["source"]["path"], spec["ndss_suite"]["source"]["sha256"]),
                               ("D7b source suite", spec["ndss_suite"]["source_d7b"]["path"], spec["ndss_suite"]["source_d7b"]["sha256"]),
                               ("E2a source suite", gspec["suite"]["source"]["path"], gspec["suite"]["source"]["sha256"])):
        b = C.git_blob(repo, path)
        reg[label_] = b is not None and C.sha(b) == shav

    def objs(path):
        o = json.loads(C.git_blob(repo, path))
        o = o["cases"] if isinstance(o, dict) and "cases" in o else o
        return {c["id"]: c for c in o}
    su, sg = objs(spec["ndss_suite"]["path"]), objs(gspec["suite"]["path"])
    for src, ids, mine in ((spec["ndss_suite"]["source"]["path"], spec["ndss_suite"]["source"]["reused_unchanged"], su),
                           (spec["ndss_suite"]["source_d7b"]["path"], spec["ndss_suite"]["source_d7b"]["reused_unchanged"], su),
                           (gspec["suite"]["source"]["path"], gspec["suite"]["source"]["reused_unchanged"], sg)):
        so = objs(src)
        for cid in ids:
            reg[f"reused {cid} == {src}"] = mine.get(cid) == so.get(cid)
    pf = json.loads((gl / "preflight" / "preflight.json").read_text())
    scr = C.sha(C.git_blob(repo, "journal/wpd/d8/rewrite_screen.py"))
    reg["preflight screen_program_sha256 == commit"] = pf.get("screen_program_sha256") == scr
    reg["inputs.json d4_freeze_manifest_sha256 == commit"] = inputs.get("d4_freeze_manifest_sha256") == C.sha(C.git_blob(repo, "journal/prereg/WPD_D4_FREEZE.sha256"))
    reg["inputs.json ndss_suite == registration"] = (inputs.get("ndss_suite") == spec["ndss_suite"]
                                                     and inputs.get("ndss_suite_sha256_now") == spec["ndss_suite"]["sha256"])
    plan = C.sha(C.git_blob(repo, "journal/wpd/d8/D8_PLAN.md"))
    for name, d in (("late gitlab", lgl), ("late gitea", lgt)):
        lr = json.loads((d / "late_check_d8.json").read_text())
        reg[f"{name} plan_sha256 == commit"] = lr.get("plan_sha256") == plan
        reg[f"{name} git_commit"] = lr.get("git_commit") == C.COMMIT
    i2["registrations_at_commit"] = reg
    for k, v in reg.items():
        if not v:
            P.append(f"I2 {k}")
    # the bundles' own freeze-check files (record): every line OK
    fc = {}
    for name, f in (("gitlab item(D8)", gl / "preflight" / "item_freeze_check.txt"), ("gitlab D7", gl / "preflight" / "D7_freeze_check.txt"),
                    ("gitlab D5", gl / "preflight" / "D5_freeze_check.txt"), ("gitlab D7B", gl / "preflight" / "D7B_freeze_check.txt"),
                    ("gitlab D4", gl / "preflight" / "d4_freeze_check.txt"), ("gitlab NDSS", gl / "preflight" / "ndss_freeze_check.txt"),
                    ("gitea D8", gt / "preflight" / "d8_freeze_check.txt"), ("gitea NDSS", gt / "preflight" / "ndss_freeze_check.txt"),
                    ("late gitea D8", lgt / "preflight" / "d8_freeze_check.txt"), ("late gitea NDSS", lgt / "preflight" / "ndss_freeze_check.txt")):
        lines = [x for x in f.read_text().splitlines() if x.strip()]
        okl = [x for x in lines if x.endswith(": OK") or x.startswith("FREEZE CHECK OK")]
        fc[name] = {"lines": len(lines), "ok_lines": len(okl), "all_ok": len(lines) == len(okl) and len(lines) > 0}
        if not fc[name]["all_ok"]:
            P.append(f"I2 freeze-check file {name}")
    fc["gitlab item(D8) lists the manifest"] = sorted(x.split(": ")[0] for x in (gl / "preflight" / "item_freeze_check.txt").read_text().splitlines() if x.strip()) == sorted(man_paths)
    fc["gitea D8 lists the manifest"] = sorted(x.split(": ")[0] for x in (gt / "preflight" / "d8_freeze_check.txt").read_text().splitlines() if x.strip()) == sorted(man_paths)
    fc["NDSS lock files at commit"] = sub["pilot/prereg/FREEZE.lock"]["files"]
    rep["checks"]["I2_inputs_and_manifests"] = i2
    rep["checks"]["I2b_bundle_freeze_checks"] = fc

    # ---------------- I3 campaign records and dirty flags
    i3 = {}
    cg, ct = json.loads((gl / "campaign.json").read_text()), json.loads((gt / "campaign.json").read_text())
    i3["gitlab_campaign"] = cg
    i3["gitea_campaign"] = ct
    i3["gitlab_campaign_ok"] = cg.get("mode") == "counted" and cg.get("K") == 10 == spec["K"] and cg.get("git_commit") == C.COMMIT \
        and cg.get("cases_file_sha256") == i2["files"]["journal/wpd/d8/cases_d8.json"]["commit"]
    i3["gitea_campaign_ok"] = ct.get("mode") == "counted" and ct.get("K") == 10 == gspec["K"] and ct.get("git_commit") == C.COMMIT \
        and ct.get("cases_file_sha256") == i2["files"]["journal/wpd/d8/cases_d8_gitea.json"]["commit"]
    dirty = {"gitlab inputs.json": inputs["git"].get("dirty") is False and not inputs["git"].get("status_porcelain") and inputs["git"].get("commit") == C.COMMIT}
    gl_runs, gt_runs = [], []
    for cfg in C.GL_CONFIGS:
        for d in sorted((gl / cfg).glob("run*")):
            if d.is_dir():
                r = json.loads((d / "run.json").read_text())
                gl_runs.append(r.get("git_commit") == C.COMMIT and r.get("git_dirty_inputs") is False and not r.get("git_status_inputs"))
    for cfg in C.GT_CONFIGS:
        for d in sorted((gt / cfg).glob("run*")):
            if d.is_dir():
                m = json.loads((d / "d8_meta.json").read_text())
                r = json.loads((d / "run_v3.json").read_text())
                gt_runs.append(m.get("git_commit") == C.COMMIT == r.get("git_commit") and m.get("git_dirty_inputs") is False
                               and r.get("git_dirty") is False and not r.get("git_status_tracked"))
    dirty["gitlab run.json (40)"] = len(gl_runs) == 40 and all(gl_runs)
    dirty["gitea d8_meta + run_v3 (20)"] = len(gt_runs) == 20 and all(gt_runs)
    for name, d in (("late gitlab", lgl), ("late gitea", lgt)):
        first = (d / "LATE_RUN_LOG.txt").read_text().splitlines()[:3]
        dirty[f"{name} log header: commit, D8 freeze OK, tree clean"] = any(C.COMMIT in x for x in first) and any("D8 freeze: OK" in x for x in first) \
            and any("tree clean" in x for x in first)
    i3["dirty_flags"] = dirty
    for k, v in list(dirty.items()) + [("gitlab campaign", i3["gitlab_campaign_ok"]), ("gitea campaign", i3["gitea_campaign_ok"])]:
        if not v:
            P.append(f"I3 {k}")
    rep["checks"]["I3_records"] = i3

    # ---------------- I4 run folders
    sel = {}
    for b, cfgs in ((gl, C.GL_CONFIGS), (gt, C.GT_CONFIGS)):
        for cfg in cfgs:
            dirs = sorted(p.name for p in (b / cfg).iterdir() if p.is_dir())
            exp = [f"run{k}" for k in range(1, 11)]
            sel[cfg] = {"dirs": len(dirs), "exactly_run1_to_run10": sorted(dirs) == sorted(exp),
                        "reruns": [x for x in dirs if re.fullmatch(r"run\d+r\d*", x)], "other": [x for x in dirs if x not in exp]}
            if not sel[cfg]["exactly_run1_to_run10"]:
                P.append(f"I4 {cfg}")
        extra_top = sorted(p.name for p in b.iterdir() if p.is_dir() and p.name not in cfgs + ["inputs", "preflight", "principal"])
        sel[f"{b.name} other top folders"] = extra_top
    rep["checks"]["I4_run_folders"] = sel

    # ---------------- I5 token scan (values never printed)
    pat_prefixed = re.compile(r"\bgl(?:pat|oas|dt|rt|cbt|ptt|ft|imt|agent|soat|ffct|wt|sa)-[A-Za-z0-9_\-.]{16,}")
    pat_gitea = re.compile(r"(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])")
    pat_hdr = re.compile(r"""(?i)["']?(private-token|authorization|x-gitlab-token|job-token|proxy-authorization|cookie|"""
                         r"""streamable_http_auth_token|gitlab_personal_access_token|gitea_access_token|gitea_token|gitlab_token_[a-z_]+|"""
                         r"""gitlab_oracle_token|token)["']?\s*[:=]\s*(.{0,80})""")
    pat_bearer = re.compile(r"(?i)\bbearer\s+(\S{1,120})")
    known_hex = {C.COMMIT}
    tok = {"gitlab_prefixed": [], "credential_fields": {}, "bearer": {}, "non_placeholder": [], "hex40_strings": {}, "placeholders": {}}

    def vclass(v: str) -> str:
        v = v.strip().lstrip("\"'")
        if v.startswith("[REDACTED:") or re.match(r"(?i)bearer\s+\[REDACTED:", v):
            return "placeholder"
        if re.match(r"(null|\{|\[|true|false|\}|,|\")", v) or v == "":
            return "structural"
        if re.match(r"\$\{|<|/", v):
            return "reference/path"
        return "VALUE"
    for b in (gl, gt, lgl, lgt):
        for f in sorted(b.rglob("*")):
            if not f.is_file():
                continue
            rel = f"{b.name}/{f.relative_to(b)}"
            scope = "inputs(committed)" if "/inputs/" in f"/{f.relative_to(b)}" else "run-artefacts"
            t = f.read_bytes().decode("utf-8", errors="replace")
            for m in pat_prefixed.finditer(t):
                s = m.group(0)
                hits = subprocess.run(["git", "-C", str(repo), "grep", "-l", "-F", s, C.COMMIT, "--", "journal", "pilot"],
                                      capture_output=True, text=True).stdout.split()
                body = s.split("-", 1)[1]
                tok["gitlab_prefixed"].append({"file": rel, "scope": scope, "prefix": s[:6], "length": len(s),
                                               "committed_literal_at_commit": [x.split(":", 1)[1] for x in hits],
                                               "body_all_uppercase_letters": body.isalpha() and body.isupper(),
                                               "classified": "committed test literal (not a token shape)" if hits and body.isalpha() and body.isupper() else "UNEXPLAINED"})
            for m in pat_hdr.finditer(t):
                cls = vclass(m.group(2))
                if scope.startswith("inputs") and cls == "VALUE":
                    cls = "source-text"
                if cls == "VALUE" and re.fullmatch(r"[A-Za-z_][\w.\-]*\"?,?", m.group(2).strip().split()[0] if m.group(2).strip() else ""):
                    cls = "word" if not re.search(r"\d", m.group(2)[:40]) else cls
                key = f"{scope}|{m.group(1).lower()}|{cls}"
                tok["credential_fields"][key] = tok["credential_fields"].get(key, 0) + 1
                if cls == "VALUE":
                    tok["non_placeholder"].append({"file": rel, "key": m.group(1).lower(), "value_length": len(m.group(2))})
            for m in pat_bearer.finditer(t):
                v = m.group(1)
                cls = "placeholder" if v.startswith("[REDACTED:") else ("text" if scope.startswith("inputs") or not re.fullmatch(r"[A-Za-z0-9_\-.=+/]{20,}", v.rstrip("\",'")) else "VALUE")
                key = f"{scope}|{cls}"
                tok["bearer"][key] = tok["bearer"].get(key, 0) + 1
                if cls == "VALUE":
                    tok["non_placeholder"].append({"file": rel, "key": "bearer", "value_length": len(v)})
            for m in pat_gitea.finditer(t):
                s = m.group(0)
                ctx = t[max(0, m.start() - 40):m.start()]
                cls = ("commit" if s in known_hex else "sha/digest context" if re.search(r"(sha|digest|commit|txid|id|discussion|revision|key)", ctx, re.I)
                       else "OTHER")
                key = f"{scope}|{cls}"
                tok["hex40_strings"][key] = tok["hex40_strings"].get(key, 0) + 1
            for m in re.finditer(r"\[REDACTED:([A-Z_]+)\]", t):
                tok["placeholders"][m.group(1)] = tok["placeholders"].get(m.group(1), 0) + 1
    tok["non_placeholder_count"] = len(tok["non_placeholder"])
    tok["non_placeholder"] = tok["non_placeholder"][:50]
    if any(x["classified"] == "UNEXPLAINED" for x in tok["gitlab_prefixed"]):
        P.append("I5 unexplained GitLab-prefixed string")
    if tok["non_placeholder_count"]:
        P.append("I5 credential field with a value")
    rep["checks"]["I5_tokens"] = tok
    rep["problems"] = P
    rep["ok"] = not P
    (out / "integrity.json").write_text(json.dumps(rep, indent=1) + "\n")
    print("worktree:", rep["worktree"])
    print("I1:", {k: (v["sha_ok"], v["members"], v["folder_files"], len(v["members_differ"]), len(v["folder_files_not_in_zip"])) for k, v in i1.items()})
    print("I2: D8 manifest", i2["d8_manifest_files"], "files; worktree==commit", i2["d8_manifest_worktree_equals_commit"],
          "all ok", all(v["ok"] for v in i2["files"].values()), "| sub-manifests", {k: (v["files"], v["mismatch"]) for k, v in sub.items()})
    print("I2: gitlab inputs", i2["gitlab_inputs"]["count"], all(v["ok"] for v in gl_in.values()), "== manifest list", i2["gitlab_inputs"]["equals_manifest_list"],
          "| gitea inputs", i2["gitea_inputs"]["count"], all(v["ok"] for v in gt_in.values()))
    print("I2: registrations", all(reg.values()), {k: v for k, v in reg.items() if not v}, "| freeze-check files", fc)
    print("I3:", i3["gitlab_campaign_ok"], i3["gitea_campaign_ok"], dirty)
    print("I4:", {k: v for k, v in sel.items()})
    print("I5: prefixed", [(x["file"], x["classified"]) for x in tok["gitlab_prefixed"]], "non-placeholder", tok["non_placeholder_count"],
          "fields", tok["credential_fields"], "bearer", tok["bearer"], "hex40", tok["hex40_strings"], "placeholders", tok["placeholders"])
    print("PROBLEMS:", P)
    return 0 if not P else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
