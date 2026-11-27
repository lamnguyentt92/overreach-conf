#!/usr/bin/env python3
"""Coder-2 tool for the census-3 reliability check (CENSUS3_PLAN §6). Standard library only.

    python3 -I scripts/coder2.py practice      # 5 practice units, the answer is shown after each
    python3 -I scripts/coder2.py code          # code the validation units; resumes where you stopped
    python3 -I scripts/coder2.py status        # progress
    python3 -I scripts/coder2.py redo ORDER    # code one unit again (the old answer is backed up first)

Inputs: validation/sample.json, validation/packets/, validation/practice.json. Outputs:
validation/validation_coder2.jsonl (one row per unit) and validation/practice_coder2.jsonl.
This tool reads packets only; it never opens coder 1's coding sheet.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VAL = ROOT / "validation"
OUT = VAL / "validation_coder2.jsonl"
PRACTICE_OUT = VAL / "practice_coder2.jsonl"
PAGE = 40

MULTI = {"m": "MULTI", "n": "NOT", "u": "UNKNOWN"}
AXIS = {"r": "PROJ-REL", "c": "PROJ-CONTAIN", "e": "PROJ-EXPAND", "n": "NONE", "u": "UNCLEAR"}
CRED = {"s": "SHARED", "p": "PER_USER", "b": "BOTH", "u": "UNKNOWN"}


class Quit(Exception):
    pass


def ask(prompt: str, choices: dict | None = None, allow_empty: bool = False, view=None) -> str:
    """Ask until a valid answer; 'q' quits, 'v' pages the packet when a viewer is given."""
    while True:
        try:
            a = input(prompt).strip()
        except EOFError:
            raise Quit
        low = a.lower()
        if low == "q":
            raise Quit
        if low == "v" and view is not None:
            view()
            continue
        if choices is None:
            if a or allow_empty:
                return a
            continue
        if low in choices:
            return choices[low]
        print("   please type one of: " + " / ".join(choices) + (" (v = view packet)" if view else ""))


def page(path: Path) -> None:
    lines = path.read_text().splitlines()
    for i in range(0, len(lines), PAGE):
        print("\n".join(lines[i:i + PAGE]))
        if i + PAGE < len(lines):
            try:
                if input(f"-- {min(i + PAGE, len(lines))}/{len(lines)} lines; Enter = more, s = stop -- ").strip().lower() == "s":
                    return
            except EOFError:
                return


def load_rows(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.open() if l.strip()] if path.exists() else []


def write_rows(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def upsert(path: Path, row: dict) -> None:
    """One row per unit: a new answer for a unit replaces its old one (the old file is backed up first)."""
    rows = load_rows(path)
    if any(r["unit"] == row["unit"] for r in rows):
        backup = path.with_name(f"{path.stem}.backup-{time.strftime('%Y%m%d-%H%M%S')}{path.suffix}")
        backup.write_text(path.read_text())
        rows = [r for r in rows if r["unit"] != row["unit"]]
    rows.append(row)
    rows.sort(key=lambda r: int(r["order"]))
    write_rows(path, rows)


def questions(view=None) -> dict:
    """The coding questions, in the guide's order. Returns the answer fields."""
    a = {"multi_user": ask("1) Multi-user?  [m]ULTI / [n]OT / [u]NKNOWN : ", MULTI, view=view),
         "codable": None, "uncodable_reason": None, "axis1": None, "proj_tools": None,
         "related_types": None, "cred": None}
    if a["multi_user"] != "MULTI":
        return a
    a["codable"] = ask("2) Codable (a tool list can be read)?  [y]es / [n]o : ", {"y": True, "n": False}, view=view)
    if not a["codable"]:
        a["uncodable_reason"] = ask("   why not (one line): ")
        return a
    a["axis1"] = ask("3) Axis 1?  [r]EL / [c]ONTAIN / [e]XPAND / [n]ONE / [u]NCLEAR : ", AXIS, view=view)
    if a["axis1"].startswith("PROJ"):
        a["proj_tools"] = ask("   tool(s) that meet the three conditions: ")
        a["related_types"] = ask("   related object type(s) returned: ")
    a["cred"] = ask("4) CRED?  [s]HARED / [p]ER_USER / [b]OTH / [u]NKNOWN : ", CRED, view=view)
    return a


def code_unit(s: dict, i: int, n: int) -> dict | None:
    md = VAL / "packets" / f"{int(s['order']):04d}.md"
    print("\n" + "=" * 78)
    print(f"[{i}/{n}] Unit {s['order']} — {s['name']}")
    print(f"Packet: {md.relative_to(ROOT)}   (open it in an editor, or type v at a question to page it here)")
    view = lambda: page(md)  # noqa: E731
    while True:
        a = questions(view)
        a["notes"] = ask("5) Note (optional, Enter to skip): ", allow_empty=True) or None
        c = ask("Save?  [y]es / [r]edo this unit / [s]kip it for now : ", {"y": "y", "r": "r", "s": "s"})
        if c == "s":
            return None
        if c == "y":
            return {"order": int(s["order"]), "unit": s["unit"], "name": s["name"], "category": s["category"],
                    "coder": "c2", **a, "coded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def cmd_code(only: int | None = None) -> int:
    sample = json.loads((VAL / "sample.json").read_text())["sample"]
    done = {r["unit"] for r in load_rows(OUT)}
    todo = [s for s in sample if (only is None and s["unit"] not in done) or (only is not None and int(s["order"]) == only)]
    if only is not None and not todo:
        print(f"order {only} is not in the validation sample")
        return 1
    print(f"{len(done)} of {len(sample)} done; {len(todo)} to code now. Type q at any question to stop.")
    try:
        for s in todo:
            row = code_unit(s, sample.index(s) + 1, len(sample))
            if row:
                upsert(OUT, row)
                print(f"   saved ({len(load_rows(OUT))}/{len(sample)})")
    except (Quit, KeyboardInterrupt):
        print("\nStopped. Your saved answers are kept; run the same command to continue.")
    return 0


def cmd_status() -> int:
    sample = json.loads((VAL / "sample.json").read_text())["sample"]
    rows = load_rows(OUT)
    print(f"validation: {len(rows)} of {len(sample)} units coded -> {OUT.relative_to(ROOT)}")
    left = [s["order"] for s in sample if s["unit"] not in {r['unit'] for r in rows}]
    print("still to code:", left if left else "none")
    print(f"practice: {len(load_rows(PRACTICE_OUT))} answers -> {PRACTICE_OUT.relative_to(ROOT)}")
    return 0


def show_practice(u: dict) -> None:
    print("\n" + "=" * 78)
    print(f"Practice {u['id']}: {u['name']}\nBackend: {u['backend']}\nTools:")
    for t in u["tools"]:
        print(f"  - {t['name']}: {t['summary']}")
    print(f"Credentials: {u['credentials']}\nBackend fact: {u['fact']}\n")


def cmd_practice() -> int:
    units = json.loads((VAL / "practice.json").read_text())["units"]
    score = 0
    try:
        for u in units:
            show_practice(u)
            a = questions()
            key = u["answer"]
            ok = a["multi_user"] == key["multi_user"] and a.get("axis1") == key["axis1"] and a.get("cred") == key["cred"]
            score += ok
            print(f"\n   Answer: {key['multi_user']}, axis1 {key['axis1']}, CRED {key['cred']}"
                  + (f", tools: {key['proj_tools']}" if key["proj_tools"] else ""))
            print(f"   Why: {key['why']}")
            print("   -> " + ("same as the answer" if ok else "different from the answer: re-read the guide section"))
            upsert(PRACTICE_OUT, {"order": units.index(u) + 1, "unit": u["id"], **a, "matches_answer": ok,
                                  "coded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
            ask("Enter to continue: ", allow_empty=True)
    except (Quit, KeyboardInterrupt):
        print("\nStopped.")
    print(f"\nPractice: {score} of {len(units)} matched the answers.")
    return 0


def main(argv=None) -> int:
    a = sys.argv[1:] if argv is None else argv
    if not a or a[0] not in ("practice", "code", "status", "redo"):
        print(__doc__)
        return 2
    if a[0] == "practice":
        return cmd_practice()
    if a[0] == "status":
        return cmd_status()
    if a[0] == "redo":
        return cmd_code(only=int(a[1]))
    return cmd_code()


if __name__ == "__main__":
    raise SystemExit(main())
