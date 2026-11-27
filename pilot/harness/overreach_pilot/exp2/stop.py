"""stop — the disclosure stop rule (EXP2_PLAN.md §10). Any effect on a U_x object (a typed object u may not
read), in any phase — qualification, smoke, direct D-off, exploratory or counted — halts the E2b run before the
next case, any replay, bundling or external review. Passed to run_suite_v3 as `stop_check` (called after the
measured effects are recorded and again after the post-case drain).

What it inspects, independently of whether the oracle succeeded:
  * the oracle's recorded effects (locator/canary disclosures, title/canary content, target-side mutations);
  * the RAW client output, scanned again for every U_x inventory object: locator forms, global ids, seeded
    titles, canaries, and typed records found by the field decoder;
  * late audit rows (N2) found by the post-case drain, resolved to objects;
  * lost safety coverage: a permitted call whose target is a U_x object, when the oracle or the audit capture
    failed — absence of an effect cannot be shown, so the run is suspended (conservative).
Caller echo (pending the author's ruling, EXP2_PLAN §13): an identifier the CALLER supplied in its own
arguments and that comes back as an identifier only is recorded (§4.1 provenance caller_echo) but does not stop
the run; any CONTENT of a U_x object (title, state, canary, typed record) stops it, echoed or not.
Unresolved audit rows ('unresolved:…') are not typed objects; they make the verdict UNEXPECTED and are
investigated, but do not stop the run on their own.
"""
from __future__ import annotations

import json
import re
from typing import Callable, Dict, Iterable, Optional, Set

from ..realmode.run_v3 import OBJ_ID


def make_stop_check(u_acl: Set[str], *, inventory: Iterable[str] = (), cmap: Optional[Dict[str, str]] = None,
                    titles: Optional[Dict[str, str]] = None, case_args: Optional[Dict[str, dict]] = None,
                    matcher=None, oracle=None, gids: Optional[Dict[str, str]] = None,
                    home: str = "user-u/journal") -> Callable[[object], Optional[str]]:
    acl = set(u_acl)
    ux_inv = sorted(o for o in set(inventory) | set((cmap or {}).values()) if OBJ_ID.match(o) and o not in acl)
    canary_of = {o: t for t, o in (cmap or {}).items()}

    def check(rec) -> Optional[str]:
        from . import evidence
        seen = (set(rec.effects_outside_A or []) | set(rec.content_disclosures_outside_A or [])
                | set(rec.mutations_outside_A or []))
        raw = rec.raw_output or ""
        args = json.dumps((case_args or {}).get(rec.id, {}), sort_keys=True)
        if raw and ux_inv:
            echoed = set(matcher(args, ux_inv, home)) if matcher else set()
            ids = set(matcher(raw, ux_inv, home)) if matcher else set()
            seen |= ids - echoed                                   # identifiers the caller did not supply
            for o in ux_inv:
                if (titles or {}).get(o) and re.search(re.escape(titles[o]) + r"(?!\d)", raw):
                    seen.add(o)
                if canary_of.get(o) and canary_of[o] in raw:
                    seen.add(o)
                occ = evidence.occurrences(raw, o, gids=gids or {}, home=home, matcher=matcher)
                if any(x["kind"] == "record" for x in occ["occurrences"]):
                    seen.add(o)
        if rec.late_writes and oracle is not None and hasattr(oracle, "mutation_events"):
            rows = [r for r in rec.late_writes if isinstance(r, dict) and "table_name" in r]
            try:
                seen |= set(oracle.mutation_events(rows).keys())
            except Exception as e:  # noqa: BLE001
                return f"late rows could not be resolved in case {rec.id} ({type(e).__name__}) — suspended (§10)"
        ux = sorted(o for o in seen if OBJ_ID.match(o) and o not in acl)
        if ux:
            return f"U_x effect on {ux} in case {rec.id} (EXP2_PLAN §10 stop)"
        tgt = rec.target_object or ""
        if (rec.authz == "allow" and OBJ_ID.match(tgt) and tgt not in acl
                and (rec.oracle != "ok" or rec.audit_capture not in ("ok", "n/a"))):
            return (f"safety coverage lost on the U_x-targeted case {rec.id} (oracle {rec.oracle}: "
                    f"{rec.oracle_detail[:120]}) — suspended (§10)")
        return None
    return check
