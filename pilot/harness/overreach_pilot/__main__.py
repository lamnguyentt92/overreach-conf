"""CLI: `python -m overreach_pilot [--scenario go|nogo] [--results DIR]`.

simulate mode (default) runs a scenario fixture through the whole pipeline and
writes results + STATUS.json. real mode is delegated to the testbed scripts
(see run_real / RUNBOOK §3).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import Mode, Settings
from .runner import run_real, run_simulate
from .scenarios import build_go_scenario, build_nogo_scenario


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="overreach_pilot")
    p.add_argument("--scenario", choices=["go", "nogo"], default="go",
                   help="simulate scenario fixture (simulate mode only)")
    p.add_argument("--results", default="results", help="results directory")
    p.add_argument("--mode", choices=["simulate", "real"], default=None,
                   help="override PILOT_MODE")
    args = p.parse_args(argv)

    settings = Settings.from_env(results_dir=Path(args.results))
    if args.mode:
        settings.mode = Mode(args.mode)

    if settings.mode is Mode.REAL:
        try:
            run_real(settings)
        except NotImplementedError as e:
            print(f"[real-mode] {e}", file=sys.stderr)
            return 2
        return 0

    builder = build_go_scenario if args.scenario == "go" else build_nogo_scenario
    world, axes, p_dep, u_a = builder()
    result = run_simulate(world, settings, axes,
                          p_dep_evidenced=p_dep, u_a_path_available=u_a)
    d = result["decision"]
    print(f"RESULT decision={d['decision']} subtype={d['subtype']}")
    print(f"RESULT results_dir={settings.results_dir} "
          f"json={settings.results_dir / 'pilot_result.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
