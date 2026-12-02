"""pytest setup for WP-C Nextcloud: put journal/ (packages `wpc_nc` and the frozen `wpc`) on the path.
Everything runs in simulate mode (in-process fake Nextcloud, fake MCP servers, fake gateways; no Docker, no
network beyond 127.0.0.1)."""
import sys
from pathlib import Path

import pytest

JOURNAL = Path(__file__).resolve().parents[2]
if str(JOURNAL) not in sys.path:
    sys.path.insert(0, str(JOURNAL))

from wpc_nc.sim.harness import SimWorld  # noqa: E402


@pytest.fixture
def world(tmp_path):
    w = SimWorld(tmp_path / "sim")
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
    """Every credential value of a simulated world (passwords, DAV secrets, bearer and refresh tokens)."""
    from wpc_nc import seed as seedmod
    vals = set(seedmod.read_env(w.secrets / seedmod.ENV_FILE).values())
    vals.add(w.fake.users["admin"]["password"])
    return sorted(v for v in vals if len(v) >= 8)


def by_id(doc):
    return {r["id"]: r for r in doc["records"]}
