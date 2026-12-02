"""Render the blind policies for deployment: fill in the ids that exist only after seeding.

The blind author writes `policies/toolhive_authz.json` (Cedar, ToolHive authz config) and
`policies/agentgateway.yaml` (agentgateway config with CEL rules) from POLICY_BRIEF.md, using
placeholders because every id is random and created by the seed:

    {{WORKSPACE_ID}}   the workspace W          {{J_DOC_ID}}     page J
    {{F_FOLDER_ID}}    folder F                 {{DATABASE_ID}}  the database that holds table T
    {{TABLE_ID}}       table T
    {{STUGA_MCP_URL}}  the upstream /mcp URL as agentgateway reaches it (operator header only)

This script replaces exactly those tokens on the file's BYTES and changes nothing else, line endings
included (as the NDSS `derive_policies_gl.py` does for the target host). It refuses a policy with an
unknown or left-over placeholder, a Cedar file that is not valid JSON of type cedarv1, and an
agentgateway file without the operator header (upstream target and backendAuth key file). SHA-256 of
the blind and the deployed files (equal to `sha256sum` of each file) are written next to them.

    python3 -m wpc.stuga.derive_policies --state STATE.json --policies DIR --out DIR
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

PLACEHOLDER = re.compile(rb"\{\{([A-Z0-9_]+)\}\}")
LEFTOVER = re.compile(rb"\{\{[^{}\r\n]*\}\}")
CEDAR, AGW = "toolhive_authz.json", "agentgateway.yaml"
KEY_MOUNT = "/secrets/mcp_bearer"
UNSEEDED = "unseeded-object"          # never equals an id: a rule on it matches nothing


class PolicyError(Exception):
    pass


def render(data: bytes, values: dict, name: str) -> bytes:
    unknown = sorted({m.decode() for m in PLACEHOLDER.findall(data)} - set(values))
    if unknown:
        raise PolicyError(f"{name}: unknown placeholder(s) {unknown}; allowed: {sorted(values)}")
    out = PLACEHOLDER.sub(lambda m: values[m.group(1).decode()].encode(), data)
    if LEFTOVER.search(out):                       # e.g. a lower-case or misspelt {{ name }}
        raise PolicyError(f"{name}: a placeholder was left unrendered")
    return out


def placeholder_values(state: dict, upstream: str) -> dict:
    db = state.get("database") or {}
    have_db = bool(db.get("available"))
    return {"WORKSPACE_ID": state["workspace_id"], "J_DOC_ID": state["docs"]["J"]["doc_id"],
            "F_FOLDER_ID": state["folders"]["F_idx"],
            "DATABASE_ID": state["docs"]["D"]["doc_id"] if have_db else UNSEEDED,
            "TABLE_ID": db.get("table_id") if have_db else UNSEEDED,
            "STUGA_MCP_URL": upstream}


ID = re.compile(r"[A-Za-z0-9_-]{1,64}")                      # Stuga ids: ws-…, f_…, tbl_…, 10-12 alphanumerics
URL = re.compile(r"https?://[A-Za-z0-9.-]{1,253}(:\d{1,5})?(/[A-Za-z0-9._/-]{0,200})?")


def invalid_values(values: dict) -> list:
    """Placeholder names whose value is not a plain id (or, for the upstream, a plain URL). A value with a
    quote, a space or an operator would change what the rendered policy says, so it is never rendered."""
    return sorted(k for k, v in values.items()
                  if not isinstance(v, str) or not (URL if k == "STUGA_MCP_URL" else ID).fullmatch(v))


def derive(state: dict, policies: Path, out: Path, upstream: str = "http://node:8787/mcp") -> dict:
    values = placeholder_values(state, upstream)
    bad = invalid_values(values)
    if bad:
        raise PolicyError(f"value(s) for {bad} are not plain ids / a plain URL: the policies are not rendered")
    policies, out = Path(policies), Path(out)
    for f in (CEDAR, AGW):
        if not (policies / f).is_file():
            raise PolicyError(f"{policies / f} is missing (the blind author writes it from POLICY_BRIEF.md)")
    cedar_blind = (policies / CEDAR).read_bytes()
    agw_blind = (policies / AGW).read_bytes()
    cedar = render(cedar_blind, {k: v for k, v in values.items() if k != "STUGA_MCP_URL"}, CEDAR)
    try:
        cfg = json.loads(cedar.decode("utf-8"))
    except ValueError as e:
        raise PolicyError(f"{CEDAR}: not valid JSON after rendering: {e}") from None
    if cfg.get("type") != "cedarv1" or not isinstance((cfg.get("cedar") or {}).get("policies"), list):
        raise PolicyError(f"{CEDAR}: expected a ToolHive authz config of type cedarv1 with cedar.policies")
    agw = render(agw_blind, values, AGW)
    if upstream.encode() not in agw:
        raise PolicyError(f"{AGW}: the operator header's upstream target ({{{{STUGA_MCP_URL}}}}) is missing")
    if KEY_MOUNT.encode() not in agw or b"backendAuth" not in agw:
        raise PolicyError(f"{AGW}: the operator header's backendAuth key file ({KEY_MOUNT}) is missing")
    (out / "agentgateway").mkdir(parents=True, exist_ok=True)
    (out / CEDAR).write_bytes(cedar)
    (out / "agentgateway" / AGW).write_bytes(agw)
    h = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
    rep = {"blind": {CEDAR: h(cedar_blind), AGW: h(agw_blind)}, "deployed": {CEDAR: h(cedar), AGW: h(agw)},
           "placeholders": sorted(values), "upstream": upstream,
           "database_seeded": values["DATABASE_ID"] != UNSEEDED}
    (out / "DERIVED.json").write_text(json.dumps(rep, indent=2, sort_keys=True))
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wpc.stuga.derive_policies")
    ap.add_argument("--state", required=True)
    ap.add_argument("--policies", default=str(Path(__file__).with_name("policies")))
    ap.add_argument("--out", required=True)
    ap.add_argument("--upstream", default=os.environ.get("OJ_AGW_UPSTREAM", "http://node:8787/mcp"))
    a = ap.parse_args(argv)
    try:
        rep = derive(json.loads(Path(a.state).read_text()), Path(a.policies), Path(a.out), a.upstream)
    except PolicyError as e:
        print(f"RESULT wpc stuga policies: FAIL {e}")
        return 1
    print(f"RESULT wpc stuga policies: PASS cedar={rep['deployed'][CEDAR][:12]} agentgateway={rep['deployed'][AGW][:12]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
