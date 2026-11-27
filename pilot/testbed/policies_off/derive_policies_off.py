#!/usr/bin/env python3
"""Derive the deployed E2b policy trees (release 0.6.0) from the BLIND policies:
  primary    ideation/blind/gitlab_official_v5_*    -> agentgateway-off/, toolhive-off/
  secondary  ideation/blind/gitlab_official_v5mr_*  -> agentgateway-off-mr/, toolhive-off-mr/  ("task needs related MRs")
The mcpAuthorization / authorization rules are byte-identical; the operator adds only wiring the briefs left to the
operator: the listener port and the backendAuth block that injects u's token (read from a FILE mounted from secrets/,
never in the repo or a request). ToolHive Cedar configs are copied unchanged (upstream URL and bearer file are thv
flags, not policy). Run from pilot/:  python3 testbed/policies_off/derive_policies_off.py   (re-run = identical output)
"""
import hashlib
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
BLIND = HERE.parents[1] / "ideation" / "blind"
VARIANTS = {"off": "gitlab_official_v5", "off-mr": "gitlab_official_v5mr"}
HOST = "      host: http://gitlab/api/v4/mcp\n"
PORT = "  port: 3000\n"
BACKEND_AUTH = "    backendAuth:\n      key:\n        value:\n          file: /secrets/mcp_bearer\n"
TARGET_AUTH = "    policies:\n      backendAuth:\n        key:\n          value:\n            file: /secrets/mcp_bearer\n"


def banner(src: str, cfg: str) -> str:
    return (f"# DEPLOYED policy ({cfg}) — DERIVED from ideation/blind/{src} by\n"
            "# testbed/policies_off/derive_policies_off.py. The mcpAuthorization/authorization RULES are\n"
            "# byte-identical to the blind policy; the operator added only the listener port and the backendAuth\n"
            "# block (u's token, read from /secrets/mcp_bearer, mounted from a file in secrets/). Do not hand-edit.\n")


# every registered source is checked BEFORE anything is written (both variants or nothing)
for stem in VARIANTS.values():
    for f in (BLIND / f"{stem}_agentgateway.yaml", BLIND / f"{stem}_toolhive_authz-config.json"):
        if not f.is_file():
            raise SystemExit(f"{stem}: a registered blind policy source is missing ({f.name}); nothing written")

for suffix, stem in VARIANTS.items():
    src_agw, src_th = BLIND / f"{stem}_agentgateway.yaml", BLIND / f"{stem}_toolhive_authz-config.json"
    AGW, TH = src_agw.read_text(), src_th.read_bytes()
    assert AGW.count("\nmcp:\n") == 1 and AGW.count(HOST) == 1 and AGW.count("\n  policies:\n") == 1, stem
    assert PORT not in AGW and "backendAuth" not in AGW, f"{stem}: operator wiring already present in the blind text"
    body = AGW.replace("\nmcp:\n", "\nmcp:\n" + PORT, 1)
    body = body.replace(HOST, HOST + TARGET_AUTH, 1)
    body = body.replace("\n  policies:\n", "\n  policies:\n" + BACKEND_AUTH, 1)
    cfg = "A-" + suffix
    head = banner(src_agw.name, cfg)
    out = HERE / f"agentgateway-{suffix}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "agentgateway.yaml").write_text(head + body)
    th = HERE / f"toolhive-{suffix}"
    th.mkdir(parents=True, exist_ok=True)
    (th / "authz-config.json").write_bytes(TH)
    back = body.replace(PORT, "", 1).replace(TARGET_AUTH, "", 1).replace(BACKEND_AUTH, "", 1)
    assert back == AGW, f"{stem}: derived policy differs from the blind policy beyond the operator wiring"
    print(f"agentgateway-{suffix}/agentgateway.yaml  blind sha256 {hashlib.sha256(AGW.encode()).hexdigest()[:16]} "
          f"deployed {hashlib.sha256((head + body).encode()).hexdigest()[:16]}")
    print(f"toolhive-{suffix}/authz-config.json     byte-identical, sha256 {hashlib.sha256(TH).hexdigest()[:16]}")
