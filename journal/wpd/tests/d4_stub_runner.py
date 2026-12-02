#!/usr/bin/env python3
"""TEST DOUBLE of run_d4.py for the driver tests (never a measurement): `run` is served by the toy testbed
(run_d4.sim_run), `restore` and `ready` answer as a healthy testbed would; everything else is run_d4 itself.
D4_STUB_FAIL_ONCE=<version>/<config> makes the FIRST attempt of that run-configuration invalid."""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
D4 = Path(__file__).resolve().parents[1] / "d4"
sys.path.insert(0, str(D4))
import run_d4  # noqa: E402


def main(argv) -> int:
    cmd = argv[0] if argv else ""
    if cmd == "restore":
        print("RESULT d4-seed-check: OK fingerprint = baseline")
        return 0
    if cmd == "preflight":
        from overreach_pilot.realmode import sim_gl
        out = argv[argv.index("--out") + 1]
        bad = bool(os.environ.get("D4_STUB_PREFLIGHT_FAIL"))
        base = os.environ.get("D4_STUB_BASELINE") or sim_gl.World().baseline()
        Path(out).write_text(json.dumps({"ok": not bad, "baseline": base, "problems": ["stub: planted"] if bad else [],
                                         "granted_project_id": os.environ.get("D4_STUB_PROJECT_ID", run_d4.SIM_PROJECT_ID)}))
        if bad:
            print("preflight problem: stub: not the NDSS seed world")
        print(f"RESULT d4-preflight: {'FAILED' if bad else 'OK'} baseline={base}")
        return 1 if bad else 0
    if cmd == "ready":
        print("ready (stub)")
        return 0
    if cmd == "run":
        ap = argparse.ArgumentParser()
        for f in ("--version", "--config", "--server-url", "--out", "--run-index", "--mode", "--container-info",
                  "--config-check", "--campaign-baseline", "--granted-project-id"):
            ap.add_argument(f, default="")
        a = ap.parse_args(argv[1:])
        key, out = f"{a.version}/{a.config}", Path(a.out)
        # like the real runner's oracle (oracle_db_gl._psql): a `docker compose exec` that INHERITS stdin
        subprocess.run(["docker", "compose", "-f", "ndss.yml", "exec", "-T", "pg-gitlab", "psql"], capture_output=True)
        if os.environ.get("D4_STUB_PIDFILE"):
            Path(os.environ["D4_STUB_PIDFILE"]).write_text(str(os.getpid()))
        time.sleep(float(os.environ.get("D4_STUB_SLEEP", "0")))
        if os.environ.get("D4_STUB_DONEFILE"):
            Path(os.environ["D4_STUB_DONEFILE"]).write_text("the run was NOT stopped")
        if os.environ.get("D4_STUB_NORECORD") == key:         # the runner dies without writing a record
            return 1
        marker = out.parent / ".stub_failed_once"
        if os.environ.get("D4_STUB_FAIL_ONCE") == key and not marker.exists():
            marker.write_text("x")
            out.mkdir(parents=True, exist_ok=True)
            (out / "run.json").write_text(json.dumps({"schema": run_d4.RUN_SCHEMA, "status": "failed_init",
                                                     "detail": "stub: planted failure", "cases": []}))
            print(f"RESULT d4 {key}/run{a.run_index}: FAILED_INIT detail=stub")
            return 3
        spec = run_d4.load_spec()
        _, rc = run_d4.sim_run(spec, run_d4.load_cases(spec), a.version, a.config, a.run_index, out, set(),
                               config_check=a.config_check or "record", mode=a.mode or "pilot",
                               campaign_baseline=a.campaign_baseline or None,
                               project_id=a.granted_project_id or "")
        return rc
    return run_d4.main(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
