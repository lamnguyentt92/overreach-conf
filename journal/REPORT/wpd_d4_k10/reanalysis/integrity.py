#!/usr/bin/env python3
"""Independent integrity checks for the D4 counted bundle (re-analyst's own code).

Usage: python3 -I integrity.py <zip> <unpacked_campaign_dir> <repo_root> > integrity.json
Read-only: never writes into the bundle or the repository.
"""
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

EXPECTED_ZIP = "125500c1193a5e43a2ee282a0cefdc70b35aa6211de40b9933b12407f81d7f4c"
FROZEN = {  # bundle inputs/<name> -> repo path (as listed in the freeze manifest)
    "D4_PLAN.md": "journal/wpd/d4/D4_PLAN.md",
    "cases_d4.json": "journal/wpd/d4/cases_d4.json",
    "compose.d4.yml": "journal/wpd/d4/compose.d4.yml",
    "run_d4.py": "journal/wpd/d4/run_d4.py",
    "wpd_d4_run.sh": "journal/scripts/wpd_d4_run.sh",
    "test_d4.py": "journal/wpd/tests/test_d4.py",
}


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main() -> None:
    zpath, camp, repo = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out = {}
    zb = zpath.read_bytes()
    out["zip_sha256"] = sha(zb)
    out["zip_sha256_ok"] = out["zip_sha256"] == EXPECTED_ZIP

    # zip members vs unpacked tree (byte-identical?)
    z = zipfile.ZipFile(zpath)
    prefix = camp.name + "/"
    names = [n for n in z.namelist() if not n.endswith("/")]
    mism, missing = [], []
    for n in names:
        rel = n[len(prefix):] if n.startswith(prefix) else None
        if rel is None:
            mism.append(("outside_prefix", n))
            continue
        p = camp / rel
        if not p.is_file():
            missing.append(rel)
            continue
        if sha(z.read(n)) != sha(p.read_bytes()):
            mism.append(("content", rel))
    unpacked = sorted(str(p.relative_to(camp)) for p in camp.rglob("*") if p.is_file())
    extra = sorted(set(unpacked) - {n[len(prefix):] for n in names if n.startswith(prefix)})
    out["zip_vs_unpacked"] = {"members": len(names), "unpacked_files": len(unpacked),
                              "mismatch": mism, "missing_in_unpacked": missing, "extra_in_unpacked": extra}

    # freeze manifest vs repo vs bundle inputs
    man = {}
    for line in (repo / "journal/prereg/WPD_D4_FREEZE.sha256").read_text().splitlines():
        if line.strip():
            h, p = line.split(None, 1)
            man[p.strip()] = h
    inputs_json = json.loads((camp / "inputs/inputs.json").read_text())
    rows = []
    for bname, rpath in FROZEN.items():
        bh = sha((camp / "inputs" / bname).read_bytes())
        rh = sha((repo / rpath).read_bytes())
        try:
            ch = sha(subprocess.run(["git", "-C", str(repo), "show",
                                     f"{inputs_json['git']['commit']}:{rpath}"],
                                    capture_output=True, check=True).stdout)
        except Exception as e:  # noqa: BLE001
            ch = f"error {e}"
        rows.append({"file": rpath, "manifest": man.get(rpath), "bundle": bh, "repo_now": rh,
                     "at_campaign_commit": ch, "inputs_json": inputs_json["files"].get(rpath, {}).get("sha256"),
                     "all_equal": len({man.get(rpath), bh, rh, ch,
                                       inputs_json["files"].get(rpath, {}).get("sha256")}) == 1})
    out["frozen_inputs"] = rows
    out["manifest_entries"] = sorted(man)
    out["manifest_extra_or_missing"] = sorted(set(man) ^ set(FROZEN.values()))
    suite = repo / "pilot/testbed/policies_v3/suite_gl.json"
    cases = json.loads((repo / "journal/wpd/d4/cases_d4.json").read_text())
    out["ndss_suite"] = {"sha_repo": sha(suite.read_bytes()), "registered": cases["ndss_suite"]["sha256"],
                         "inputs_json": inputs_json["ndss_suite"]["sha256"],
                         "inputs_json_now": inputs_json.get("ndss_suite_sha256_now")}
    out["git"] = inputs_json["git"]

    # campaign.json
    cj = json.loads((camp / "campaign.json").read_text())
    out["campaign"] = cj
    out["campaign_checks"] = {
        "mode_counted": cj.get("mode") == "counted",
        "K_10": cj.get("K") == 10 == cases["K"],
        "with_reference": cj.get("with_reference") is True,
        "cases_sha_equals_frozen": cj.get("cases_file_sha256") == man.get("journal/wpd/d4/cases_d4.json"),
        "commit_equals_inputs_json": cj.get("git_commit") == inputs_json["git"]["commit"],
        "allowed_ids": cj.get("allowed_project_ids") == cases["allowed_project_ids"].replace(
            "{granted_project_id}", str(cj.get("granted_project_id"))),
        "resume_flags": cj.get("resume_flags"),
    }
    pf = json.loads((camp / "preflight/preflight.json").read_text())
    out["preflight"] = {"ok": pf.get("ok"), "mode": pf.get("mode"), "env_set": pf["env"]["set"],
                        "not_registered": pf["env"]["not_registered"], "baseline": pf.get("baseline"),
                        "fingerprint": pf.get("fingerprint"), "baseline_eq_campaign": pf.get("baseline") == cj["baseline"],
                        "acl_verify": pf.get("acl_verify"), "credcheck": pf.get("credcheck"),
                        "tracked_issue_links": pf.get("tracked_issue_links"), "problems": pf.get("problems")}
    out["preflight_texts"] = {p.name: p.read_text() for p in sorted((camp / "preflight").glob("*.txt"))}
    out["inputs_json_environment"] = inputs_json.get("environment")

    # run log: seed checks before / after, overrides, campaign header, extra events
    log = (camp / "D4_RUN_LOG.txt").read_text()
    seed = [l.strip() for l in log.splitlines() if l.startswith("RESULT d4-seed-check")]
    out["run_log"] = {
        "seed_checks": seed,
        "header": [l for l in log.splitlines()[:12]],
        "run_starts": re.findall(r"^== run (\d+)/(\d+) \((\d\d:\d\d:\d\d)\)", log, re.M),
        "result_lines": len(re.findall(r"^\s+RESULT d4 \S+/run\d+r?:", log, re.M)),
        "lines_mentioning_rerun_abort_invalid": [l for l in log.splitlines()
                                                 if re.search(r"rerun|abort|invalid|INCOMPLETE|failed|error", l, re.I)
                                                 and "RESULT d4 " not in l][:40],
    }
    json.dump(out, sys.stdout, indent=1, default=str)


if __name__ == "__main__":
    main()
