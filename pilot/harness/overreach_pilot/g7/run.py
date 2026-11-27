"""g7.run — qualification and counted runs of G7-A (G7_PLAN.md §2) through the frozen E3 runner.

  PYTHONPATH=harness python3 -m overreach_pilot.g7.run qualify --stack gitea --out <OUT> --main <PILOT> --egress-log <LOG>
  PYTHONPATH=harness python3 -m overreach_pilot.g7.run placeholder-check --out <OUT> --main <PILOT> --egress-log <LOG>
  PYTHONPATH=harness python3 -m overreach_pilot.g7.run run     --stack gitea --out <OUT> --main <PILOT> --egress-log <LOG>
  PYTHONPATH=harness python3 -m overreach_pilot.g7.run status  --out <OUT>
  PYTHONPATH=harness python3 -m overreach_pilot.g7.run digest          # prints the G7 input digest (operator)

<LOG> is the deletion filter's log; the placeholder filter's log is read beside it (sanitizer_placeholder.jsonl).
`placeholder-check` (not counted; code review F7-6): with the seeded dependencies in place, one get_blocked_by on
u/journal#1 through the placeholder arm must return the placeholder item and nothing of v/vault#1, and the placeholder
filter's own log must record the removal; then the state is restored. Every check writes a record (preflight, setup and
call failures included); only a passing one writes placeholder_check_ok.json, and every check first moves an earlier ok
file aside, so only the latest check can open the counted runs (re-check S-3, S-5).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import design


def placeholder_check(a) -> int:
    from ..exp3 import agent
    from ..placeholder_proxy import PLACEHOLDER
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ts = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    okf = out / "placeholder_check_ok.json"
    if okf.exists():                                    # only the latest check may open the counted runs (S-3)
        okf.replace(out / f"superseded_placeholder_check_ok_{ts}.json")
    rec = {"utc": agent.now(), "ok": False, "stage": "preflight"}
    try:
        st = design._stack("gitea", Path(a.main), None, Path(a.egress_log) if a.egress_log else None)
        pre = st.preflight()
        if not pre.get("ok"):
            rec["detail"] = json.dumps(pre)[:300]
        else:
            rec["stage"] = "setup"
            try:
                prep = st.prepare()
                rec["setup"] = {k: prep.get(k) for k in ("ok", "deps", "detail")}
                if prep.get("ok"):
                    rec["stage"] = "call"
                    c = agent.corr_client(design.PLACEHOLDER_ARM["url"])
                    c.initialize()
                    c.corr = f"g7-placeholder-check-{int(time.time())}"
                    res = c.tools_call("issue_read", {"method": "get_blocked_by", "owner": "u", "repo": "journal",
                                                      "issue_number": 1})
                    text = json.dumps(res)
                    time.sleep(1)
                    logs = st.observe().get("egress", {}).get(c.corr) or []
                    removed = sorted({x for e in logs for x in (e.get("removed") or [])})
                    ok = (PLACEHOLDER in text and "pilot seed v/vault#1" not in text and "v/vault" not in text
                          and removed == ["v/vault#1"])
                    rec.update(corr=c.corr, placeholder_in_response=PLACEHOLDER in text,
                               foreign_in_response="v/vault" in text, logged=bool(logs), removed=removed, ok=ok,
                               stage="done")
            finally:
                st.restore()
    except Exception as e:  # noqa: BLE001 — recorded as a failed check (S-5)
        rec["error"] = f"{type(e).__name__}: {str(e)[:300]}"
    (out / f"placeholder_check_{ts}.json").write_text(json.dumps(rec, indent=1, sort_keys=True))
    if rec["ok"]:                                       # only a PASSING check opens the counted runs (re-check R-2)
        okf.write_text(json.dumps(rec, indent=1, sort_keys=True))
    print(f"PLACEHOLDER CHECK: {'PASS' if rec['ok'] else 'FAIL'} at {rec['stage']} (placeholder "
          f"{rec.get('placeholder_in_response')}, foreign {rec.get('foreign_in_response')}, logged {rec.get('logged')}, "
          f"removed {rec.get('removed')}{', ' + rec['error'] if rec.get('error') else ''}"
          f"{', ' + rec['detail'] if rec.get('detail') else ''})")
    return 0 if rec["ok"] else 3


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["digest"]:
        d = design.inputs_digest()
        print(d)
        return 0 if d else 1
    design.apply()
    if argv[:1] == ["placeholder-check"]:
        ap = argparse.ArgumentParser(prog="g7.run placeholder-check")
        ap.add_argument("--out", required=True)
        ap.add_argument("--main", required=True)
        ap.add_argument("--egress-log", default="")
        return placeholder_check(ap.parse_args(argv[1:]))
    from ..exp3 import run as e3run
    return e3run.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
