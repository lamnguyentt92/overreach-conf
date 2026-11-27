"""g11.typefix — G11 deviation 3 (ideation/G11_DEVIATION_3.md): the type-corrected ToolHive configurations.

ToolHive passes the JSON number `issue_number` to Cedar as a decimal (`decimal("1.0")`); every G11 brief said the
arguments are strings, and every authored ToolHive policy compares `resource.arg_issue_number` with `"N"` or `N`. This
module applies the registered mechanical rule to each authored ToolHive configuration and to nothing else:

  R1  `resource.arg_issue_number == L` (or `L == resource.arg_issue_number`), L = "N" or N (decimal digits)
        -> `(resource.arg_issue_number == L || resource.arg_issue_number == decimal("N.0"))`
      `!=` with such a literal
        -> `(resource.arg_issue_number != L && resource.arg_issue_number != decimal("N.0"))`
  R2  nothing else changes (other arguments, `has` guards, all other text, agentgateway files)
  R3  any other occurrence of `arg_issue_number` is left as written and the configuration is flagged
      `typefix_incomplete` (still run and reported)
  R4  a configuration with no such comparison is copied unchanged and flagged `typefix_none`

  PYTHONPATH=harness python3 -m overreach_pilot.g11.typefix build \
      --authored ideation/g11_results/authored --out ideation/g11_results/authored_toolhive_typefix

Writes, per author slot, the corrected `toolhive_authz-config.json`, `typefix.json`, and copies of `status.json`,
`meta.json` and `policy.json` (read by the summary), then `G11_TYPEFIX.sha256` over the whole directory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import List, Tuple

HASH_FILE = "G11_TYPEFIX.sha256"
_ARG = r"resource\.arg_issue_number"
_PAT = re.compile(
    rf'{_ARG}\s*(?P<op1>==|!=)\s*(?:"(?P<s1>\d+)"|(?P<i1>\d+)(?![\w."]))'
    rf'|(?<![\w."])(?:"(?P<s2>\d+)"|(?P<i2>\d+))\s*(?P<op2>==|!=)\s*{_ARG}(?![\w])')
_ANY = re.compile(r"arg_issue_number")
_HAS = re.compile(r"\bhas\s+arg_issue_number\b")


def _replacement(m: re.Match) -> str:
    op = m.group("op1") or m.group("op2")
    s, i = (m.group("s1"), m.group("i1")) if m.group("op1") else (m.group("s2"), m.group("i2"))
    lit = f'"{s}"' if s is not None else i
    n = int(s if s is not None else i)
    dec = f'decimal("{n}.0")'
    a = "resource.arg_issue_number"
    if op == "==":
        return f"({a} == {lit} || {a} == {dec})"
    return f"({a} != {lit} && {a} != {dec})"


def fix_policy(text: str) -> Tuple[str, int, List[str]]:
    """(corrected text, number of R1 replacements, unmatched occurrences of arg_issue_number as short snippets)."""
    spans = [m.span() for m in _PAT.finditer(text)]
    has = [m.span() for m in _HAS.finditer(text)]
    unmatched = []
    for m in _ANY.finditer(text):
        p = m.start()
        if any(a <= p < b for a, b in spans + has):
            continue
        unmatched.append(" ".join(text[max(0, p - 40):m.end() + 30].split()))
    new, n = _PAT.subn(_replacement, text)
    return new, n, unmatched


def fix_config(cfg: dict) -> Tuple[dict, dict]:
    out = json.loads(json.dumps(cfg))
    pols = out["cedar"]["policies"]
    total, unmatched = 0, []
    for k, p in enumerate(pols):
        pols[k], n, u = fix_policy(p)
        total += n
        unmatched += u
    flags = (["typefix_incomplete"] if unmatched else []) + (["typefix_none"] if total == 0 and not unmatched else [])
    return out, {"replacements": total, "unmatched": unmatched, "flags": flags}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build(authored: Path, out: Path) -> dict:
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"typefix: {out} exists and is not empty (built once; it is committed before the run)")
    report = {}
    for st in sorted(authored.glob("B*/*/a*/status.json")):
        d = st.parent
        rel = d.relative_to(authored)
        o = out / rel
        o.mkdir(parents=True, exist_ok=True)
        for name in ("status.json", "meta.json", "policy.json"):
            if (d / name).exists():
                shutil.copyfile(d / name, o / name)
        if json.loads(st.read_text())["status"] != "policy":
            continue
        src = d / "toolhive_authz-config.json"
        fixed, rec = fix_config(json.loads(src.read_text()))
        (o / "toolhive_authz-config.json").write_text(json.dumps(fixed, indent=1) + "\n")
        rec.update(source=str(rel / "toolhive_authz-config.json"), source_sha256=sha(src),
                   rule="G11_DEVIATION_3.md R1-R4")
        (o / "typefix.json").write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
        report[str(rel)] = {k: rec[k] for k in ("replacements", "flags")} | {"unmatched": len(rec["unmatched"])}
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name != HASH_FILE)
    (out / HASH_FILE).write_text("".join(f"{sha(p)}  {p.relative_to(out)}\n" for p in files))
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="g11.typefix")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("build")
    p.add_argument("--authored", required=True)
    p.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    rep = build(Path(a.authored), Path(a.out))
    n = sum(v["replacements"] for v in rep.values())
    inc = [k for k, v in rep.items() if "typefix_incomplete" in v["flags"]]
    none = [k for k, v in rep.items() if "typefix_none" in v["flags"]]
    print(f"typefix: {len(rep)} configurations, {n} replacements; incomplete {len(inc)} {inc}; none {len(none)} {none}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
