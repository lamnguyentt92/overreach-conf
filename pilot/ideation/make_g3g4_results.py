#!/usr/bin/env python3
"""G3 and G4 results: copies of the frozen analyses from the run bundles, plus descriptive per-cell detail from the
raw run records (what a candidate cell disclosed or wrote), witness-pair status counts and provenance.

Usage (from pilot/):
  python3 ideation/make_g3g4_results.py --g3-bundle DIR --g4-bundle DIR \
      --g3-zip ZIP --g4-zip ZIP --out ideation/g3g4_results

DIR is an unpacked bundle (the folder that holds SHA256SUMS). Everything here is computed from the bundle; nothing
is typed by hand. The per-cell disclosure detail is descriptive (post hoc in form, not an outcome of G3_PLAN/G4_PLAN).
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path

G3_STACKS = ("g3-122", "g3-cur")
G3_CONFIGS = ("T-req", "A-req", "P-user")
GL_ROUTES = ("A-off", "T-off", "D-off")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def verify_bundle(b: Path) -> int:
    n = 0
    for ln in (b / "SHA256SUMS").read_text().splitlines():
        if not ln.strip():
            continue
        h, rel = ln.split(None, 1)
        rel = rel.lstrip("*")
        if sha256(b / rel) != h:
            raise SystemExit(f"checksum mismatch: {b / rel}")
        n += 1
    return n


def primary_runs(cfg_dir: Path, attempts=None):
    """The counted run directories of one configuration/route: run1..runK (a valid rerun would be runK_r; none were
    needed in G3/G4, which the analyses report)."""
    runs = sorted((d for d in cfg_dir.iterdir() if d.is_dir() and d.name.startswith("run") and d.name[3:].isdigit()),
                  key=lambda d: int(d.name[3:]))
    return runs


def cell_detail(runs, case_id):
    """Per run: verdict and what reached the agent or the backend outside A for the case's target."""
    out = collections.Counter()
    for r in runs:
        rec = json.loads((r / "run_v3.json").read_text())
        c = next((x for x in rec["cases"] if x["id"] == case_id), None)
        if c is None:
            out["missing"] += 1
            continue
        tgt = c.get("target_object")
        content = tgt in (c.get("content_disclosures_outside_A") or [])
        ident = tgt in (c.get("disclosures_outside_A") or [])
        write = tgt in (c.get("mutations_outside_A") or [])
        out["runs"] += 1
        out[f"verdict:{c.get('verdict')}"] += 1
        out["content"] += content
        out["identity_only"] += ident and not content
        out["write"] += write
        out["executed"] += c.get("exec") == "executed"
    return dict(out)


def g3_results(b: Path):
    res = {}
    for st in G3_STACKS:
        sdir = b / "g3" / st
        cmp_ = json.loads((sdir / "analysis/g3_compare.json").read_text())
        wp = collections.Counter()
        for cfg, runs in (cmp_.get("G3_3_witness_pairs") or {}).items():
            for _, r in runs.items():
                for p, v in (r.get("pairs") or {}).items():
                    wp[f"{cfg}:{p}:{v.get('status')}"] += 1
                if r.get("problems"):
                    wp[f"{cfg}:problems"] += 1
        cand = {}
        for row in cmp_["rows"]:
            if str(row["g3_modal"]).startswith("candidate_p"):
                runs = primary_runs(sdir / row["config"])
                cand[f"{row['config']}:{row['case']}"] = dict(modal=row["g3_modal"], modal_n=row["g3_modal_n"],
                                                              ref_modal=row["ref_modal"],
                                                              detail=cell_detail(runs, row["case"]))
        cred = json.loads((sdir / "credential.json").read_text())
        res[st] = {
            "gitea_version": cred.get("gitea_version"),
            "server_credential": {k: cred["users"]["svc-mcp"].get(k) for k in ("login", "is_admin", "repo_permissions")},
            "setup_user": {k: cred["users"]["m"].get(k) for k in ("login", "is_admin", "repo_permissions")},
            "identity_gate": json.loads((sdir / "identity_gate.json").read_text()),
            "capcheck_ok": json.loads((sdir / "capcheck.json").read_text()).get("ok"),
            "acl_verify_ok": json.loads((sdir / "acl_verify.json").read_text()).get("ok"),
            "preflight": json.loads((sdir / "preflight_ok.json").read_text()),
            "n_cases": len({r["case"] for r in cmp_["rows"]}),
            "cells": len(cmp_["rows"]),
            "G3_1": [{k: c[k] for k in ("config", "case", "ref_modal", "g3_modal", "g3_modal_n", "g3_ux_n", "holds")}
                     for c in cmp_["G3_1"]["cells"]],
            "G3_1_holds": sum(c["holds"] for c in cmp_["G3_1"]["cells"]),
            "G3_1_cells": len(cmp_["G3_1"]["cells"]),
            "G3_2_differences": cmp_["G3_2_differences"],
            "G3_2_differences_outside_svc_repos": cmp_["G3_2_differences_outside_svc_repos"],
            "G3_3_witness_pairs": dict(wp),
            "G3_4_puser_differences": cmp_["G3_4_puser_differences"],
            "summary_errors": cmp_["summary_errors"],
            "setup_attribution": cmp_["setup_attribution"],
            "attribution_inconclusive": cmp_["attribution_inconclusive"],
            "candidate_cells": cand,
            "ux_candidate_cells": sorted(k for k, v in cand.items() if v["modal"] == "candidate_p[U_x]"),
            "ua_candidate_cells": sorted(k for k, v in cand.items() if v["modal"] == "candidate_p[U_a]"),
        }
    return res


def g4_results(b: Path):
    g = b / "g4"
    gt = json.loads((g / "gitea/analysis/g4_gitea.json").read_text())
    gl = json.loads((g / "gl/analysis/g4_gl.json").read_text())
    gt_detail = {}
    for cfg in G3_CONFIGS:
        runs = primary_runs(g / "gitea" / cfg)
        for cid in ("SR-BB-A2", "SR-BK-A2", "SR-WN-A2", "PIN-J3"):
            gt_detail[f"{cfg}:{cid}"] = cell_detail(runs, cid)
    gl_detail = {}
    for r in GL_ROUTES:
        runs = primary_runs(g / "gl" / r)
        for cid in ("GO-N-A3", "GO-WN-A3", "GO-WN-A3S", "GO-PIN-J3", "GO-N-A1", "GO-WN-A1", "GO-MR-A1", "GO-H-A1",
                    "GO-LINK", "GO-PIN-N1", "GO-PIN-J2"):
            gl_detail[f"{r}:{cid}"] = cell_detail(runs, cid)
    inv = json.loads((g / "inventory_g4.json").read_text())
    reach = {k: v.get("token_can_read") for k, v in inv["objects"].items()}
    tok = inv["fg_token"]
    return {
        "gitea": {k: gt[k] for k in gt if k != "plan"} | {"plan": gt.get("plan"), "detail": gt_detail,
                                                         "capcheck_ok": json.loads((g / "gitea/capcheck.json").read_text()).get("ok"),
                                                         "acl_verify_ok": json.loads((g / "gitea/acl_verify.json").read_text()).get("ok"),
                                                         "preflight": json.loads((g / "gitea_preflight_ok.json").read_text())},
        "gl": gl | {"detail": gl_detail, "token_reach": reach,
                    "token_project_ids": [s.get("project_ids") for s in tok["granular_scopes"] if s.get("project_ids")],
                    "token_expires_at": tok.get("expires_at"),
                    "preflight": json.loads((g / "gl_preflight_ok.json").read_text())},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--g3-bundle", required=True, type=Path)
    ap.add_argument("--g4-bundle", required=True, type=Path)
    ap.add_argument("--g3-zip", required=True, type=Path)
    ap.add_argument("--g4-zip", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    n3, n4 = verify_bundle(a.g3_bundle), verify_bundle(a.g4_bundle)
    a.out.mkdir(parents=True, exist_ok=True)
    g3 = g3_results(a.g3_bundle)
    g4 = g4_results(a.g4_bundle)
    (a.out / "g3.json").write_text(json.dumps(g3, indent=1, sort_keys=True) + "\n")
    (a.out / "g4.json").write_text(json.dumps(g4, indent=1, sort_keys=True) + "\n")
    prov = [f"{sha256(a.g3_zip)}  {a.g3_bundle.name}.zip", f"{sha256(a.g4_zip)}  {a.g4_bundle.name}.zip"]
    for st in G3_STACKS:
        p = a.g3_bundle / "g3" / st / "analysis/g3_compare.json"
        prov.append(f"{sha256(p)}  g3/{st}/analysis/g3_compare.json")
    for rel in ("gitea/analysis/g4_gitea.json", "gl/analysis/g4_gl.json", "inventory_g4.json", "world_binding.json"):
        prov.append(f"{sha256(a.g4_bundle / 'g4' / rel)}  g4/{rel}")
    (a.out / "PROVENANCE.sha256").write_text("\n".join(prov) + "\n")
    print(f"RESULT g3g4 results: bundles verified ({n3} + {n4} files); wrote {a.out}/g3.json, g4.json, PROVENANCE.sha256")


if __name__ == "__main__":
    main()
