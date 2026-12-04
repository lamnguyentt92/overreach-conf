"""pytest setup for WP-C: put journal/ (package `wpc`) on the path; everything runs in simulate mode
(in-process fake Stuga and fake gateways; no Docker, no network beyond 127.0.0.1)."""
import sys
from pathlib import Path

import pytest

JOURNAL = Path(__file__).resolve().parents[2]
if str(JOURNAL) not in sys.path:
    sys.path.insert(0, str(JOURNAL))

from wpc.sim.harness import SimWorld  # noqa: E402


@pytest.fixture
def world(tmp_path):
    w = SimWorld(tmp_path / "sim", sim_policy="brief")
    yield w
    w.close()


@pytest.fixture
def make_world(tmp_path):
    made = []

    def make(**kw):
        w = SimWorld(tmp_path / f"sim{len(made)}", **kw)
        made.append(w)
        return w
    yield make
    for w in made:
        w.close()


def secret_strings(w):
    """Every credential value of a simulated world (keys and passwords)."""
    from wpc.stuga import seed as seedmod
    return [v for k, v in seedmod.read_env(w.secrets / seedmod.ENV_FILE).items()
            if k.startswith(("STUGA_KEY_TOKEN_", "STUGA_PASSWORD_"))]
