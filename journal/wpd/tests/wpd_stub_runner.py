#!/usr/bin/env python3
"""TEST DOUBLE of run_d7.py / run_d5.py for the driver tests (never a measurement):
    python3 wpd_stub_runner.py <item> <subcommand> ...
`run` is served by the item's toy testbed (Item.sim_run), `restore`, `preflight`, `ready` and the D7 session
answer as a healthy testbed would; every other subcommand is the real runner. Planted behaviour (environment):
WPD_STUB_FAIL_ONCE=<config>   the FIRST attempt of that run-configuration is invalid
WPD_STUB_NORECORD=<config>    the runner dies without writing a record
WPD_STUB_SLEEP / _PIDFILE / _DONEFILE   a long run, for the stop test
WPD_STUB_PREFLIGHT_FAIL, WPD_STUB_BASELINE, WPD_STUB_SESSION_FAIL, WPD_STUB_REVOKE_FAIL"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
WPD = Path(__file__).resolve().parents[1]
STUB_TOKEN = "glpat-STUBMINTEDSTUBMINTED{}"


def load(item_key: str):
    f = WPD / item_key / f"run_{item_key}.py"
    spec = importlib.util.spec_from_file_location(f"run_{item_key}", f)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"run_{item_key}"] = mod
    spec.loader.exec_module(mod)
    return mod


def main(argv) -> int:
    mod = load(argv[0])
    item, eng = mod.ITEM, mod.eng
    argv = argv[1:]
    cmd = argv[0] if argv else ""

    def opt(name, default=""):
        return argv[argv.index(name) + 1] if name in argv else default
    if cmd == "restore":
        print(f"RESULT {item.key}-seed-check: OK fingerprint = baseline")
        return 0
    if cmd == "preflight":
        from overreach_pilot.realmode import sim_gl
        bad = bool(os.environ.get("WPD_STUB_PREFLIGHT_FAIL"))
        base = os.environ.get("WPD_STUB_BASELINE") or sim_gl.World().baseline()
        Path(opt("--out")).write_text(json.dumps({"ok": not bad, "baseline": base, "granted_project_id": "1",
                                                  "problems": ["stub: planted"] if bad else []}))
        if bad:
            print("preflight problem: stub: not the NDSS seed world")
        print(f"RESULT {item.key}-preflight: {'FAILED' if bad else 'OK'} baseline={base}")
        return 1 if bad else 0
    if cmd == "ready":
        print("ready (stub)")
        return 0
    if cmd == "session-start" and item.key == "d7":
        if os.environ.get("WPD_STUB_SESSION_FAIL"):
            print("RESULT d7-session: FAILED stub: planted")
            return 1
        sd, pdir = Path(os.environ["WPD_SECRET_DIR"]), Path(opt("--out")) / "principal"
        pdir.mkdir(parents=True, exist_ok=True)
        spec = eng.load_spec(item)
        rec = {"schema": "overreach-journal-d7-principal/1", "session": "stub", "principals": {}, "revoked": False}
        for i, key in enumerate(spec["principals"]):
            (sd / f"pat_{key}").write_text(STUB_TOKEN.format(i))
            rec["principals"][key] = {"key": key, "role": spec["principals"][key]["role"], "token_id": 100 + i,
                                      "bot_username": mod.SIM_BOTS[key], "scopes": ["api"], "simulated": True}
        (pdir / "current.json").write_text(json.dumps(rec))
        print(f"RESULT d7-session: OK minted {len(rec['principals'])} project access token(s) (stub; values not shown)")
        return 0
    if cmd == "session-end" and item.key == "d7":
        cur = Path(opt("--out")) / "principal" / "current.json"
        if not cur.is_file():
            print("RESULT d7-session-end: OK nothing was minted in this session")
            return 0
        if os.environ.get("WPD_STUB_REVOKE_FAIL"):
            print("RESULT d7-session-end: FAILED a minted token may still be valid (stub: planted)")
            return 1
        rec = json.loads(cur.read_text())
        rec["revoked"] = True
        for f in Path(os.environ["WPD_SECRET_DIR"]).glob("pat_*"):
            f.unlink()
        (cur.parent / "session-stub.json").write_text(json.dumps(rec))
        cur.unlink()
        print("RESULT d7-session-end: OK every minted token is revoked (stub)")
        return 0
    if cmd == "run":
        ap = argparse.ArgumentParser()
        for f in ("--config", "--out", "--run-index", "--mode", "--container-info", "--config-check",
                  "--campaign-baseline", "--principal"):
            ap.add_argument(f, default="")
        a = ap.parse_args(argv[1:])
        out = Path(a.out)
        # like the real runner's oracle (oracle_db_gl._psql): a `docker compose exec` that INHERITS stdin
        subprocess.run(["docker", "compose", "-f", "ndss.yml", "exec", "-T", "pg-gitlab", "psql"], capture_output=True)
        if os.environ.get("WPD_STUB_PIDFILE"):
            Path(os.environ["WPD_STUB_PIDFILE"]).write_text(str(os.getpid()))
        time.sleep(float(os.environ.get("WPD_STUB_SLEEP", "0")))
        if os.environ.get("WPD_STUB_DONEFILE"):
            Path(os.environ["WPD_STUB_DONEFILE"]).write_text("the run was NOT stopped")
        if os.environ.get("WPD_STUB_NORECORD") == a.config:
            return 1
        marker = out.parent / ".stub_failed_once"
        if os.environ.get("WPD_STUB_FAIL_ONCE") == a.config and not marker.exists():
            marker.write_text("x")
            out.mkdir(parents=True, exist_ok=True)
            (out / "run.json").write_text(json.dumps({"schema": item.run_schema, "status": "failed_init",
                                                     "detail": "stub: planted failure", "cases": []}))
            print(f"RESULT {item.key} {a.config}/run{a.run_index}: FAILED_INIT detail=stub")
            return 3
        spec = eng.load_spec(item)
        _, rc = item.sim_run(spec, eng.load_cases(spec), a.config, a.run_index, out, set(), mode=a.mode or "pilot",
                             config_check=a.config_check or "record", campaign_baseline=a.campaign_baseline or None)
        return rc
    return eng.main(item, argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
