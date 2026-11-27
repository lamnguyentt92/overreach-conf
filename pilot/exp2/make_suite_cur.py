#!/usr/bin/env python3
"""E2a suite (EXP2_PLAN §5.1): the 42 E2a cases, ids, arguments and `expect` unchanged — each case object is
copied byte-for-byte (same JSON value) from the frozen backend-1 suite testbed/policies_v3/suite_v4.json, in the
order of exp2/make_predictions_e2a.py. Standard library only.

    python3 -I exp2/make_suite_cur.py      # run from pilot/; writes testbed/policies_v3/suite_cur.json
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "testbed/policies_v3/suite_v4.json"


def main() -> int:
    import importlib.util
    spec = importlib.util.spec_from_file_location("mp", ROOT / "exp2/make_predictions_e2a.py")
    mp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mp)
    ids = mp.cases()
    suite = json.loads(SRC.read_text())
    suite = suite["cases"] if isinstance(suite, dict) else suite
    if len(ids) != len(set(ids)) or len({c["id"] for c in suite}) != len(suite):
        raise SystemExit("duplicate case ids")
    by = {c["id"]: c for c in suite}
    missing = [i for i in ids if i not in by]
    if missing:
        raise SystemExit(f"cases not in the frozen suite: {missing}")
    out = [by[i] for i in ids]
    (ROOT / "testbed/policies_v3/suite_cur.json").write_text(json.dumps(out, indent=2) + "\n")
    print(f"{len(out)} cases -> testbed/policies_v3/suite_cur.json (source sha256 "
          f"{hashlib.sha256(SRC.read_bytes()).hexdigest()[:16]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
