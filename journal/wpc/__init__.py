"""WP-C (journal extension): over-reach beyond issue trackers.

A generic case runner (`runner.py`) plus one adapter per backend (`stuga/` first). The NDSS harness
(`pilot/harness/overreach_pilot`) is imported read-only through `wpc.ndss`; nothing under `pilot/` is
edited. Standard library only, Python 3.10+.
"""
from pathlib import Path as _Path


def _version() -> str:
    """The journal release, read from journal/VERSION (never hard-coded here)."""
    try:
        return (_Path(__file__).resolve().parents[1] / "VERSION").read_text().strip()
    except OSError:
        return "unknown"


__version__ = _version()
