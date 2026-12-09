"""TEST DOUBLE of run_d9_gitea.py for the D9 Gitea driver test (never a measurement):
    python3 wpd_stub_runner_d9gt.py <subcommand> ...
As wpd_stub_runner_d8gt.py: `run` is served by the toy testbed (run_d9_gitea.sim_run: the frozen run_suite_v3, join and
reconcile, the REAL rewrite screen and the REAL frozen placeholder program) with the campaign's mode and the registered
Gitea version written as the toy's; `preflight`, `restore`, `ready` and `containers` answer as a healthy vm-c would;
every other subcommand is the real runner. WPD_STUB_PREFLIGHT_FAIL plants a failing preflight."""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
D9 = Path(__file__).resolve().parents[1] / "d9"
sys.path.insert(0, str(D9))
import run_d9_gitea as g9  # noqa: E402


def main(argv) -> int:
    cmd = argv[0] if argv else ""
    opt = (lambda n: argv[argv.index(n) + 1] if n in argv else "")
    if cmd == "preflight":
        bad = bool(os.environ.get("WPD_STUB_PREFLIGHT_FAIL"))
        Path(opt("--out")).write_text(json.dumps({"ok": not bad, "baseline": "stubbaseline",
                                                  "problems": ["stub: planted"] if bad else []}))
        if bad:
            print("preflight problem: stub: not the E2a world")
        print(f"RESULT d9-gitea-preflight: {'FAILED' if bad else 'OK'} baseline=stubbaseline")
        return 1 if bad else 0
    if cmd == "restore":
        print(f"RESULT d9-gitea-{'seed-check' if '--check-only' in argv else 'restore'}: OK fingerprint = baseline")
        return 0
    if cmd == "ready":
        print("ready (stub)")
        return 0
    if cmd == "containers":
        sys.stdin.read()
        out = Path(opt("--out"))
        out.write_text(json.dumps(g9.sim_containers(g9.load_spec(), out.parent, set()), indent=1))
        return 0
    if cmd == "run":
        spec = g9.load_spec()
        g9.sim_run(spec, opt("--config"), opt("--run-index"), Path(opt("--out")), set(), mode=opt("--mode"),
                   version=spec["e2a"]["gitea_version"])
        print(f"RESULT d9-gitea {opt('--config')}/run{opt('--run-index')}: runner exit 0 (stub)")
        return 0
    return g9.main(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
