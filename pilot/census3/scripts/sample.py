#!/usr/bin/env python3
"""Census-3 Stage A/B: build the statically-codable population from the frozen registry frame, apply the
frozen multi-user screen, and write the seeded coding order. Pure function of (frame, screen, seed).

    python3 -I sample.py FRAME_LATEST.jsonl SCREEN.json SEED OUTDIR

Population = latest, status "active", and a public source: a repository URL or an npm/PyPI package.
Unit de-duplication: one unit per normalised repository location (owner/repo + sub-path, so monorepo
servers stay distinct); entries without a repository are keyed by their package id. When several
registry names share a unit, the most recently updated entry represents it (ties: lexicographic name).
Outputs (OUTDIR): population_summary.json, coding_order.jsonl (flagged units, seeded shuffle),
recall_check.jsonl (100 seeded unflagged units for the screen-recall estimate).
"""
from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

CODABLE_PKG = {"npm", "pypi"}


def norm_repo(url: str | None) -> str | None:
    if not url:
        return None
    u = url.strip().lower()
    u = re.sub(r"^git\+", "", u)
    if u.startswith("git@"):                       # git@host:owner/repo -> host/owner/repo
        u = u[len("git@"):].replace(":", "/", 1)
    u = re.sub(r"^[a-z][a-z0-9+.-]*://", "", u)    # scheme
    u = re.sub(r"\.git(?=/|$)", "", u).rstrip("/")
    m = re.match(r"^([^/]+)/([^/]+)/([^/]+)(?:/(?:tree|blob)/[^/]+(/.*)?)?(.*)$", u)
    if not m:
        return u
    host, owner, repo, sub, rest = m.groups()
    sub = (sub or rest or "").rstrip("/")
    return f"{host}/{owner}/{repo}{sub}"


def unit_key(e: dict) -> str | None:
    r = norm_repo(e.get("repository"))
    if r:
        return "repo:" + r
    for p in e.get("packages") or []:
        if p.get("type") in CODABLE_PKG and p.get("id"):
            return f"pkg:{p['type']}:{p['id'].lower()}"
    return None


def codable(e: dict) -> bool:
    return e.get("status") == "active" and (bool(e.get("repository")) or any(
        p.get("type") in CODABLE_PKG and p.get("id") for p in e.get("packages") or []))


def server_slug(name: str | None) -> str:
    """The server part of a registry name, without the reverse-DNS namespace: `io.github.owner/jira-mcp`
    -> `jira-mcp`. v5.1 fix: matching on the full name put every `io.github.*` server into code_hosting."""
    return (name or "").rsplit("/", 1)[-1]


def screen(e: dict, categories: list) -> str | None:
    text = " ".join([server_slug(e.get("name")), str(e.get("title") or ""), str(e.get("description") or "")]).lower()
    for cat, words in categories:
        for w in words:
            if re.search(r"(?<![a-z0-9])" + re.escape(w.lower()) + r"(?![a-z0-9])", text):
                return cat
    return None


def build(frame_rows: list, categories: list, seed: int):
    units = {}
    for e in frame_rows:
        if not codable(e):
            continue
        k = unit_key(e)
        if k is None:
            continue
        cur = units.get(k)
        if cur is None or (e.get("updatedAt") or "", e["name"]) > (cur.get("updatedAt") or "", cur["name"]):
            units[k] = e
    keys = sorted(units)
    flagged, unflagged = [], []
    for k in keys:
        cat = screen(units[k], categories)
        rec = {"unit": k, "name": units[k]["name"], "category": cat, "repository": units[k].get("repository"),
               "packages": units[k].get("packages"), "version": units[k].get("version"),
               "title": units[k].get("title"), "description": units[k].get("description")}
        (flagged if cat else unflagged).append(rec)
    rng = random.Random(seed)
    rng.shuffle(flagged)
    rng2 = random.Random(seed + 1)
    recall = rng2.sample(unflagged, min(100, len(unflagged)))
    summary = {"frame_rows": len(frame_rows), "codable_units": len(keys), "flagged": len(flagged),
               "unflagged": len(unflagged), "flagged_by_category": dict(Counter(r["category"] for r in flagged)),
               "seed": seed}
    return summary, flagged, recall


def main(argv=None) -> int:
    a = sys.argv[1:] if argv is None else argv
    frame, screen_f, seed, out = Path(a[0]), Path(a[1]), int(a[2]), Path(a[3])
    rows = [json.loads(l) for l in frame.open()]
    cats = json.loads(screen_f.read_text())["categories"]
    summary, flagged, recall = build(rows, cats, seed)
    out.mkdir(parents=True, exist_ok=True)
    (out / "population_summary.json").write_text(json.dumps(summary, indent=2))
    with (out / "coding_order.jsonl").open("w") as f:
        for i, r in enumerate(flagged, 1):
            f.write(json.dumps({"order": i, **r}, sort_keys=True) + "\n")
    with (out / "recall_check.jsonl").open("w") as f:
        for r in recall:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
