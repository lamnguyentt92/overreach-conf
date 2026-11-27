"""state_v3 — per-case restore + fingerprint against the seed snapshot (main run v3, §2.3).

prepare_case(): SELECT snap.restore() (puts the mutable Gitea tables, their sequences and the
repository counters back to the snapshot taken right after the seed; refuses if the live schema no
longer passes snap.preflight()) and returns the resulting fingerprint; baseline(): the snapshot's
fingerprint; fingerprint(): the current one (used after setup and after read calls). run_v3 marks
a case INCONCLUSIVE if they differ or if the restore raises.
"""
from __future__ import annotations

import json

from . import oracle_db


class SnapshotState:
    def __init__(self, backend=None):
        # backend provides _psql; defaults to backend-1 (Gitea). Backend-2 passes oracle_db_gl.
        self._g = backend or oracle_db
        self._baseline = None

    def baseline(self) -> str:
        if self._baseline is None:
            self._baseline = self._g._psql("SELECT snap.baseline();").strip()
            if not self._baseline:
                raise RuntimeError("no snapshot baseline (seed v3 not run?)")
        return self._baseline

    def prepare_case(self) -> str:
        return self._g._psql("SELECT snap.restore();").strip()

    def fingerprint(self) -> str:
        return self._g._psql("SELECT snap.fingerprint();").strip()

    def tables(self) -> str:
        return self._g._psql("SELECT array_to_string(snap.tables(), ',') || ' | restore-only: ' || "
                       "array_to_string(snap.restore_only(), ',');").strip()

    def preflight(self) -> dict:
        return json.loads(self._g._psql("SELECT snap.preflight()::text;").strip())
