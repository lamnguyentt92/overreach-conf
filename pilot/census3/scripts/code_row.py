#!/usr/bin/env python3
"""Append one validated coding row (coder 1 or coder 2) to a coding sheet.

    python3 -I code_row.py SHEET.jsonl ROW_JSON [--replace REASON] [--packet EVIDENCE_DIR]

With --packet, order/unit/name/category are taken from EVIDENCE_DIR/NNNN.json (a value given in ROW_JSON must
match the packet, or the row is refused).

Enumerations follow CENSUS2_METHOD.md and CENSUS3_PLAN.md. A second row for the same order is refused unless
--replace REASON is given; the replaced row is kept in SHEET.replaced.jsonl with the reason and time.
"""
import json
import sys
import time
from pathlib import Path

ENUMS = {"multi_user": {"MULTI", "NOT", "UNKNOWN"},
         "axis1": {"PROJ-REL", "PROJ-CONTAIN", "PROJ-EXPAND", "NONE", "UNCLEAR", None},
         "cred": {"SHARED", "PER_USER", "BOTH", "UNKNOWN", None},
         "tools_from": {"extracted", "readme", "docs", None}}
REQUIRED = ("order", "unit", "name", "category", "multi_user", "codable", "coder")


def validate(r: dict) -> dict:
    for k in REQUIRED:
        if k not in r:
            raise ValueError(f"missing {k}")
    for k, allowed in ENUMS.items():
        if r.get(k) not in allowed:
            raise ValueError(f"{k}={r.get(k)!r} not in {sorted(x for x in allowed if x)}")
    if r["multi_user"] == "MULTI" and r["codable"] is True:
        if r.get("axis1") is None or r.get("cred") is None or r.get("tools_from") is None:
            raise ValueError("an eligible row needs axis1, cred and tools_from")
        if r["axis1"].startswith("PROJ") and not (r.get("proj_tools") and r.get("related_types") and r.get("quote")):
            raise ValueError("a PROJ row needs proj_tools, related_types and a quote")
        if r.get("quote") and len(r["quote"].split()) > 15:
            raise ValueError("quote longer than 15 words")
    if r["codable"] is not True and r["multi_user"] == "MULTI" and not r.get("uncodable_reason"):
        raise ValueError("an uncodable multi-user row needs uncodable_reason")
    r.setdefault("coded_at", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    return r


def append(sheet: Path, r: dict, replace_reason: str | None = None):
    r = validate(r)
    rows = [json.loads(l) for l in sheet.open()] if sheet.exists() else []
    clash = [x for x in rows if x["order"] == r["order"] and x["coder"] == r["coder"]]
    if clash and not replace_reason:
        raise ValueError(f"order {r['order']} already coded by {r['coder']} (use --replace REASON)")
    if clash:
        with sheet.with_suffix(".replaced.jsonl").open("a") as f:
            for x in clash:
                f.write(json.dumps({**x, "replaced_reason": replace_reason,
                                    "replaced_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
        rows = [x for x in rows if not (x["order"] == r["order"] and x["coder"] == r["coder"])]
    rows.append(r)
    rows.sort(key=lambda x: (x["coder"], x["order"]))
    sheet.write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in rows))


def from_packet(r: dict, evidence: Path) -> dict:
    pkt = json.loads((evidence / f"{int(r['order']):04d}.json").read_text())
    for k in ("unit", "name", "category"):
        if k in r and r[k] != pkt[k]:
            raise ValueError(f"{k}={r[k]!r} does not match the packet ({pkt[k]!r})")
        r[k] = pkt[k]
    return r


if __name__ == "__main__":
    args = sys.argv[1:]
    reason = args[args.index("--replace") + 1] if "--replace" in args else None
    row = json.loads(args[1])
    if "--packet" in args:
        row = from_packet(row, Path(args[args.index("--packet") + 1]))
    append(Path(args[0]), row, reason)
    print("ok")
