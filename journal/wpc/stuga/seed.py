"""Public stand-in for journal/wpc/stuga/seed.py (the Stuga seeder of experiment E9).

The original seeder is withheld from the public repository until Stuga has responded to a private report of a
candidate defect, because its fixtures would point to that defect. Its SHA-256 stays in
journal/prereg/WPC_STUGA_FREEZE.sha256 and journal/prereg/WPC_NC_FREEZE.sha256, so the released file can be checked
against both manifests when it is published.

This stand-in keeps only the two helpers that the Nextcloud experiment (E10) imports, copied byte for byte from the
original: read_env and write_secret. Seeding a Stuga testbed needs the original file.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Dict

from .api import ApiError, Session, login, register  # noqa: F401  (imported as in the original, so the set of
# modules E10 loads, which its freeze check compares with WPC_NC_FREEZE.sha256, is unchanged)

ENV_FILE = "stuga_keys.env"


# ---------------------------------------------------------------- secrets (never printed)
def read_env(path: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    if not Path(path).exists():
        return out
    for ln in Path(path).read_text().splitlines():
        if ln.strip() and not ln.startswith("#") and "=" in ln:
            k, v = ln.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def write_secret(path: Path, text: str, mode: int = 0o600) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def main(argv=None) -> int:
    raise SystemExit("wpc.stuga.seed is withheld until Stuga has responded; see the module docstring")


if __name__ == "__main__":
    main()
