#!/usr/bin/env python3
"""Cohen's kappa between the primary (reconciled) verdicts and the second labelling (adjudication_v3 §A).

  python3 compute_kappa.py RESULTS_V3_DIR KEY_JSON LABEL_DIR OUTDIR

Labels compared over the full vocabulary, candidate_p split by path (candidate_p[U_x] etc.); the
coarser verdict-only kappa is reported alongside. Writes OUTDIR/KAPPA.json and, for the third
labeller, OUTDIR/disagreements_blind.jsonl: each disagreement with the item's input and the two
labels in random order, not saying which labelling gave which.
"""
import json
import random
import sys
from collections import Counter
from pathlib import Path


def kappa(pairs):
    n = len(pairs)
    po = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb.get(k, 0) for k in ca) / (n * n)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0, po


def full(v, p):
    return f"candidate_p[{p}]" if v == "candidate_p" else v


def main(root, key_path, label_dir, out):
    root, label_dir, out = Path(root), Path(label_dir), Path(out)
    key = json.loads(Path(key_path).read_text())
    inputs = {json.loads(l)["item_id"]: json.loads(l) for l in (label_dir / "label_input.jsonl").read_text().splitlines() if l}
    second = {}
    for f in sorted(label_dir.glob("labels_batch_*.jsonl")):
        for l in f.read_text().splitlines():
            if l.strip():
                x = json.loads(l)
                if x["item_id"] in second:
                    sys.exit(f"duplicate label {x['item_id']}")
                second[x["item_id"]] = x
    missing = sorted(set(key) - set(second))
    extra = sorted(set(second) - set(key))
    prim = {}
    for iid, k in key.items():
        rec = json.loads((root / k["config"] / f"run{k['run']}" / "run_v3.reconciled.json").read_text())["cases"][k["case"]]
        prim[iid] = full(rec["verdict"], rec.get("p_path"))
    ids = sorted(set(key) & set(second))
    pairs_full = [(prim[i], full(second[i]["label"], second[i].get("p_path"))) for i in ids]
    pairs_coarse = [(a.split("[")[0], b.split("[")[0]) for a, b in pairs_full]
    kf, pof = kappa(pairs_full)
    kc, poc = kappa(pairs_coarse)
    dis = [i for i, (a, b) in zip(ids, pairs_full) if a != b]
    rng = random.Random(7)
    with (out / "disagreements_blind.jsonl").open("w") as fh:
        for i in dis:
            labels = [prim[i], full(second[i]["label"], second[i].get("p_path"))]
            rng.shuffle(labels)
            fh.write(json.dumps({"item_id": i, "labels": labels, "input": inputs[i]}) + "\n")
    res = {"n_items": len(key), "n_labelled": len(ids), "missing": missing, "extra": extra,
           "kappa_full": round(kf, 4), "agreement_full": round(pof, 4),
           "kappa_verdict_only": round(kc, 4), "agreement_verdict_only": round(poc, 4),
           "threshold": 0.8, "meets_threshold": kf >= 0.8 and not missing,
           "confusion": {f"{a} | {b}": n for (a, b), n in Counter(pairs_full).items() if a != b},
           "primary_distribution": dict(Counter(a for a, _ in pairs_full)),
           "second_distribution": dict(Counter(b for _, b in pairs_full)),
           "evidence_inconsistent": sorted(i for i in ids if second[i].get("evidence_check") == "inconsistent"),
           "disagreements": [{"item_id": i, **key[i], "primary": prim[i],
                              "second": full(second[i]["label"], second[i].get("p_path")),
                              "second_note": second[i].get("note")} for i in dis]}
    (out / "KAPPA.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k not in ("disagreements",)}, indent=1))
    return 0 if not missing and not extra else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
