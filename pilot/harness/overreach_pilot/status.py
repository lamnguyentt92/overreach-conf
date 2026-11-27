"""Heartbeat writer (consumed by scripts/monitor.sh).

Writes a STATUS.json the operator can watch in real time to know when a run is
done. The heartbeat is also bundled into the result zip so a finished/failed run
is self-describing.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Optional


def write_status(results_dir: Path,
                 phase: str,
                 done: int,
                 total: int,
                 state: str = "running",
                 extra: Optional[dict] = None) -> None:
    results_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "state": state,                     # running | done | failed
        "phase": phase,
        "done": done,
        "total": total,
        "pct": round(100.0 * done / total, 1) if total else 0.0,
        "pid": os.getpid(),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "epoch": time.time(),
    }
    if extra:
        payload.update(extra)
    tmp = results_dir / "STATUS.json.tmp"
    final = results_dir / "STATUS.json"
    tmp.write_text(json.dumps(payload, indent=2))
    tmp.replace(final)  # atomic
