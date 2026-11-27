"""g3.suite — build a G3 suite from a frozen reference suite (G3_PLAN.md §3).

  PYTHONPATH=harness python3 -m overreach_pilot.g3.suite --ref testbed/policies_v3/suite_v4.json \
      --out testbed/policies_g3/suite_g3_122.json

Keeps every case whose setup is empty or consists only of `issue_write`/`add_dependency` steps, unchanged and in
order; lists the excluded cases with their setup steps in <out>.excluded.json.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def keep(case: dict) -> bool:
    return all(s.get("tool") == "issue_write" and (s.get("arguments") or {}).get("method") == "add_dependency"
               for s in case.get("setup") or [])


def build(ref: list) -> tuple:
    kept = [c for c in ref if keep(c)]
    excluded = [{"id": c["id"], "setup": [f"{s.get('tool')}:{(s.get('arguments') or {}).get('method')}"
                                          for s in c.get("setup") or []]} for c in ref if not keep(c)]
    return kept, excluded


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    kept, excluded = build(json.loads(Path(a.ref).read_text()))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(kept, indent=2) + "\n")
    Path(str(out) + ".excluded.json").write_text(json.dumps({"ref": a.ref, "excluded": excluded}, indent=2) + "\n")
    print(f"g3 suite: {len(kept)} cases kept, {len(excluded)} excluded ({', '.join(e['id'] for e in excluded)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
