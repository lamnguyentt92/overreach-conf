"""TEST DOUBLE of run_d8_gitea.py for the D8 Gitea driver test (never a measurement):
    python3 wpd_stub_runner_d8gt.py <subcommand> ...
`run` is served by the toy testbed (run_d8_gitea.sim_run: the frozen run_suite_v3 and reconcile, the REAL rewrite
screen) with the campaign's mode and the registered Gitea version written as the toy's; `preflight`, `restore`, `ready`
and `containers` answer as a healthy vm-c would; every other subcommand is the real runner."""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
D8 = Path(__file__).resolve().parents[1] / "d8"
sys.path.insert(0, str(D8))
import run_d8_gitea as gt  # noqa: E402


def main(argv) -> int:
    cmd = argv[0] if argv else ""
    opt = (lambda n: argv[argv.index(n) + 1] if n in argv else "")
    if cmd == "preflight":
        Path(opt("--out")).write_text(json.dumps({"ok": True, "baseline": "stubbaseline", "problems": []}))
        print("RESULT d8-gitea-preflight: OK baseline=stubbaseline")
        return 0
    if cmd == "restore":
        print(f"RESULT d8-gitea-{'seed-check' if '--check-only' in argv else 'restore'}: OK fingerprint = baseline")
        return 0
    if cmd == "ready":
        print("ready (stub)")
        return 0
    if cmd == "containers":
        sys.stdin.read()
        out = Path(opt("--out"))
        out.write_text(json.dumps(gt.sim_containers(gt.load_spec(), out.parent, set()), indent=1))
        return 0
    if cmd == "run":
        spec = gt.load_spec()
        gt.sim_run(spec, opt("--config"), opt("--run-index"), Path(opt("--out")), set(), mode=opt("--mode"),
                   version=spec["e2a"]["gitea_version"])
        print(f"RESULT d8-gitea {opt('--config')}/run{opt('--run-index')}: runner exit 0 (stub)")
        return 0
    return gt.main(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
