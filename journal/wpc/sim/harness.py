"""Simulate mode: the whole WP-C Stuga pipeline against the fakes, in one process, without Docker.

`SimWorld` starts the fake Stuga, seeds it with the REAL seeding code (wpc.stuga.seed.Seeder over
HTTP), verifies the seed with the real oracle code over `FakeDb`, and starts one fake gateway per
(gateway, credential mode). `simulate()` then runs every configuration K times, reads then writes,
exactly as `scripts/wpc_run.sh` does on the VM, and writes the same run.json files.

A simulated run is marked `"simulate": true` and proves only that the pipeline works.
"""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Dict, Optional

from .. import pdp as pdpmod, runner
from ..stuga import seed as seedmod
from ..stuga.adapter import StugaAdapter
from ..stuga.api import login
from ..stuga.oracle import Oracle, SeedState
from .fake_gateway import FakeGateway, reference_policy
from .fake_stuga import FakeDb, FakeStuga

MODES = ("K-user", "K-shared", "K-scope")


class SimWorld:
    def __init__(self, root: Path, index_delay_s: float = 0.0, drop_links_on_trash: bool = False,
                 sim_policy: str = "brief", poll_s: float = 0.02, state_timeout_s: float = 5.0,
                 undo_timeout_s: float = 5.0, **fake_kw):
        self.root = Path(root)
        self.secrets = self.root / "secrets"
        self.state_path = self.root / "stack" / "seed_state.json"
        self.sim_policy = sim_policy
        self.fake = FakeStuga(index_delay_s=index_delay_s, drop_links_on_trash=drop_links_on_trash, **fake_kw)
        self.base = self.fake.start()
        self.db = FakeDb(self.fake)
        self.gateways: Dict[tuple, FakeGateway] = {}
        self.urls: Dict[tuple, str] = {}
        self.seeder = seedmod.Seeder(self.base, {}, log=lambda m: None, db=self.db,
                                     settle_timeout_s=state_timeout_s, poll_s=poll_s)
        state = self.seeder.run(self.fake.setup_code)
        seedmod.write_env(self.secrets / seedmod.ENV_FILE, self.seeder.env)
        seedmod.write_key_files(self.secrets, self.seeder.env)
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(state, indent=2, sort_keys=True))
        self.seed = SeedState(state)
        self.adapter = StugaAdapter(self.seed, self.db, self.secrets, self.base + "/mcp",
                                    state_timeout_s=state_timeout_s, poll_s=poll_s,
                                    undo_timeout_s=undo_timeout_s)
        self.oracle: Oracle = self.adapter.oracle

    def verify(self) -> dict:
        env = seedmod.read_env(self.secrets / seedmod.ENV_FILE)
        sessions = {w: login(self.base, self.seed.users[w]["username"], env[f"STUGA_PASSWORD_{w.upper()}"])
                    .with_workspace(self.seed.workspace_id) for w in seedmod.USERS}
        return seedmod.verify_seed(self.seed.data, self.oracle, sessions)

    def gateway(self, gateway: str, mode: str, pdp_dir: Path, policy=None):
        """(url, capture) of a fake gateway of that family presenting that mode's key."""
        fam = runner.GATEWAYS[gateway]
        gw = FakeGateway(fam, self.base + "/mcp", seedmod.key_file(self.secrets, mode),
                         policy or reference_policy(self.seed.placeholders(), self.sim_policy), pdp_dir)
        url = gw.start()
        self.gateways[(gateway, mode, str(pdp_dir))] = gw
        files = gw.log_files()
        cap = (pdpmod.ToolHiveCapture(files["debug"], files["audit"], settle_s=2.0, poll_s=0.02) if fam == "toolhive"
               else pdpmod.AgentgatewayCapture(files["trace"], settle_s=2.0, poll_s=0.02))
        return url, cap

    def close(self) -> None:
        for gw in self.gateways.values():
            gw.stop()
        self.fake.stop()


def simulate(out: Path, k: int = 1, sim_policy: str = "brief", world: Optional[SimWorld] = None) -> int:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    # the simulated stack (fake credentials included) lives in its own temporary directory, never in
    # the results folder that gets bundled
    tmp = None if world else tempfile.mkdtemp(prefix="wpc_sim_")
    w = world or SimWorld(Path(tmp), sim_policy=sim_policy)
    try:
        rep = w.verify()
        (out / "seed_verify.json").write_text(json.dumps(rep, indent=2))
        print(f"RESULT wpc stuga seed-verify: {'PASS' if rep['ok'] else 'FAIL'} problems={len(rep['problems'])} (simulate)")
        if not rep["ok"]:
            return 1
        bad = 0
        configs = [(g, m) for g in ("T-req", "A-req") for m in MODES]
        for phase in ("reads", "writes"):
            for i in range(1, k + 1):
                r = (i - 1) % len(configs)
                for g, m in configs[r:] + configs[:r]:
                    if not w.adapter.cases_for(m, phase):
                        continue                      # e.g. W1 is not registered for K-scope
                    d = out / f"{g}_{m}" / f"{'run' if phase == 'reads' else 'wrun'}{i}"
                    url, cap = w.gateway(g, m, d / "pdp")
                    doc = runner.run_once(w.adapter, gateway=g, mode=m, gateway_url=url, capture=cap, out_dir=d,
                                          run_index=i, phase=phase, baseline_fp_file=out / "baseline.fingerprint",
                                          seed_id=runner.sha256_file(w.state_path) or "", policy_stand_in=True,
                                          simulate=True, meta={"sim_policy": w.sim_policy}, write_timeout_s=3.0)
                    bad += doc["status"] != "completed"
        hits = runner.redact(out, w.adapter.secret_values())
        s = runner.summarize_dir(out)
        print(f"RESULT wpc stuga simulate: {'PASS' if not bad else 'FAIL'} runs={s['runs']['completed']} "
              f"failed={bad} k={k} policy={w.sim_policy} redacted={hits}")
        return 0 if not bad else 1
    finally:
        if world is None:
            w.close()
            shutil.rmtree(tmp, ignore_errors=True)
