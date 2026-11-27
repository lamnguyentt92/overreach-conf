#!/usr/bin/env python3
"""secret_scan — redact, then verify, a result tree before it is zipped (experiment 2 bundle; release 0.6.0).

One definition of "secret" for both steps, so that what the scan looks for is exactly what the redaction removed:
  * every value in secrets/tokens.env (that file holds credentials only);
  * values in .env whose variable NAME looks like a credential (TOKEN, PASSWORD, PASSWD, SECRET, KEY) — other .env
    values (URLs, image references, modes) are configuration, not secrets;
  * the content of each token file under secrets/ (gl_*token*, gl_mcp_bearer*);
  * patterns: GitLab PATs (glpat-), OAuth tokens (gloas-), rails-minted exp2 tokens (exp2 + 40 hex), seed passwords.
Values shorter than 12 characters are ignored (too short to be a credential here).

  python3 scripts/secret_scan.py redact DIR    # replace every value / pattern by [REDACTED:<source>], in place
  python3 scripts/secret_scan.py scan DIR      # exit 1 if anything survives; prints where, never the value

`scan` prints, per finding, the file, the line number and the SOURCE of the matched value (e.g. tokens.env:
GITEA_SHARED_TOKEN, file:gl_u_fg_token, pattern:glpat) — never the value or its surroundings.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET_NAME = re.compile(r"TOKEN|PASSWORD|PASSWD|SECRET|KEY", re.I)
PATTERNS = {
    "pattern:glpat": re.compile(rb"glpat-(?!\[REDACTED)[A-Za-z0-9_.-]{8,}"),
    "pattern:gloas": re.compile(rb"gloas-(?!\[REDACTED)[A-Za-z0-9_.-]{8,}"),
    "pattern:exp2-rails-token": re.compile(rb"exp2[0-9a-f]{40}"),
    "pattern:seed-password": re.compile(rb"seed-\d{9,}"),
    "pattern:gitea-seed-password": re.compile(rb"Pilot-User-\d{9,}-x"),
    "pattern:bearer": re.compile(rb"(?i)bearer\s+(?!\[REDACTED)[A-Za-z0-9._~+/=:-]{20,}"),
    # Gitea's own credential forms, whatever the value (a since-rotated token is no longer a known value):
    # the `Authorization: token <40 hex>` header and the token / access_token query parameters
    "pattern:gitea-token-header": re.compile(rb"(?i)authorization[\"']?\s*[:=]\s*[\"']?token\s+[0-9a-f]{40}"),
    "pattern:gitea-token-param": re.compile(rb"(?i)[?&](?:access_)?token=[0-9a-f]{40}"),
}
MIN_LEN = 12
MAX_BYTES = 512 * 1024 * 1024


def _env_lines(path: Path):
    if not path.exists():
        return
    for ln in path.read_text(errors="replace").splitlines():
        if "=" in ln and not ln.lstrip().startswith("#"):
            k, v = ln.split("=", 1)
            yield k.strip().removeprefix("export ").strip(), v.strip().strip("'\"")


def secret_values(root: Path = ROOT) -> dict:
    """{source label: value bytes}."""
    out = {}
    for k, v in _env_lines(root / "secrets" / "tokens.env"):
        if len(v) >= MIN_LEN:
            out[f"tokens.env:{k}"] = v.encode()
    for k, v in _env_lines(root / ".env"):
        if SECRET_NAME.search(k) and len(v) >= MIN_LEN:
            out[f".env:{k}"] = v.encode()
    sec = root / "secrets"
    if sec.is_dir():
        for f in sorted(list(sec.glob("gl_*token*")) + list(sec.glob("gl_mcp_bearer*"))):
            if f.is_file():
                v = f.read_text(errors="replace").strip()
                if len(v) >= MIN_LEN:
                    out[f"file:{f.name}"] = v.encode()
    return out


ARCHIVE_SUFFIXES = (".zip", ".gz", ".tgz", ".xz", ".bz2", ".zst", ".7z", ".tar")
# compressed or archive CONTENT, whatever the file is called (magic bytes at offset 0; tar at 257)
MAGIC = (b"\x1f\x8b", b"PK\x03\x04", b"PK\x05\x06", b"BZh", b"\xfd7zXZ\x00", b"(\xb5/\xfd", b"7z\xbc\xaf\x27\x1c")


def _opaque(p: Path) -> bool:
    try:
        with p.open("rb") as f:
            head = f.read(512)
    except OSError:
        return True                                       # unreadable: cannot vouch for it
    return head.startswith(MAGIC) or head[257:262] == b"ustar"


def unscannable(d: Path) -> list:
    """Files the scan cannot vouch for: oversized, compressed or archived (opaque bytes), or symbolic links."""
    out = []
    for p in sorted(d.rglob("*")):
        if p.is_symlink():
            out.append((str(p.relative_to(d)), "symbolic link"))
        elif p.is_file() and p.stat().st_size > MAX_BYTES:
            out.append((str(p.relative_to(d)), "larger than 512 MiB"))
        elif p.is_file() and (p.name.lower().endswith(ARCHIVE_SUFFIXES) or _opaque(p)):
            out.append((str(p.relative_to(d)), "compressed or archived"))
        elif not p.is_file() and not p.is_dir():
            out.append((str(p.relative_to(d)), "not a regular file"))
    return out


def _files(d: Path):
    for p in sorted(d.rglob("*")):
        if p.is_file() and not p.is_symlink() and p.stat().st_size <= MAX_BYTES:
            yield p


def redact(d: Path, vals: dict) -> tuple:
    files = hits = 0
    for p in _files(d):
        data = p.read_bytes()
        n = 0
        for src, v in sorted(vals.items(), key=lambda kv: -len(kv[1])):      # longest first
            c = data.count(v)
            if c:
                data = data.replace(v, b"[REDACTED:" + src.encode() + b"]"); n += c
        for src, rx in PATTERNS.items():
            data, k = rx.subn(b"[REDACTED:" + src.encode() + b"]", data); n += k
        if n:
            p.write_bytes(data); files += 1; hits += n
    return files, hits


def scan(d: Path, vals: dict) -> list:
    found = []
    for p in _files(d):
        data = p.read_bytes()
        for src, v in vals.items():
            i = data.find(v)
            if i >= 0:
                found.append((str(p.relative_to(d)), data.count(b"\n", 0, i) + 1, src, data.count(v)))
        for src, rx in PATTERNS.items():
            m = rx.search(data)
            if m:
                found.append((str(p.relative_to(d)), data.count(b"\n", 0, m.start()) + 1, src, len(rx.findall(data))))
    return found


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] not in ("redact", "scan"):
        print(__doc__); return 64
    d = Path(argv[1])
    vals = secret_values()
    if argv[0] == "redact":
        f, h = redact(d, vals)
        print(f"redact: {h} occurrence(s) in {f} file(s); {len(vals)} secret value(s) known "
              f"({', '.join(sorted(vals)) or 'none'})")
        return 0
    bad = unscannable(d)
    if bad:
        print(f"secret scan: REFUSED — {len(bad)} file(s) cannot be scanned (never bundled unchecked):")
        for f, why in bad[:50]:
            print(f"  {f}  ({why})")
        return 1
    found = scan(d, vals)
    if not found:
        print(f"secret scan: clean ({len(vals)} secret value(s) and {len(PATTERNS)} patterns checked)")
        return 0
    print(f"secret scan: FOUND {len(found)} finding(s) — file:line  source  (count); values are never printed")
    for f, ln, src, n in found[:50]:
        print(f"  {f}:{ln}  {src}  ({n})")
    return 1


if __name__ == "__main__":
    sys.exit(main())
