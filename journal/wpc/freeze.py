"""Freeze-manifest coverage for WP-C / Stuga (review F-11).

A counted run needs `journal/prereg/WPC_STUGA_FREEZE.sha256` (sha256sum lines, paths from the
repository root, as WPF_FREEZE.sha256). `sha256sum --check` only proves that the listed files are
unchanged; this module proves that the list covers every input of the measurement:

    journal/wpc/**/*.py (tests included), journal/wpc/pytest.ini, journal/scripts/wpc_run.sh, wpc_thv.sh,
    journal/wpc/stuga/cases.json, compose.yml, POLICY_BRIEF.md,
    journal/wpc/stuga/policies/toolhive_authz.json, policies/agentgateway.yaml, policies/POLICY_INPUTS.json,
    journal/prereg/WPC_STUGA_PLAN.md

and that cases.json is no longer `"status": "proposed"`.

    python3 -m wpc.freeze list                      # the paths a manifest must cover
    python3 -m wpc.freeze check --manifest FILE     # exit 1 with the problems
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List

JOURNAL = Path(__file__).resolve().parents[1]
ROOT = JOURNAL.parent
FIXED = ["journal/wpc/pytest.ini", "journal/scripts/wpc_run.sh", "journal/scripts/wpc_thv.sh", "journal/wpc/stuga/cases.json",
         "journal/wpc/stuga/compose.yml", "journal/wpc/stuga/POLICY_BRIEF.md",
         "journal/wpc/stuga/policies/toolhive_authz.json", "journal/wpc/stuga/policies/agentgateway.yaml",
         "journal/wpc/stuga/policies/POLICY_INPUTS.json",
         "journal/prereg/WPC_STUGA_PLAN.md"]                  # the registered plan itself cannot change after the freeze


# The NDSS harness modules that `wpc/ndss.py` imports (directly or through them), as a separate group.
# PENDING THE AUTHOR'S DECISION (plan section 15, O-3): `list --harness` prints them; `check` does not require
# them, but a manifest that lists one of them must list all of them.
HARNESS = ["pilot/harness/overreach_pilot/__init__.py",
           "pilot/harness/overreach_pilot/capture/__init__.py",
           "pilot/harness/overreach_pilot/capture/mcp_probe.py",
           "pilot/harness/overreach_pilot/capture/pdp_extract.py",
           "pilot/harness/overreach_pilot/capture/redact.py",
           "pilot/harness/overreach_pilot/realmode/__init__.py",
           "pilot/harness/overreach_pilot/realmode/run_v3.py",
           "pilot/harness/overreach_pilot/realmode/smoke.py",
           "pilot/harness/overreach_pilot/witness.py"]


def harness_paths() -> List[str]:
    return sorted(HARNESS)


def imported_harness_modules() -> List[str]:
    """The files under pilot/harness that are loaded when the runner is imported (to keep HARNESS honest)."""
    import sys as _sys
    from . import ndss, pdp, runner  # noqa: F401
    out = []
    for m in list(_sys.modules.values()):
        f = getattr(m, "__file__", None)
        if f and Path(f).resolve().is_relative_to(ndss.HARNESS.resolve()):
            out.append(str(Path(f).resolve().relative_to(ROOT.resolve())))
    return sorted(set(out))


def required_paths(root: Path = ROOT) -> List[str]:
    code = sorted(str(p.relative_to(root)) for p in (root / "journal" / "wpc").rglob("*.py")
                  if "__pycache__" not in p.parts)
    return sorted(set(code) | set(FIXED))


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
    have = [p for p in HARNESS if p in listed]
    if have and len(have) != len(HARNESS):
        problems += [f"the manifest lists part of the NDSS harness group but not: {p}" for p in HARNESS if p not in listed]
    try:
        cases = json.loads((root / "journal/wpc/stuga/cases.json").read_text())
        still = [c["id"] for c in cases["cases"] if c.get("status") == "proposed"]
        if cases.get("status") == "proposed" or still:
            problems.append("cases.json is still \"proposed\" (freeze sets the status after the pilot)")
    except (OSError, ValueError, KeyError) as e:
        problems.append(f"cases.json unreadable: {e}")
    try:
        from .stuga import policy_gate as pg
        doc = json.loads((root / "journal/wpc/stuga/policies/POLICY_INPUTS.json").read_text(), object_pairs_hook=pg._no_dups)
        problems += [f"POLICY_INPUTS.json: {w}" for w in pg.schema_problems(doc)]     # includes status == "confirmed"
    except (OSError, ValueError) as e:
        problems.append(f"POLICY_INPUTS.json unreadable: {e}")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wpc.freeze")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list")
    ls.add_argument("--harness", action="store_true",
                    help="print the NDSS harness group instead (pending the author's decision, plan O-3)")
    c = sub.add_parser("check")
    c.add_argument("--manifest", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "list":
        print("\n".join(harness_paths() if a.harness else required_paths()))
        return 0
    problems = check(Path(a.manifest))
    for p in problems:
        print(p, file=sys.stderr)
    print(f"RESULT wpc stuga freeze-coverage: {'PASS' if not problems else 'FAIL'} problems={len(problems)}")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
