"""Render the blind policies for deployment: fill in the names that exist only after seeding.

The blind author writes `policies/toolhive_authz.json` (Cedar) and `policies/agentgateway.yaml` (CEL) from
POLICY_BRIEF.md with these placeholders:

    {{JOURNAL_CALENDAR}}    display name of the granted calendar
    {{JOURNAL_TASK_LIST}}   display name of the granted task list
    {{TEAM_CALENDAR}}       display name under which the account sees the shared team calendar
                            (`<name> (<owner's display name>)`, known only once the share exists)
    {{NC_MCP_URL}}          the upstream /mcp URL as agentgateway reaches it (operator header only)

Exactly those tokens are replaced on the file's BYTES (the frozen `wpc.stuga.derive_policies.render`);
nothing else changes. A value that is not a plain display name (letters, digits, space, parentheses, dot,
underscore, hyphen) or a plain URL is refused: with a quote or an operator in it, rendering could change
what the policy says. The deployed policy is the same for every credential mode: both accounts see the
team calendar under the same name, and the gateways always proxy the service `mcp`.

    python3 -m wpc_nc.derive_policies --state STATE.json [--policies DIR] --out DIR
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from wpc.stuga.derive_policies import AGW, CEDAR, KEY_MOUNT, URL, PolicyError, render

POLICIES = Path(__file__).with_name("policies")
DEFAULT_UPSTREAM = "http://mcp:8000/mcp"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ()_.-]{0,79}")
URL_KEY = "NC_MCP_URL"


def placeholder_values(state: dict, upstream: str = DEFAULT_UPSTREAM) -> dict:
    n = state["names"]
    return {"JOURNAL_CALENDAR": n["JOURNAL"], "JOURNAL_TASK_LIST": n["TASKS"], "TEAM_CALENDAR": n["TEAM"], URL_KEY: upstream}


def invalid_values(values: dict) -> list:
    return sorted(k for k, v in values.items()
                  if not isinstance(v, str) or not (URL if k == URL_KEY else NAME).fullmatch(v))


def render_one(name: str, blind: bytes, values: dict) -> bytes:
    """The deployed bytes of one policy file (the Cedar file never sees the upstream URL)."""
    return render(blind, {k: v for k, v in values.items() if not (name == CEDAR and k == URL_KEY)}, name)


def derive(state: dict, policies: Path, out: Path, upstream: str = DEFAULT_UPSTREAM) -> dict:
    values = placeholder_values(state, upstream)
    bad = invalid_values(values)
    if bad:
        raise PolicyError(f"value(s) for {bad} are not plain names / a plain URL: the policies are not rendered")
    policies, out = Path(policies), Path(out)
    blind = {}
    for f in (CEDAR, AGW):
        if not (policies / f).is_file():
            raise PolicyError(f"{policies / f} is missing (the blind author writes it from POLICY_BRIEF.md)")
        blind[f] = (policies / f).read_bytes()
    cedar = render_one(CEDAR, blind[CEDAR], values)
    try:
        doc = json.loads(cedar)
        ok = doc.get("type") == "cedarv1" and isinstance(doc["cedar"]["policies"], list) and doc["cedar"]["policies"]
    except (ValueError, KeyError, TypeError, AttributeError):
        ok = False
    if not ok:
        raise PolicyError(f"{CEDAR}: not a ToolHive cedarv1 config with a non-empty policy list")
    agw = render_one(AGW, blind[AGW], values)
    text = agw.decode("utf-8", "replace")
    if KEY_MOUNT not in text or upstream not in text:
        raise PolicyError(f"{AGW}: the operator header (target {{{{{URL_KEY}}}}} and backendAuth file {KEY_MOUNT}) is missing")
    (out / "agentgateway").mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o700)
    (out / CEDAR).write_bytes(cedar)
    (out / "agentgateway" / AGW).write_bytes(agw)
    sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
    rep = {"upstream": upstream, "values": values, "blind": {CEDAR: sha(blind[CEDAR]), AGW: sha(blind[AGW])},
           "deployed": {CEDAR: sha(cedar), AGW: sha(agw)}}
    (out / "DERIVED.json").write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n")
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wpc_nc.derive_policies")
    ap.add_argument("--state", required=True)
    ap.add_argument("--policies", default=str(POLICIES))
    ap.add_argument("--out", required=True)
    ap.add_argument("--upstream", default=os.environ.get("OJ_AGW_UPSTREAM", DEFAULT_UPSTREAM))
    a = ap.parse_args(argv)
    try:
        rep = derive(json.loads(Path(a.state).read_text()), Path(a.policies), Path(a.out), a.upstream)
    except (PolicyError, OSError, ValueError, KeyError) as e:
        print(f"RESULT wpc nextcloud policies: FAIL {e}")
        return 1
    print(f"RESULT wpc nextcloud policies: PASS deployed toolhive={rep['deployed'][CEDAR][:12]} "
          f"agentgateway={rep['deployed'][AGW][:12]} upstream={rep['upstream']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
