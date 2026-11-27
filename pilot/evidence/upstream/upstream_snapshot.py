#!/usr/bin/env python3
"""upstream_snapshot.py — keep the exact upstream source of a component, verifiably.

Purpose: when a vendor later changes the code (e.g. fixes the behaviour we measured),
we still hold the code that ran, and anyone can check it is byte-identical to the
upstream commit — without trusting us.

  make    Export commit C of a (bare) git repo as a deterministic tar.gz: every file is
          the git blob verbatim (no .gitattributes export filters, no eol conversion),
          sorted paths, mtime 0, uid/gid 0. Submodules are recorded as gitlinks, not
          included. Large archives are split into parts (< --split-mb each, GitHub-safe).
          Writes SOURCE.json (commit, tree, counts, archive sha256s, metadata),
          FILES.tsv (mode, blob id, size, path) and verbatim excerpts of chosen files.
  verify  Recompute the git tree hash from the archive alone (blob + tree hashing as git
          does) and compare it with SOURCE.json["tree"]; also checks part/archive sha256
          and the excerpts. The tree hash is what `git rev-parse <commit>^{tree}` prints
          upstream, so a match proves the archive == that upstream commit's content.

Usage:
  upstream_snapshot.py make --git-dir REPO.git --commit SHA --name NAME --out DIR \
      [--meta JSON] [--excerpt PATH ...] [--split-mb 45]
  upstream_snapshot.py verify DIR [DIR ...]     # a snapshot dir, or the root (verifies all)
  upstream_snapshot.py index ROOT          # writes ROOT/INDEX.json + ROOT/INDEX.md
  upstream_snapshot.py fetch components.json --root ROOT --work TMPDIR
                         # for every component: check tag -> commit upstream (git ls-remote),
                         # fetch that commit (depth 1), make, then index + verify all
Stdlib only. Exit 0 = ok, 1 = verification failure, 2 = usage/IO error.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

ARCHIVE = "source.tar.gz"
FORMAT_NOTE = ("deterministic tar.gz: git blobs verbatim (no .gitattributes export-ignore/export-subst, "
               "no eol conversion), paths sorted, mtime 0, uid/gid 0, PAX; symlinks as symlinks; "
               "submodules recorded as gitlinks only")


# ------------------------------------------------------------------ git plumbing
def git(gd: str, *args: str, inp: bytes | None = None) -> bytes:
    p = subprocess.run(["git", "--git-dir", gd, *args], input=inp, capture_output=True)
    if p.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {p.stderr.decode(errors='replace').strip()}")
    return p.stdout


def ls_tree(gd: str, commit: str) -> list[tuple[str, str, str, str]]:
    out = git(gd, "ls-tree", "-r", "-z", "--full-tree", commit)
    rows = []
    for rec in out.split(b"\0"):
        if not rec:
            continue
        meta, path = rec.split(b"\t", 1)
        mode, typ, oid = meta.decode().split(" ")
        rows.append((mode, typ, oid, path.decode("utf-8", "surrogateescape")))
    return rows


def cat_blobs(gd: str, oids: list[str]):
    """Yield (oid, bytes) for each oid via one `git cat-file --batch` process."""
    p = subprocess.Popen(["git", "--git-dir", gd, "cat-file", "--batch"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        for oid in oids:
            p.stdin.write(oid.encode() + b"\n")
            p.stdin.flush()
            header = p.stdout.readline().decode().split()
            if len(header) != 3 or header[1] != "blob":
                raise SystemExit(f"cat-file: unexpected header {header} for {oid}")
            size = int(header[2])
            data = p.stdout.read(size)
            p.stdout.read(1)  # trailing LF
            yield oid, data
    finally:
        p.stdin.close()
        p.wait()


# ------------------------------------------------------------------ git hashing
def blob_oid(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def tree_oid(entries: dict) -> str:
    """entries: name -> ("tree", subdict) | (mode, oid_hex). Returns the git tree id."""
    items = []
    for name, val in entries.items():
        if val[0] == "tree":
            items.append((name + "/", b"40000", name, bytes.fromhex(tree_oid(val[1]))))
        else:
            items.append((name, val[0].encode(), name, bytes.fromhex(val[1])))
    items.sort(key=lambda x: x[0].encode("utf-8", "surrogateescape"))
    body = b"".join(m + b" " + n.encode("utf-8", "surrogateescape") + b"\0" + h for _, m, n, h in items)
    return hashlib.sha1(b"tree %d\0" % len(body) + body).hexdigest()


def insert(root: dict, path: str, leaf: tuple) -> None:
    parts = path.split("/")
    d = root
    for p in parts[:-1]:
        d = d.setdefault(p, ("tree", {}))[1]
    d[parts[-1]] = leaf


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------ make
def cmd_make(a) -> int:
    gd, commit, out = a.git_dir, a.commit, Path(a.out)
    full = git(gd, "rev-parse", f"{commit}^{{commit}}").decode().strip()
    tree = git(gd, "rev-parse", f"{full}^{{tree}}").decode().strip()
    rows = sorted(ls_tree(gd, full), key=lambda r: r[3].encode("utf-8", "surrogateescape"))
    blobs = [r for r in rows if r[1] == "blob"]
    gitlinks = [{"path": r[3], "commit": r[2]} for r in rows if r[1] == "commit"]
    out.mkdir(parents=True, exist_ok=True)
    excerpts = set(a.excerpt or [])
    found_ex = set()

    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, compresslevel=9, mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tf:
            files_tsv = []
            data_by_oid = dict(cat_blobs(gd, sorted({r[2] for r in blobs})))
            for mode, _typ, oid, path in blobs:
                data = data_by_oid[oid]
                ti = tarfile.TarInfo(f"{a.name}/{path}")
                ti.mtime, ti.uid, ti.gid, ti.uname, ti.gname = 0, 0, 0, "", ""
                if mode == "120000":
                    ti.type, ti.linkname, ti.mode = tarfile.SYMTYPE, data.decode("utf-8", "surrogateescape"), 0o777
                    tf.addfile(ti)
                else:
                    ti.mode = 0o755 if mode == "100755" else 0o644
                    ti.size = len(data)
                    tf.addfile(ti, io.BytesIO(data))
                files_tsv.append(f"{mode}\t{oid}\t{len(data)}\t{path}")
                if path in excerpts:
                    dst = out / "excerpts" / path
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(data)
                    found_ex.add(path)
    missing = excerpts - found_ex
    if missing:
        print(f"excerpt path(s) not in tree: {sorted(missing)}", file=sys.stderr)
        return 2

    blob = buf.getvalue()
    for old in out.glob(ARCHIVE + "*"):
        old.unlink()
    parts = []
    limit = int(a.split_mb * 1024 * 1024)
    if len(blob) <= limit:
        (out / ARCHIVE).write_bytes(blob)
        parts.append({"file": ARCHIVE, "sha256": sha256(blob), "bytes": len(blob)})
    else:
        for i in range(0, len(blob), limit):
            chunk = blob[i:i + limit]
            fn = f"{ARCHIVE}.part-{i // limit:02d}"
            (out / fn).write_bytes(chunk)
            parts.append({"file": fn, "sha256": sha256(chunk), "bytes": len(chunk)})
    (out / "FILES.tsv").write_text("mode\tblob\tsize\tpath\n" + "\n".join(files_tsv) + "\n")
    lic = sorted(r[3] for r in blobs if r[3].split("/")[-1].upper().startswith(("LICENSE", "LICENCE", "COPYING"))
                 and "/" not in r[3])
    src = {
        "schema": "overreach-upstream-snapshot/1",
        "name": a.name,
        "commit": full,
        "tree": tree,
        "files": len(blobs),
        "symlinks": sum(1 for r in blobs if r[0] == "120000"),
        "gitlinks": gitlinks,
        "license_files": lic,
        "excerpts": sorted(found_ex),
        "archive": {"format": FORMAT_NOTE, "sha256": sha256(blob), "bytes": len(blob), "parts": parts,
                    "made_with": f"git {git(gd, 'version').decode().split()[-1]}, python {sys.version.split()[0]}"},
        "meta": json.loads(a.meta) if a.meta else {},
    }
    (out / "SOURCE.json").write_text(json.dumps(src, indent=2, sort_keys=True) + "\n")
    print(f"{a.name}: commit {full} tree {tree} files {len(blobs)} archive {len(blob)} B in {len(parts)} part(s)")
    return 0


# ------------------------------------------------------------------ verify
def verify_dir(d: Path) -> list[str]:
    errs = []
    try:
        src = json.loads((d / "SOURCE.json").read_text())
    except (OSError, ValueError) as e:
        return [f"{d}: cannot read SOURCE.json: {e}"]
    blob = b""
    for p in src["archive"]["parts"]:
        try:
            chunk = (d / p["file"]).read_bytes()
        except OSError as e:
            errs.append(f"{d.name}: missing part {p['file']}: {e}")
            return errs
        if sha256(chunk) != p["sha256"]:
            errs.append(f"{d.name}: sha256 mismatch for {p['file']}")
        blob += chunk
    if sha256(blob) != src["archive"]["sha256"]:
        errs.append(f"{d.name}: archive sha256 mismatch")
    root: dict = {}
    prefix = src["name"] + "/"
    n = 0
    try:
        tf = tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz")
        members = tf.getmembers()
    except (tarfile.TarError, OSError, EOFError) as e:
        return errs + [f"{d.name}: archive unreadable: {e}"]
    with tf:
        for m in members:
            if not m.name.startswith(prefix):
                errs.append(f"{d.name}: member outside prefix: {m.name}")
                continue
            path = m.name[len(prefix):]
            if m.issym():
                insert(root, path, ("120000", blob_oid(m.linkname.encode("utf-8", "surrogateescape"))))
            elif m.isfile():
                data = tf.extractfile(m).read()
                insert(root, path, ("100755" if m.mode & 0o111 else "100644", blob_oid(data)))
            else:
                errs.append(f"{d.name}: unexpected member type: {m.name}")
                continue
            n += 1
    for g in src.get("gitlinks", []):
        insert(root, g["path"], ("160000", g["commit"]))
    got = tree_oid(root)
    if got != src["tree"]:
        errs.append(f"{d.name}: TREE MISMATCH: archive hashes to {got}, SOURCE.json says {src['tree']}")
    if n != src["files"]:
        errs.append(f"{d.name}: file count {n} != {src['files']}")
    tsv = {}
    try:
        for ln in (d / "FILES.tsv").read_text().splitlines()[1:]:
            mode, oid, _size, path = ln.split("\t", 3)
            tsv[path] = oid
    except OSError:
        errs.append(f"{d.name}: FILES.tsv missing")
    for ex in src.get("excerpts", []):
        p = d / "excerpts" / ex
        if not p.exists():
            errs.append(f"{d.name}: excerpt missing: {ex}")
        elif blob_oid(p.read_bytes()) != tsv.get(ex):
            errs.append(f"{d.name}: excerpt differs from upstream blob: {ex}")
    return errs


def cmd_verify(a) -> int:
    bad = 0
    dirs = []
    for d in map(Path, a.dirs):                     # a snapshot dir, or a root holding several
        dirs += [d] if (d / "SOURCE.json").exists() else sorted(p.parent for p in d.glob("*/SOURCE.json"))
    for d in dirs:
        errs = verify_dir(d)
        if errs:
            bad += 1
            for e in errs:
                print("FAIL", e)
        else:
            s = json.loads((d / "SOURCE.json").read_text())
            print(f"OK   {s['name']}: archive == upstream tree {s['tree']} (commit {s['commit']}), "
                  f"{s['files']} files, {len(s.get('excerpts', []))} excerpts")
    return 1 if bad else 0


# ------------------------------------------------------------------ index
def cmd_index(a) -> int:
    root = Path(a.root)
    rows = []
    for sj in sorted(root.glob("*/SOURCE.json")):
        s = json.loads(sj.read_text())
        m = s.get("meta", {})
        rows.append({"dir": sj.parent.name, "name": s["name"], "version": m.get("version"), "role": m.get("role"),
                     "upstream": m.get("upstream"), "tag": m.get("tag"), "commit": s["commit"], "tree": s["tree"],
                     "files": s["files"], "archive_sha256": s["archive"]["sha256"],
                     "archive_bytes": s["archive"]["bytes"], "parts": len(s["archive"]["parts"]),
                     "identified_by": m.get("identified_by"), "status": m.get("status"),
                     "license": m.get("license")})
    (root / "INDEX.json").write_text(json.dumps(rows, indent=2) + "\n")
    L = ["# Upstream source snapshots — index (generated by upstream_snapshot.py index; do not edit)", "",
         "| Component | Version | Role | Commit | Git tree | Files | Archive | Status |",
         "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| [{r['name']}]({r['dir']}/) | {r['version']} | {r['role']} | `{r['commit'][:12]}` | "
                 f"`{r['tree'][:12]}` | {r['files']} | {r['archive_bytes'] / 1e6:.1f} MB"
                 f"{' (' + str(r['parts']) + ' parts)' if r['parts'] > 1 else ''} | {r['status']} |")
    L += ["", "How each commit was tied to the build that ran:", ""]
    for r in rows:
        L.append(f"- **{r['name']} {r['version']}** ({r['upstream']}, tag `{r['tag']}`, licence {r['license']}): "
                 f"{r['identified_by']}")
    (root / "INDEX.md").write_text("\n".join(L) + "\n")
    print(f"wrote {root / 'INDEX.json'} and {root / 'INDEX.md'} ({len(rows)} components)")
    return 0


def cmd_fetch(a) -> int:
    comps = json.loads(Path(a.components).read_text())["components"]
    root, work = Path(a.root), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    for c in comps:
        if a.only and c["name"] not in a.only:
            continue
        # 1. the registered tag must resolve upstream to the registered commit (untagged
        #    builds, e.g. a ':latest' image built from a branch, skip this; step 2 then only
        #    succeeds if upstream still serves the commit)
        refs = {}
        if c.get("tag"):
          ls = subprocess.run(["git", "ls-remote", c["upstream_git"], f"refs/tags/{c['tag']}",
                             f"refs/tags/{c['tag']}^{{}}"], capture_output=True, text=True)
          refs = dict(reversed(ln.split("\t")) for ln in ls.stdout.splitlines() if "\t" in ln)
          peeled = refs.get(f"refs/tags/{c['tag']}^{{}}") or refs.get(f"refs/tags/{c['tag']}")
          if peeled != c["commit"]:
              print(f"{c['name']}: tag {c['tag']} resolves to {peeled}, expected {c['commit']}", file=sys.stderr)
              return 1
        # 2. fetch exactly that commit
        gd = work / f"{c['name']}.git"
        if not gd.exists():
            subprocess.run(["git", "init", "-q", "--bare", str(gd)], check=True)
        r = subprocess.run(["git", "--git-dir", str(gd), "fetch", "-q", "--depth", "1", c["upstream_git"], c["commit"]],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(f"{c['name']}: fetch failed: {r.stderr.strip()}", file=sys.stderr)
            return 2
        meta = {k: v for k, v in c.items() if k not in ("excerpts",)}
        meta["tag_object"] = refs.get(f"refs/tags/{c['tag']}") if c.get("tag") else None
        meta["tag_checked_utc"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc) \
            .strftime("%Y-%m-%dT%H:%M:%SZ")
        args = ["make", "--git-dir", str(gd), "--commit", c["commit"], "--name", c["name"],
                "--out", str(root / f"{c['name']}-{c['version']}"), "--meta", json.dumps(meta)]
        for ex in c.get("excerpts", []):
            args += ["--excerpt", ex]
        rc = main(args)
        if rc:
            return rc
    main(["index", str(root)])
    return main(["verify", *[str(p.parent) for p in sorted(root.glob("*/SOURCE.json"))]])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="upstream_snapshot")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--git-dir", required=True)
    m.add_argument("--commit", required=True)
    m.add_argument("--name", required=True)
    m.add_argument("--out", required=True)
    m.add_argument("--meta", default=None)
    m.add_argument("--excerpt", action="append")
    m.add_argument("--split-mb", type=float, default=45.0)
    v = sub.add_parser("verify")
    v.add_argument("dirs", nargs="+")
    i = sub.add_parser("index")
    i.add_argument("root")
    f = sub.add_parser("fetch")
    f.add_argument("components")
    f.add_argument("--root", required=True)
    f.add_argument("--work", required=True)
    f.add_argument("--only", nargs="*")
    a = ap.parse_args(argv)
    return {"make": cmd_make, "verify": cmd_verify, "index": cmd_index, "fetch": cmd_fetch}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
