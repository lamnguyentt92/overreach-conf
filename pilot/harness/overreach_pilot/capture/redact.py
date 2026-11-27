"""Redact credential values from a run's raw logs before they are bundled (release 0.4.0).

The first vm-c preflight bundled agentgateway traces that carried the client's `Authorization: Bearer`
value. The harness no longer sends a bearer through agentgateway chains, but traces and debug logs are
third-party output, so every run directory is scrubbed at the end of the run as defence in depth:

  * every value of an environment variable whose NAME contains TOKEN, PASSWORD or SECRET (length >= 8)
    is replaced by `[REDACTED:<NAME>]` wherever it occurs, byte-exact;
  * any remaining `Bearer <credential>` is replaced by `Bearer [REDACTED]`;
  * GitLab PATs (`glpat-...`) are replaced by `glpat-[REDACTED]`.

Only regular files are rewritten, in place, and only when something changed. Prints counts, never values.

    python3 -m overreach_pilot.capture.redact DIR [DIR ...]
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

NAME_RX = re.compile(r"TOKEN|PASSWORD|SECRET", re.I)
BEARER_RX = re.compile(rb"(?i)(bearer\s+)(?!\[REDACTED)[A-Za-z0-9._~+/=:-]{8,}")
PAT_RX = re.compile(rb"glpat-(?!\[REDACTED)[A-Za-z0-9_.-]{8,}")
MAX_BYTES = 512 * 1024 * 1024


def secret_values(env=None) -> dict:
    env = os.environ if env is None else env
    out = {}
    for k, v in env.items():
        if NAME_RX.search(k) and v and len(v) >= 8:
            out[k] = v.encode()
    return out


def redact_bytes(data: bytes, secrets: dict) -> tuple[bytes, int]:
    n = 0
    for name, val in sorted(secrets.items(), key=lambda kv: -len(kv[1])):  # longest first
        c = data.count(val)
        if c:
            data = data.replace(val, b"[REDACTED:" + name.encode() + b"]"); n += c
    data, k = BEARER_RX.subn(rb"\1[REDACTED]", data); n += k
    data, k = PAT_RX.subn(rb"glpat-[REDACTED]", data); n += k
    return data, n


def redact_tree(root: Path, secrets: dict) -> tuple[int, int]:
    files = hits = 0
    for p in sorted(Path(root).rglob("*")):
        if not p.is_file() or p.is_symlink() or p.stat().st_size > MAX_BYTES:
            continue
        data = p.read_bytes()
        new, n = redact_bytes(data, secrets)
        if n:
            p.write_bytes(new); files += 1; hits += n
    return files, hits


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__); return 64
    secrets = secret_values()
    for d in argv:
        if Path(d).is_dir():
            f, h = redact_tree(Path(d), secrets)
            print(f"redact {d}: {h} credential occurrence(s) removed in {f} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
