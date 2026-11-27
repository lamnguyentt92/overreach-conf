#!/usr/bin/env python3
"""Apply the adjudication of coder-1/coder-2 disagreements (CENSUS3_PLAN §6). Standard library only.

    python3 -I scripts/apply_adjudication.py coding/coding.jsonl validation/adjudication.jsonl coding/coding_adjudicated.jsonl

ADJUDICATION.jsonl is the disagreement sheet written by `report.py pre`, with two fields filled per row:
  final   the fields of coder 1's row that change, e.g. {"axis1": "NONE"} or {"multi_user": "NOT"};
          {} keeps coder 1's row as it is
  reason  one line: why (required, also when nothing changes)
Coder 1's coding.jsonl is never modified. The output holds every coder-1 row; a changed row carries
`adjudicated: {reason, c1_original}`. The script refuses to write if a row is unresolved, names a unit
outside coder 1's sheet, or changes a field other than the coded labels.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

FIELDS = {"multi_user", "codable", "uncodable_reason", "axis1", "cred", "proj_tools", "related_types"}
VALUES = {"multi_user": {"MULTI", "NOT", "UNKNOWN"}, "codable": {True, False},
          "axis1": {"PROJ-REL", "PROJ-CONTAIN", "PROJ-EXPAND", "NONE", "UNCLEAR"},
          "cred": {"SHARED", "PER_USER", "BOTH", "UNKNOWN"}}


def load(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.open() if l.strip()]


def apply(coding: list[dict], adj: list[dict]) -> tuple[list[dict], int]:
    by_unit = {r["unit"]: i for i, r in enumerate(coding)}
    out = [dict(r) for r in coding]
    changed = 0
    for a in adj:
        u = a.get("unit")
        if u not in by_unit:
            raise ValueError(f"unit not in coder 1's sheet: {u}")
        if a.get("final") is None or not a.get("reason"):
            raise ValueError(f"unresolved row (needs final and reason): order {a.get('order')}")
        bad = set(a["final"]) - FIELDS
        if bad:
            raise ValueError(f"order {a.get('order')}: cannot change {sorted(bad)}")
        for k, v in a["final"].items():
            if k in VALUES and v not in VALUES[k]:
                raise ValueError(f"order {a.get('order')}: {k}={v!r} is not a code")
        row = out[by_unit[u]]
        diff = {k: v for k, v in a["final"].items() if row.get(k) != v}
        if diff:
            row["adjudicated"] = {"reason": a["reason"], "c1_original": {k: row.get(k) for k in diff}}
            row.update(diff)
            changed += 1
    return out, changed


def main(argv=None) -> int:
    a = sys.argv[1:] if argv is None else argv
    coding, adj, dst = load(Path(a[0])), load(Path(a[1])), Path(a[2])
    if dst.resolve() == Path(a[0]).resolve():
        raise SystemExit("refusing to overwrite coder 1's sheet")
    rows, changed = apply(coding, adj)
    dst.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    print(f"{len(adj)} adjudicated row(s), {changed} changed coder 1's row -> {dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
