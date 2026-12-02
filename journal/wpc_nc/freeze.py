"""Freeze-manifest coverage for WP-C / Nextcloud.

A counted run needs `journal/prereg/WPC_NC_FREEZE.sha256` (sha256sum lines, paths from the repository
root). `sha256sum --check` proves the listed files are unchanged; this module proves the list covers every
input of the measurement:

    journal/wpc_nc/**/*.py (tests and simulator included), journal/wpc_nc/pytest.ini, the F-3 test fixture
    journal/wpc_nc/tests/pilot_f3_trace_events.json,
    journal/wpc_nc/cases.json, compose.yml, mcp/Dockerfile, POLICY_BRIEF.md,
    journal/wpc_nc/policies/toolhive_authz.json, agentgateway.yaml, POLICY_INPUTS.json,
    journal/scripts/wpcnc_run.sh, journal/scripts/wpc_thv.sh (sourced), journal/prereg/WPC_NC_PLAN.md,
    every module of the generic package `wpc` that this backend loads (runner, pdp, the Stuga helpers it
    reuses, the fake gateway), and the NDSS harness modules behind `wpc.ndss`,

and that cases.json is no longer "proposed" and POLICY_INPUTS.json is "confirmed", names the brief by its
sha256 and records that every placeholder is compared exactly (r2; `policy_gate.nc_problems`).

    python3 -m wpc_nc.freeze list
    python3 -m wpc_nc.freeze check --manifest FILE
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List

JOURNAL = Path(__file__).resolve().parents[1]
ROOT = JOURNAL.parent
FIXED = ["journal/wpc_nc/pytest.ini", "journal/wpc_nc/cases.json", "journal/wpc_nc/compose.yml",
         "journal/wpc_nc/mcp/Dockerfile", "journal/wpc_nc/POLICY_BRIEF.md",
         "journal/wpc_nc/policies/toolhive_authz.json", "journal/wpc_nc/policies/agentgateway.yaml",
         "journal/wpc_nc/policies/POLICY_INPUTS.json", "journal/scripts/wpcnc_run.sh", "journal/scripts/wpc_thv.sh",
         "journal/prereg/WPC_NC_PLAN.md",
         "journal/wpc_nc/tests/pilot_f3_trace_events.json"]          # pilot F-3: the real trace sequences tested


def loaded_modules() -> List[str]:
    """Files of `wpc` and of the NDSS harness that are loaded when this backend's code is imported."""
    from wpc import ndss
    from . import adapter, analysis, derive_policies, policy_gate, runner, seed, state  # noqa: F401
    from .sim import fake_nextcloud, harness  # noqa: F401
    out = []
    for m in list(sys.modules.values()):
        f = getattr(m, "__file__", None)
        if not f:
            continue
        p = Path(f).resolve()
        if p.is_relative_to((JOURNAL / "wpc").resolve()) or p.is_relative_to(ndss.HARNESS.resolve()):
            out.append(str(p.relative_to(ROOT.resolve())))
    return sorted(set(out))


def required_paths(root: Path = ROOT) -> List[str]:
    code = sorted(str(p.relative_to(root)) for p in (root / "journal" / "wpc_nc").rglob("*.py")
                  if "__pycache__" not in p.parts)
    return sorted(set(code) | set(FIXED) | set(loaded_modules()))


def manifest_paths(manifest: Path) -> List[str]:
    out = []
    for ln in Path(manifest).read_text().splitlines():
        parts = ln.split(None, 1)
        if len(parts) == 2 and len(parts[0]) == 64:
            out.append(parts[1].lstrip("*").strip())
    return out


def check(manifest: Path, root: Path = ROOT) -> List[str]:
    problems = []
    listed = set(manifest_paths(manifest))
    for p in required_paths(root):
        if p not in listed:
            problems.append(f"not in the freeze manifest: {p}")
        if not (root / p).is_file():
            problems.append(f"missing file: {p}")
    try:
        cases = json.loads((root / "journal/wpc_nc/cases.json").read_text())
        if cases.get("status") == "proposed" or [c["id"] for c in cases["cases"] if c.get("status") == "proposed"]:
            problems.append("cases.json is still \"proposed\" (the freeze sets the status after the pilot)")
    except (OSError, ValueError, KeyError) as e:
        problems.append(f"cases.json unreadable: {e}")
    try:
        from wpc.stuga import policy_gate as spg
        from . import policy_gate as pg
        doc = json.loads((root / "journal/wpc_nc/policies/POLICY_INPUTS.json").read_text(), object_pairs_hook=spg._no_dups)
        why = spg.schema_problems(doc)
        # r2: brief_sha256 must be the brief's hash (N-9) and the verifier must have recorded exact comparison (N-4)
        why = why or pg.nc_problems(doc, root / "journal/wpc_nc/POLICY_BRIEF.md")
        problems += [f"POLICY_INPUTS.json: {w}" for w in why]
    except (OSError, ValueError) as e:
        problems.append(f"POLICY_INPUTS.json unreadable: {e}")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wpc_nc.freeze")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    c = sub.add_parser("check")
    c.add_argument("--manifest", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "list":
        print("\n".join(required_paths()))
        return 0
    problems = check(Path(a.manifest))
    for p in problems:
        print(p, file=sys.stderr)
    print(f"RESULT wpc nextcloud freeze-coverage: {'PASS' if not problems else 'FAIL'} problems={len(problems)}")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
