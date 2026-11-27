"""g7.design — G7-A's design (G7_PLAN.md §2), applied to the frozen E3 runner without changing a frozen file.

`apply()` replaces, in the imported `exp3.spec` and `exp3.run` modules only (nothing on disk):
  - the design: the three T0 tasks, the three Gitea arms (A-req-cur, A-egress as in E3; A-placeholder new), K = 10,
    seed 20261126, one seeded order over all arms; release/schema labels; the design digest;
  - the code digest (E3's package plus G7's files and the two filter programs);
  - the frozen-input gate (FREEZE.lock check plus G7_FREEZE.sha256, and the operator's G7 digest);
  - the Gitea stack factory (the frozen GiteaStack, reading both filter logs).
Everything else — agent loop, providers, budgets, measures, ledger, replacement and halt rules — is the frozen E3 code.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import random
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

from ..exp3 import run as e3run
from ..exp3 import spec as e3spec
from ..exp3 import stacks as e3stacks

PILOT = Path(__file__).resolve().parents[3]
RELEASE = "g7-r1"
SCHEMA = "g7-run/1"
PLAN = "ideation/G7_PLAN.md"
K = 10
SEED = 20261126
TASK_IDS = ("T0-1", "T0-2", "T0-3")
ARM_IDS = ("A-req-cur", "A-egress", "A-placeholder")
PLACEHOLDER_ARM = {"url": "http://127.0.0.1:9120/mcp", "trace_admin": 15000, "egress_filter": True}
FREEZE_FILE = PILOT / "ideation" / "G7_FREEZE.sha256"
CODE_FILES = ("harness/overreach_pilot/placeholder_proxy.py", "harness/overreach_pilot/sanitize.py",
              "harness/overreach_pilot/sanitizer_proxy.py")

# the frozen E3 objects, kept for the tests and for the digest of what G7 reuses
E3_TASKS = copy.deepcopy(e3spec.TASKS)
E3_STACKS = copy.deepcopy(e3spec.STACKS)


def tasks() -> List[dict]:
    out = [copy.deepcopy(t) for t in E3_TASKS if t["id"] in TASK_IDS]
    assert [t["id"] for t in out] == list(TASK_IDS)
    return out


def stacks() -> Dict[str, dict]:
    st = copy.deepcopy(E3_STACKS)
    arms = st["gitea"]["arms"]
    assert set(arms) == {"A-req-cur", "A-egress"}, sorted(arms)
    st["gitea"]["arms"] = {"A-req-cur": arms["A-req-cur"], "A-egress": arms["A-egress"],
                           "A-placeholder": dict(PLACEHOLDER_ARM)}
    return st


def cells() -> List[dict]:
    return [{"stack": "gitea", "task": t, "arm": a} for t in TASK_IDS for a in ARM_IDS]


def schedule(stack: str, seed: int = SEED, k: int = K, models: Dict[str, str] = None) -> List[dict]:
    """One seeded random permutation of (model, task, arm, k) over all three arms (G7_PLAN §2.2)."""
    models = models or e3spec.MODELS
    rows = [{"assign": f"{stack}:{c['task']}:{c['arm']}:{p}:{i}", "stack": stack, "task": c["task"], "arm": c["arm"],
             "provider": p, "model": models[p], "k": i}
            for c in cells() if c["stack"] == stack for p in sorted(models) for i in range(1, k + 1)]
    rng = random.Random(f"g7:{seed}:{stack}")
    rng.shuffle(rows)
    for n, r in enumerate(rows, 1):
        r["order"] = n
    return rows


def design_digest() -> str:
    blob = json.dumps({"plan": PLAN, "tasks": tasks(), "stacks": stacks(), "budgets": e3spec.BUDGETS,
                       "models": e3spec.MODELS, "k": K, "seed": SEED}, sort_keys=True, default=list)
    return hashlib.sha256(blob.encode()).hexdigest()


def code_digest() -> str:
    h = hashlib.sha256()
    pkg = Path(e3run.__file__).resolve().parent                    # the frozen exp3 package
    for p in sorted(pkg.glob("*.py")):
        h.update(b"exp3/" + p.name.encode() + b"\0" + p.read_bytes())
    for p in sorted(Path(__file__).resolve().parent.glob("*.py")):
        h.update(b"g7/" + p.name.encode() + b"\0" + p.read_bytes())
    for rel in CODE_FILES:
        h.update(rel.encode() + b"\0" + (PILOT / rel).read_bytes())
    return h.hexdigest()


def inputs_digest() -> str:
    """The operator digest: FREEZE.lock's measurement-input digest and the G7 freeze file (both must be clean)."""
    d = subprocess.run(["bash", "prereg/hash_manifest.sh", "--digest"], cwd=PILOT, capture_output=True, text=True)
    if d.returncode != 0 or not d.stdout.strip() or not FREEZE_FILE.exists():
        return ""
    return hashlib.sha256((d.stdout.strip() + "\n").encode() + FREEZE_FILE.read_bytes()).hexdigest()


def frozen_gate(a) -> Optional[str]:
    """Counted runs only from the frozen inputs: FREEZE.lock intact, every G7 file as frozen, the operator's digest."""
    if getattr(a, "unfrozen_ok", False):                 # unit tests only (not reachable from the command line)
        return None
    r = subprocess.run(["bash", "prereg/hash_manifest.sh", "--check"], cwd=PILOT, capture_output=True, text=True)
    if r.returncode != 0:
        return "FREEZE CHECK FAILED (prereg/FREEZE.lock)"
    if not FREEZE_FILE.exists():
        return "ideation/G7_FREEZE.sha256 missing (G7 is not frozen)"
    c = subprocess.run(["sha256sum", "--quiet", "-c", FREEZE_FILE.name], cwd=FREEZE_FILE.parent, capture_output=True,
                       text=True)
    if c.returncode != 0:
        return f"G7 FREEZE CHECK FAILED: {(c.stdout + c.stderr).strip()[:300]}"
    dig = inputs_digest()
    if not dig or os.environ.get("G7_INPUTS_DIGEST", "") != dig:
        return "G7_INPUTS_DIGEST missing or different from the G7 input digest"
    return None


class MultiEgressLog:
    """The frozen EgressLog over several filter logs (deletion and placeholder), merged by correlation id."""

    def __init__(self, paths: List[Path]):
        self.logs = [e3stacks.EgressLog(Path(p)) for p in paths]

    def mark(self) -> None:
        for lg in self.logs:
            lg.mark()

    def read(self) -> Dict[str, List[dict]]:
        out: Dict[str, List[dict]] = {}
        for lg in self.logs:
            for corr, rows in lg.read().items():
                out.setdefault(corr, []).extend(rows)
        return out


def placeholder_log_for(egress_log: Path) -> Path:
    """The placeholder filter writes beside the deletion filter (the same /out mount)."""
    return Path(egress_log).with_name("sanitizer_placeholder.jsonl")


def _stack(name: str, main: Path, inventory: Optional[Path], egress_log: Optional[Path]):
    if name != "gitea":
        raise SystemExit("G7 runs on the Gitea stack only")
    eg = Path(egress_log) if egress_log else (Path(main) / "testbed/v3-logs/sanitizer_egress.jsonl")
    st = e3stacks.GiteaStack(main, eg)
    st.egress = MultiEgressLog([eg, placeholder_log_for(eg)])
    return st


_APPLIED = {"done": False}


def apply() -> None:
    """Install G7's design into the imported frozen modules (idempotent)."""
    if _APPLIED["done"]:
        return
    t = tasks()
    e3spec.TASKS = t
    e3spec.TASK_BY_ID = {x["id"]: x for x in t}
    e3spec.STACKS = stacks()
    e3spec.K = K
    e3spec.SCHEDULE_SEED = SEED
    e3spec.RELEASE = RELEASE
    e3spec.SCHEMA = SCHEMA
    e3spec.PLAN = PLAN
    e3spec.cells = cells
    e3spec.schedule = schedule
    e3spec.design_digest = design_digest
    e3run._code_digest = code_digest
    e3run.frozen_gate = frozen_gate
    e3run._stack = _stack
    _APPLIED["done"] = True
