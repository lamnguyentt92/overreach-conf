#!/usr/bin/env python3
"""Post hoc check (cross-family audit A2, 2026-11-23): does any coder-2 material carry coder 1's labels or notes?

    python3 -I scripts/check_coder2_blind.py OUT.json

Scans the material coder 2 received (validation/GUIDE.md, facts_c2.md, supplements, the 40 packets) for
(a) label tokens (PROJ-*, axis1, coder 1, PER_USER, field names of the coding sheet) and (b) any 8-word run of
coder 1's free-text fields for the same unit (notes, cred_basis, cond3_evidence, quote). A hit in (b) can be
source text that coder 1 quoted; each hit is listed for reading. Standard library only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

C3 = Path(__file__).resolve().parents[1]
LABELS = re.compile(r"PROJ-(REL|CONTAIN|EXPAND)|\baxis1\b|\bcoder[ -]?1\b|\bc1_|PER_USER|\bcred_basis\b|\bproj_tools\b"
                    r"|\brelated_types\b")


def words(s: str) -> list[str]:
    return re.findall(r"\w+", (s or "").lower())


def main(argv=None) -> int:
    out = Path((sys.argv[1:] if argv is None else argv)[0])
    c1 = {r["order"]: r for r in map(json.loads, (C3 / "coding" / "coding.jsonl").open()) if r}
    sample = json.load((C3 / "validation" / "sample.json").open())["sample"]
    files = [C3 / "validation" / "GUIDE.md", C3 / "validation" / "facts_c2.md"]
    files += sorted((C3 / "validation" / "supplements").glob("*.md"))
    files += [C3 / "validation" / "packets" / f"{s['order']:04d}.md" for s in sample]
    label_hits = []
    for f in files:
        t = f.read_text()
        for m in LABELS.finditer(t):
            label_hits.append({"file": str(f.relative_to(C3)), "token": m.group(0),
                               "context": t[max(0, m.start() - 60):m.end() + 40].replace("\n", " ")})
    text_hits = []
    for s in sample:
        r = c1[s["order"]]
        pk = " ".join(words((C3 / "validation" / "packets" / f"{s['order']:04d}.md").read_text()))
        for field in ("notes", "cred_basis", "cond3_evidence", "quote"):
            v = r.get(field)
            w = words(v if isinstance(v, str) else json.dumps(v or ""))
            for i in range(len(w) - 7):
                sh = " ".join(w[i:i + 8])
                if sh in pk:
                    text_hits.append({"order": s["order"], "field": field, "run": sh}); break
    res = {"label": "post hoc (cross-family audit A2)", "files_scanned": len(files),
           "label_token_hits": label_hits, "coder1_text_runs_in_packets": text_hits}
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(f"{len(files)} files; label tokens {len(label_hits)}; coder-1 text runs {len(text_hits)} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
