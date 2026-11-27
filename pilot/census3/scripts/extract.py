#!/usr/bin/env python3
"""Census-3 static tool extraction (plan §5). Downloaded code is DATA: it is unpacked into a fresh directory
per unit with safe extraction (no links, no absolute or parent paths, size caps), never executed, installed or
built. Standard library + git only.

    python3 -I extract.py CODING_ORDER.jsonl FIRST LAST EVIDENCE_DIR [SRC_ROOT]

Per unit (orders FIRST..LAST): source = the npm tarball or PyPI distribution of the registry-listed version
(integrity checked), else a shallow sparse clone of the repository (commit recorded). Static patterns locate
tool definitions (TS/JS, Python, Go, Rust, Java/Kotlin, C#). The evidence packet EVIDENCE_DIR/NNNN.json holds
the source record, candidate tools (name, description, file:line, snippet) and the README head. It never
holds a coding label. Packets are re-generated identically from the same source (deterministic ordering).
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

PRUNE = os.environ.get("CENSUS3_PRUNE") == "1"
UA = "overreach-census3/0.5 (academic research; static reading only)"
MAX_ARCHIVE = 60 * 1024 * 1024
MAX_FILE = 2 * 1024 * 1024
MAX_FILES = 20000
EXTS = {".ts", ".tsx", ".js", ".mjs", ".cjs", ".py", ".go", ".rs", ".java", ".kt", ".cs"}
SKIP_DIRS = {"node_modules", ".git", "__tests__", "tests", "test", "spec", "fixtures", "__pycache__", ".venv", "venv"}
_last = [0.0]


def _get(url: str, binary=True, timeout=60):
    wait = 0.5 - (time.time() - _last[0])           # <= 2 requests/s (plan §5)
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(MAX_ARCHIVE + 1)
    _last[0] = time.time()
    if len(data) > MAX_ARCHIVE:
        raise ValueError("archive exceeds size cap")
    return data if binary else data.decode("utf-8", "replace")


# ---------------------------------------------------------------- safe unpacking
def safe_untar(data: bytes, dest: Path) -> int:
    n = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as tf:
        for m in tf.getmembers():
            if not (m.isfile() or m.isdir()):
                continue                              # no symlinks, hardlinks, devices
            p = Path(m.name)
            if p.is_absolute() or ".." in p.parts or m.size > MAX_FILE * 10:
                continue
            n += 1
            if n > MAX_FILES:
                break
            tf.extract(m, dest, filter="data")
    return n


def safe_unzip(data: bytes, dest: Path) -> int:
    n = 0
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            p = Path(info.filename)
            if info.is_dir() or p.is_absolute() or ".." in p.parts or info.file_size > MAX_FILE * 10:
                continue
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                continue                              # symlink entry
            n += 1
            if n > MAX_FILES:
                break
            target = dest / p
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(info))
    return n


# ---------------------------------------------------------------- sources
def fetch_npm(pkg: str, version: str | None, dest: Path) -> dict:
    meta = json.loads(_get("https://registry.npmjs.org/" + urllib.parse.quote(pkg, safe="@"), binary=False))
    v = version if version in (meta.get("versions") or {}) else (meta.get("dist-tags") or {}).get("latest")
    dist = meta["versions"][v]["dist"]
    data = _get(dist["tarball"])
    sha1 = hashlib.sha1(data).hexdigest()
    if dist.get("shasum") and dist["shasum"] != sha1:
        raise ValueError("npm shasum mismatch")
    n = safe_untar(data, dest)
    return {"kind": "npm", "id": pkg, "version": v, "url": dist["tarball"], "sha256": hashlib.sha256(data).hexdigest(),
            "files": n, "version_is_registry_listed": v == version}


def fetch_pypi(pkg: str, version: str | None, dest: Path) -> dict:
    base = f"https://pypi.org/pypi/{urllib.parse.quote(pkg)}"
    meta = json.loads(_get(f"{base}/{urllib.parse.quote(version)}/json" if version else f"{base}/json", binary=False))
    files = meta.get("urls") or []
    pick = next((f for f in files if f.get("packagetype") == "sdist"), None) or next(
        (f for f in files if f.get("packagetype") == "bdist_wheel"), None)
    if not pick:
        raise ValueError("no PyPI distribution file")
    data = _get(pick["url"])
    if pick.get("digests", {}).get("sha256") and pick["digests"]["sha256"] != hashlib.sha256(data).hexdigest():
        raise ValueError("pypi sha256 mismatch")
    n = safe_unzip(data, dest) if pick["filename"].endswith((".whl", ".zip")) else safe_untar(data, dest)
    return {"kind": "pypi", "id": pkg, "version": meta["info"]["version"], "url": pick["url"],
            "sha256": hashlib.sha256(data).hexdigest(), "files": n,
            "version_is_registry_listed": meta["info"]["version"] == version}


def split_repo(url: str):
    """https://host/owner/repo[/tree/<branch>/sub/path] -> (clone_url, subpath or '')"""
    u = re.sub(r"\.git$", "", url.strip().rstrip("/"))
    m = re.match(r"^(https?://[^/]+/[^/]+/[^/]+?)(?:\.git)?(?:/(?:tree|blob)/[^/]+(/.*))?$", u)
    if not m:
        return u, ""
    return m.group(1) + ".git", (m.group(2) or "").strip("/")


def fetch_repo(url: str, dest: Path) -> dict:
    clone, sub = split_repo(url)
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    cmd = ["git", "-c", "core.symlinks=false", "clone", "-q", "--depth", "1", "--filter=blob:none", "--sparse",
           clone, str(dest / "repo")]
    subprocess.run(cmd, check=True, env=env, timeout=180, capture_output=True)
    if sub:
        subprocess.run(["git", "-C", str(dest / "repo"), "sparse-checkout", "set", sub], check=True, env=env,
                       timeout=180, capture_output=True)
    else:
        subprocess.run(["git", "-C", str(dest / "repo"), "sparse-checkout", "disable"], check=True, env=env,
                       timeout=300, capture_output=True)
    commit = subprocess.run(["git", "-C", str(dest / "repo"), "rev-parse", "HEAD"], check=True, env=env,
                            capture_output=True, text=True).stdout.strip()
    return {"kind": "repo", "url": url, "clone": clone, "subpath": sub, "commit": commit}


# ---------------------------------------------------------------- static tool discovery
Q = r"""["'`]"""
STR = r"""(?:"((?:[^"\\]|\\.){0,800})"|'((?:[^'\\]|\\.){0,800})'|`((?:[^`\\]|\\.){0,800})`)"""
NAME = r"""["'`]([A-Za-z][A-Za-z0-9_.:-]{1,80})["'`]"""
PATTERNS = [
    ("js.tool()", re.compile(r"\.tool\(\s*" + NAME + r"\s*,\s*" + STR + "?")),
    ("js.registerTool", re.compile(r"registerTool\(\s*" + NAME)),
    ("js.addTool/defineTool", re.compile(r"(?:addTool|defineTool|createTool)\(\s*\{\s*name\s*:\s*" + NAME)),
    ("obj.name+description", re.compile(r"\bname\s*:\s*" + NAME + r"\s*,\s*(?:title\s*:\s*" + STR + r"\s*,\s*)?description\s*:\s*" + STR)),
    ("js.class-fields", re.compile(r"(?:this\.|readonly\s+|public\s+)?\bname\s*=\s*" + NAME + r"\s*;?\s*(?:(?:this\.|readonly\s+|public\s+)?title\s*=\s*" + STR + r"\s*;?\s*)?(?:this\.|readonly\s+|public\s+)?description\s*=\s*" + STR)),
    ("py.decorator", re.compile(r"@(?:[\w.]+\.)?tool\s*(?:\(([^)]{0,400})\))?\s*\n(?:\s*@[^\n]*\n)*\s*(?:async\s+)?def\s+([A-Za-z_]\w*)")),
    ("py.Tool()", re.compile(r"\bTool\(\s*name\s*=\s*" + NAME)),
    ("go.NewTool", re.compile(r"NewTool\(\s*\"([^\"]{1,80})\"")),
    ("rs.#[tool]", re.compile(r"#\[tool\(([^\]]{0,400})\)\]\s*(?:pub\s+)?(?:async\s+)?fn\s+([A-Za-z_]\w*)")),
    ("java.@Tool", re.compile(r"@Tool\(([^)]{0,400})\)\s*(?:public\s+)?[\w<>\[\], ]+\s+([A-Za-z_]\w*)\s*\(")),
    ("java.McpSchema.Tool", re.compile(r"McpSchema\.Tool\(\s*\"([^\"]{1,80})\"\s*,\s*\"((?:[^\"\\]|\\.){0,800})\"")),
    ("cs.McpServerTool", re.compile(r"\[McpServerTool(?:\(([^)]{0,200})\))?[^\]]{0,300}\][\s\S]{0,400}?\b(?:public\s+)?(?:static\s+)?(?:async\s+)?[\w<>\[\],? ]+\s+([A-Za-z_]\w*)\s*\(")),
]
DESC_NEAR = re.compile(r"(?:description\s*[:=]\s*|WithDescription\(\s*|\bDescription\(\s*)" + STR)
DOCSTRING = re.compile(r'\)\s*(?:->[^:]{0,120})?:\s*\n\s*(?:"""([\s\S]{0,800}?)"""|\'\'\'([\s\S]{0,800}?)\'\'\')')
ARG_NAME = re.compile(r"""\bname\s*=\s*["']([^"']{1,80})["']""")
ARG_DESC = re.compile(r"""\bdescription\s*=\s*""" + STR)


def _first(groups):
    return next((g for g in groups if g), None)


def find_tools(text: str, path: str) -> list:
    out = []
    for kind, rx in PATTERNS:
        for m in rx.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            after = text[m.end(): m.end() + 1500]
            name, desc = None, None
            if kind == "js.tool()":
                name, desc = m.group(1), _first(m.groups()[1:])
            elif kind in ("js.registerTool", "js.addTool/defineTool", "py.Tool()", "go.NewTool"):
                name = m.group(1)
                d = DESC_NEAR.search(after)
                desc = _first(d.groups()) if d else None
            elif kind == "js.class-fields":
                name, desc = m.group(1), _first(m.groups()[-3:])
            elif kind == "obj.name+description":
                nxt = re.search(r"\bname\s*:", after)      # stay inside THIS object: stop at the next name:
                scope = after[: nxt.start() if nxt else 1500][:1500]
                if not re.search(r"inputSchema|input_schema|parameters|annotations", scope):
                    continue                          # a name/description pair that is not a tool definition
                name, desc = m.group(1), _first(m.groups()[-3:])
            elif kind == "py.decorator":
                args, fn = m.group(1) or "", m.group(2)
                n2 = ARG_NAME.search(args); d2 = ARG_DESC.search(args)
                name = n2.group(1) if n2 else fn
                desc = _first(d2.groups()) if d2 else None
                if not desc:
                    ds = DOCSTRING.search(after)
                    desc = _first(ds.groups()).strip() if ds else None
            elif kind in ("rs.#[tool]", "java.@Tool", "cs.McpServerTool"):
                args, fn = m.group(1) or "", m.group(2)
                n2 = ARG_NAME.search(args) or re.search(r'Name\s*=\s*"([^"]+)"', args)
                d2 = ARG_DESC.search(args) or DESC_NEAR.search(text[max(0, m.start() - 400): m.end() + 400])
                name = n2.group(1) if n2 else fn
                desc = _first(d2.groups()) if d2 else None
            elif kind == "java.McpSchema.Tool":
                name, desc = m.group(1), m.group(2)
            if not name:
                continue
            out.append({"name": name, "description": (desc or "")[:800], "file": path, "line": line,
                        "pattern": kind, "snippet": text[m.start(): m.end() + 600][:900]})
    return out


def json_tools(text: str, path: str) -> list:
    """Tool declarations in data files: a list of {name, description|inputSchema}, or an object whose
    "tools" member is such a list (MCPB manifest.json, tools.json, generated catalogs)."""
    try:
        d = json.loads(text)
    except ValueError:
        return []
    lists = [d] if isinstance(d, list) else ([d.get("tools")] if isinstance(d, dict) else [])
    out = []
    for lst in lists:
        if not isinstance(lst, list):
            continue
        for i, t in enumerate(lst):
            if isinstance(t, dict) and isinstance(t.get("name"), str) and (
                    "inputSchema" in t or "input_schema" in t or isinstance(t.get("description"), str)):
                out.append({"name": t["name"], "description": str(t.get("description") or "")[:800], "file": path,
                            "line": 0, "pattern": "json.tools", "snippet": json.dumps(t)[:900]})
    return out


def scan(root: Path) -> tuple[list, int]:
    tools, seen, n = [], set(), 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            if p.is_symlink() or p.stat().st_size > MAX_FILE or fn.endswith(".d.ts"):
                continue
            if p.suffix == ".json" and fn not in ("package.json", "package-lock.json", "tsconfig.json"):
                found = json_tools(p.read_text("utf-8", "replace"), str(p.relative_to(root)))
            elif p.suffix in EXTS:
                found = find_tools(p.read_text("utf-8", "replace"), str(p.relative_to(root)))
            else:
                continue
            n += 1
            for t in found:
                if t["name"] not in seen:
                    seen.add(t["name"]); tools.append(t)
    return tools, n


def readme_head(root: Path) -> str:
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.name.lower() in ("readme.md", "readme.rst", "readme.txt", "readme") and \
                not any(s in p.parts for s in SKIP_DIRS):
            return p.read_text("utf-8", "replace")[:40000]
    return ""


# ---------------------------------------------------------------- per unit
def packet_for(unit: dict, src_root: Path) -> dict:
    pkt = {k: unit.get(k) for k in ("order", "unit", "name", "title", "description", "category", "repository", "packages")}
    work = Path(tempfile.mkdtemp(prefix=f"u{unit['order']:04d}_", dir=src_root))
    attempts = []
    for p in unit.get("packages") or []:
        try:
            if p.get("type") == "npm" and p.get("id"):
                pkt["source"] = fetch_npm(p["id"], p.get("version"), work); break
            if p.get("type") == "pypi" and p.get("id"):
                pkt["source"] = fetch_pypi(p["id"], p.get("version"), work); break
        except Exception as e:                           # noqa: BLE001
            attempts.append(f"{p.get('type')}:{p.get('id')}: {type(e).__name__}: {str(e)[:200]}")
    if "source" not in pkt and unit.get("repository"):
        try:
            pkt["source"] = fetch_repo(unit["repository"], work)
        except Exception as e:                           # noqa: BLE001
            attempts.append(f"repo:{unit['repository']}: {type(e).__name__}: {str(e)[:200]}")
    pkt["fetch_errors"] = attempts
    if "source" in pkt:
        tools, nfiles = scan(work)
        pkt["files_scanned"] = nfiles
        pkt["tools"] = tools
        pkt["readme_head"] = readme_head(work)
    else:
        pkt["tools"], pkt["files_scanned"], pkt["readme_head"] = [], 0, ""
    pkt["work_dir"] = str(work)
    return pkt


def main(argv=None) -> int:
    a = sys.argv[1:] if argv is None else argv
    order_f, first, last, ev = Path(a[0]), int(a[1]), int(a[2]), Path(a[3])
    src_root = Path(a[4]) if len(a) > 4 else Path(tempfile.mkdtemp(prefix="census3_src_"))
    ev.mkdir(parents=True, exist_ok=True); src_root.mkdir(parents=True, exist_ok=True)
    for line in order_f.open():
        u = json.loads(line)
        if not first <= u["order"] <= last:
            continue
        out = ev / f"{u['order']:04d}.json"
        if out.exists():
            continue                                     # resumable
        pkt = packet_for(u, src_root)
        if PRUNE and pkt["tools"]:
            # disk budget: the packet holds the evidence and the source is re-fetchable from its record;
            # trees with NO extracted tools are kept for manual reading by the coder
            shutil.rmtree(pkt["work_dir"], ignore_errors=True)
            pkt["work_dir_pruned"] = True
        out.write_text(json.dumps(pkt, indent=1, sort_keys=True))
        print(f"{u['order']:4d} {u['name'][:50]:50s} src={pkt.get('source', {}).get('kind', 'NONE'):5s} "
              f"tools={len(pkt['tools'])} errs={len(pkt['fetch_errors'])}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
