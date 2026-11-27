#!/usr/bin/env python3
"""Experiment 2, §9 step 3 — capability capture on vm-c (EXP2_PLAN revision 4). Benign; no claim-bearing call.

    cd ~/overreach/pilot && set -a && . secrets/tokens.env && set +a && python3 -I scripts/exp2_capture.py

What it does, in order; every step records its outcome and the run continues after a failure:
 1. mints a short-lived admin API token through `gitlab-rails runner` (as the backend-2 seed does);
 2. records the GitLab version and the instance settings whose names contain "mcp";
 3. lists the fine-grained (granular) permission definitions shipped with this GitLab whose names mention mcp,
    work items, issues, notes or merge requests;
 4. creates user-u's fine-grained personal access token (EXP2_PLAN D1) through `POST /user/personal_access_tokens`
    with user-u's existing token, scoped to user-u/journal and user-u/notes; stores it ONLY in
    secrets/tokens.env as GITLAB_TOKEN_U_FG (never printed or written elsewhere);
 4b. creates a 2-hour OAuth access token with the `mcp` scope for user-u through `gitlab-rails runner` (D1's OAuth
    route; destroyed at cleanup);
 5. captures the UPSTREAM `tools/list` of the built-in MCP server (`/api/v4/mcp`) with the fine-grained token and with
    the OAuth token, and records the HTTP outcome of the same request with user-u's legacy api token;
 6. records the database tables relevant to the hierarchy and merge-request channels;
 7. world-state attempts on two throw-away projects (user-u/exp2-scratch-a-<run>, -b-<run>), never on the frozen world: a task
    in -b as a child of an issue in -a (cross-project), else in -a (same project), recording GitLab's error text;
    a merge request in -b whose description references the -a issue, and whether GitLab then lists it as a
    related merge request of that issue; with the tables each attempt wrote (pg_stat deltas);
 8. destroys the scratch projects and revokes the temporary tokens (admin; user-u's, if one had to be minted).
Output: results/exp2_capture/<UTC>/ (capability.json, tools_list_upstream.json, LOG.txt; git ignores results/, so
`git pull` is never blocked). The coordinator commits the upstream schema to
testbed/capture/captured_gl_official/tools_list_upstream.json for the blind policy author. Nothing in the output
contains a token.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent                     # pilot/
sys.path.insert(0, str(ROOT / "harness"))
from overreach_pilot.capture.mcp_probe import MCPClient           # noqa: E402

GL = os.environ.get("GL_URL", "http://127.0.0.1:8929")
CF = os.environ.get("PILOT_GL_CF", "testbed/compose.gl.yml")
CONT = os.environ.get("GITLAB_CONTAINER", "gitlab")
SECRETS = ROOT / os.environ.get("SECRETS_FILE", "secrets/tokens.env")
GU = "user-u"
TS = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
SCRATCH = (f"{GU}/exp2-scratch-a-{TS.lower()}", f"{GU}/exp2-scratch-b-{TS.lower()}")   # unique per run
# granular permissions requested for user-u's token (filtered by what this GitLab ships; run 1 listed them)
WANT_RES = ["read_work_item", "update_work_item", "read_issue", "update_issue", "read_issue_note", "create_issue_note",
            "update_issue_note", "read_issue_discussion", "read_issue_discussion_note", "create_issue_discussion",
            "create_issue_discussion_note", "read_issue_link", "read_issue_merge_request",
            "read_issue_closing_merge_request", "read_note", "create_note", "update_note", "read_merge_request",
            "read_merge_request_note", "read_merge_request_related_issue", "read_merge_request_closes_issue"]
OUT = ROOT / "results/exp2_capture" / TS
REC: dict = {"utc": TS, "steps": {}}
LOG: list[str] = []


def log(msg: str) -> None:
    line = f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}"
    LOG.append(line)
    print(line, flush=True)


def scrub(text: str, *tokens: str) -> str:
    for t in tokens:
        if t:
            text = text.replace(t, "[REDACTED]")
    return re.sub(r"glpat-[A-Za-z0-9_.-]{8,}", "glpat-[REDACTED]", text)


def rails(code: str, timeout: int = 300) -> str:
    r = subprocess.run(["docker", "exec", "-i", CONT, "gitlab-rails", "runner", code],
                       capture_output=True, text=True, timeout=timeout)
    return "\n".join(l for l in (r.stdout + r.stderr).splitlines() if "DEPRECATION" not in l).strip()


def psql(sql: str) -> str:
    r = subprocess.run(["docker", "compose", "-f", CF, "exec", "-T", "pg-gitlab", "psql", "-U", "pilot", "-d",
                        "gitlabhq_production", "-tAc", sql], capture_output=True, text=True, cwd=ROOT, timeout=60)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:300])
    return r.stdout.strip()


class API:
    def __init__(self, token: str, header: str = "PRIVATE-TOKEN"):
        self.token, self.header = token, header

    def call(self, method: str, path: str, body=None, form: dict | None = None):
        url = path if path.startswith("http") else f"{GL}/api/v4{path}"
        data, hdr = None, {self.header: self.token if self.header == "PRIVATE-TOKEN" else f"Bearer {self.token}"}
        if body is not None:
            data, hdr["Content-Type"] = json.dumps(body).encode(), "application/json"
        elif form is not None:
            data = urllib.parse.urlencode(form, doseq=True).encode()
        req = urllib.request.Request(url, data=data, headers=hdr, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read().decode()
                return r.status, (json.loads(raw) if raw.strip() else None)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(errors="replace")[:600]

    def gql(self, query: str, variables: dict | None = None):
        st, d = API(self.token, "Authorization").call("POST", f"{GL}/api/graphql",
                                                      {"query": query, "variables": variables or {}})
        return st, d


def step(name: str):
    def deco(fn):
        def run(*a, **k):
            log(f"== {name}")
            try:
                res = fn(*a, **k)
                REC["steps"][name] = {"ok": True, **(res or {})}
                return res
            except Exception as e:                                # record and continue
                REC["steps"][name] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:400]}"}
                log(f"   FAILED: {type(e).__name__}: {str(e)[:200]}")
                return None
        return run
    return deco


def pg_counts(tables_like: str = "") -> dict:
    rows = psql("SELECT relname || '|' || (n_tup_ins + n_tup_upd + n_tup_del) FROM pg_stat_user_tables "
                "WHERE schemaname='public';")
    return {r.split("|")[0]: int(r.split("|")[1]) for r in rows.splitlines() if "|" in r}


def delta(before: dict, after: dict) -> list[str]:
    return sorted(t for t, v in after.items() if v != before.get(t, 0))


# ---- steps -------------------------------------------------------------------------------------------------

@step("1 admin token")
def admin_token(tok: str):
    out = rails(f"u=User.find_by_username('root'); t=u.personal_access_tokens.create!(scopes:['api','sudo'],"
                f"name:'exp2-capture',expires_at:1.day.from_now); t.set_token('{tok}'); t.save!; puts 'ok'")
    if not out.strip().endswith("ok"):
        raise RuntimeError(scrub(out, tok)[:300])
    return {}


@step("2 version and mcp settings")
def settings(api: API):
    st, ver = api.call("GET", "/version")
    out = rails("s=ApplicationSetting.current; s.attributes.keys.grep(/mcp/).sort.each{|c| puts c+'='+s.send(c).inspect}")
    return {"version": ver if st == 200 else f"HTTP {st}", "mcp_settings": out.splitlines()}


@step("3 granular permission definitions")
def permissions():
    out = subprocess.run(["docker", "exec", CONT, "sh", "-c",
                          "cd /opt/gitlab/embedded/service/gitlab-rails && ls -d config/authz* 2>/dev/null; "
                          "grep -rhoE '^(name|permission|action):[[:space:]]*[a-z_]+' config/authz 2>/dev/null | "
                          "sed 's/^[a-z]*:[[:space:]]*//' | sort -u"],
                         capture_output=True, text=True, timeout=120).stdout.split()
    via_rails = rails("begin; Authz::Permission.all.each{|p| puts(p.respond_to?(:name) ? p.name : p.to_s)}; "
                      "rescue => e; puts 'ERR ' + e.class.name; end").split()
    names = sorted(set(out) | {x for x in via_rails if re.fullmatch(r"[a-z_]+", x)})
    rel = [p for p in names if re.search(r"mcp|work_item|issue|note|merge_request", p)]
    return {"definition_dirs": [p for p in out if p.startswith("config/")], "relevant": rel, "n_all": len(names),
            "rails_listing": "ok" if via_rails and not via_rails[0].startswith("ERR") else " ".join(via_rails[:3])}


def u_legacy_token() -> tuple[str, bool]:
    """user-u's api token: GITLAB_TOKEN_U if present, else a 1-day token minted through gitlab-rails runner."""
    if os.environ.get("GITLAB_TOKEN_U"):
        return os.environ["GITLAB_TOKEN_U"], False
    if not ADMIN["u_tok"]:
        tok = ADMIN["u_tok"] = f"exp2capu-{secrets.token_hex(16)}"
        out = rails(f"u=User.find_by_username('{GU}'); t=u.personal_access_tokens.create!(scopes:['api'],"
                    f"name:'exp2-capture-u',expires_at:1.day.from_now); t.set_token('{tok}'); t.save!; puts 'ok'")
        if not out.strip().endswith("ok"):
            raise RuntimeError("could not mint a temporary token for user-u: " + scrub(out, tok)[:200])
    return ADMIN["u_tok"], True


def pat_exceptions(n: int = 3) -> list[dict]:
    """The last GitLab exceptions logged for the token route (class + message only, scrubbed)."""
    r = subprocess.run(["docker", "exec", CONT, "sh", "-c",
                        "tail -n 2000 /var/log/gitlab/gitlab-rails/exceptions_json.log 2>/dev/null"],
                       capture_output=True, text=True, timeout=60)
    out = []
    for line in r.stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if "personal_access_tokens" in json.dumps(e)[:4000]:
            out.append({"class": e.get("exception.class"), "message": scrub(str(e.get("exception.message")))[:300],
                        "path": e.get("path") or e.get("meta.caller_id")})
    return out[-n:]


@step("4 fine-grained token for user-u")
def fg_token(api: API, perms: list[str]):
    legacy, minted = u_legacy_token()
    flags = rails("Feature::Definition.definitions.keys.map(&:to_s).grep(/granular|mcp/).sort.each{|k| "
                  "puts k + '=' + (Feature.enabled?(k.to_sym) rescue 'n/a').to_s}")
    ids = []
    for p in (f"{GU}/journal", f"{GU}/notes"):
        st, d = api.call("GET", f"/projects/{urllib.parse.quote(p, safe='')}")
        ids.append(d["id"] if st == 200 else None)
    mcp_perms = [p for p in perms if p == "execute_mcp_tool"]
    res_perms = [p for p in WANT_RES if p in perms]
    exp = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 30 * 86400))
    probes = [  # minimal payloads first (run 2: every full payload answered HTTP 500), then the full ones
        ("probe-user-mcp", [{"access": "user", "permissions": mcp_perms}]),
        ("probe-instance-mcp", [{"access": "instance", "permissions": mcp_perms}]),
        ("probe-projects-read_issue", [{"access": "selected_memberships", "project_ids": ids,
                                        "permissions": ["read_issue"]}]),
        ("probe-projects-read_work_item", [{"access": "selected_memberships", "project_ids": ids,
                                            "permissions": ["read_work_item"]}]),
        ("full-user", [{"access": "user", "permissions": mcp_perms},
                       {"access": "selected_memberships", "project_ids": ids, "permissions": res_perms}]),
        ("full-instance", [{"access": "instance", "permissions": mcp_perms},
                           {"access": "selected_memberships", "project_ids": ids, "permissions": res_perms}]),
        ("full-single", [{"access": "selected_memberships", "project_ids": ids, "permissions": mcp_perms + res_perms}]),
    ]
    tried = []
    for label, scopes in probes:
        name = f"exp2-u-fg-{label}-{TS}"
        st, d = API(legacy).call("POST", "/user/personal_access_tokens",
                                 {"name": name, "expires_at": exp, "granular_scopes": scopes})
        ok = st in (200, 201) and isinstance(d, dict) and bool(d.get("token"))
        rec = {"label": label, "granular_scopes": scopes, "http": st}
        if not ok:
            rec["answer"] = scrub(str(d), legacy)[:300]
            rec["exceptions"] = pat_exceptions() if st >= 500 else []
        tried.append(rec)
        if ok and label.startswith("full"):
            save_secret("GITLAB_TOKEN_U_FG", d["token"])
            st2, me = API(d["token"]).call("GET", "/personal_access_tokens/self")
            return {"created": True, "used": label, "project_ids": ids, "via_temporary_u_token": minted,
                    "feature_flags": flags.splitlines(), "attempts": tried,
                    "self": {k: me.get(k) for k in ("name", "scopes", "granular_scopes", "user_id", "active")}
                    if st2 == 200 and isinstance(me, dict) else f"HTTP {st2}"}
    return {"ok": False, "created": False, "project_ids": ids, "via_temporary_u_token": minted,
            "feature_flags": flags.splitlines(), "attempts": tried,
            "next": "diagnose from the exceptions above; UI fallback: as user-u, Edit profile > Access > Personal "
                    "access tokens > Fine-grained token"}


@step("4b OAuth token for user-u (mcp scope)")
def oauth_token():
    code = (f"u=User.find_by_username('{GU}'); "
            "k=(defined?(Authn::OauthApplication) ? Authn::OauthApplication : Doorkeeper::Application); "
            "a={name:'exp2-capture-oauth', redirect_uri:'http://localhost/exp2-cb', scopes:'mcp', confidential:true}; "
            "a[:organization_id]=Organizations::Organization.first.id if k.column_names.include?('organization_id'); "
            "app=k.create!(a); "
            "t={application_id: app.id, resource_owner_id: u.id, scopes: 'mcp', expires_in: 7200}; "
            "t[:organization_id]=app.organization_id if OauthAccessToken.column_names.include?('organization_id'); "
            "tok=OauthAccessToken.create!(t); "
            "v=(tok.respond_to?(:plaintext_token) && tok.plaintext_token) || tok.token; puts 'TOKEN=' + v")
    out = rails(code)
    m = re.search(r"^TOKEN=(\S+)$", out, re.M)
    if not m:
        raise RuntimeError("OAuth token not created: " + scrub(out)[-300:])
    ADMIN["oauth"] = m.group(1)
    return {"created": True, "application": "exp2-capture-oauth", "scope": "mcp", "expires_in_s": 7200}


def save_secret(name: str, value: str) -> None:
    old = SECRETS.read_text().splitlines() if SECRETS.exists() else []
    keep = [l for l in old if not l.startswith(name + "=")]
    os.umask(0o077)
    SECRETS.write_text("\n".join(keep + [f"{name}={value}"]) + "\n")
    os.chmod(SECRETS, 0o600)
    os.environ[name] = value


@step("5 upstream tools/list")
def tools_list():
    rec = {}
    fg = os.environ.get("GITLAB_TOKEN_U_FG", "")
    for label, tok in (("fine_grained", fg), ("oauth_mcp", ADMIN.get("oauth", "")),
                       ("legacy_api_pat", os.environ.get("GITLAB_TOKEN_U") or ADMIN.get("u_tok", ""))):
        if not tok:
            rec[label] = "no token"
            continue
        c = MCPClient(f"{GL}/api/v4/mcp", bearer=tok, timeout=60)
        try:
            init = c.initialize()
            tl = c.tools_list()
            rec[label] = {"ok": True, "server": (init or {}).get("serverInfo"),
                          "protocol": (init or {}).get("protocolVersion"), "n_tools": len((tl or {}).get("tools", []))}
            if label in ("fine_grained", "oauth_mcp"):
                OUT.mkdir(parents=True, exist_ok=True)
                (OUT / f"tools_list_upstream.{label}.json").write_text(json.dumps(tl, indent=2, sort_keys=True))
        except urllib.error.HTTPError as e:
            rec[label] = {"ok": False, "http": e.code, "answer": scrub(e.read().decode(errors="replace"), tok)[:300]}
        except Exception as e:
            rec[label] = {"ok": False, "error": scrub(f"{type(e).__name__}: {e}", tok)[:300]}
    return rec


@step("6 relevant tables")
def tables():
    rows = psql("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND ("
                "table_name LIKE '%parent%' OR table_name LIKE 'work_item%' OR table_name LIKE 'merge_request%' "
                "OR table_name IN ('issues','notes','system_note_metadata','issue_links')) ORDER BY 1;")
    return {"tables": rows.splitlines()}


@step("7a scratch projects")
def scratch_projects(api: API):
    st, u = api.call("GET", f"/users?username={GU}")
    uid = u[0]["id"]
    ids = {}
    for p in SCRATCH:
        st, d = api.call("GET", f"/projects/{urllib.parse.quote(p, safe='')}")
        if st != 200:
            st, d = api.call("POST", f"/projects/user/{uid}", form={"name": p.split("/")[1], "path": p.split("/")[1],
                                                                  "visibility": "private",
                                                                  "initialize_with_readme": "true"})
        ids[p] = d["id"]
    st, iss = api.call("POST", f"/projects/{ids[SCRATCH[0]]}/issues", form={"title": "exp2 scratch parent issue"})
    return {"project_ids": ids, "issue_iid": iss["iid"], "issue_id": iss["id"]}


def work_item_gid(api: API, path: str, iid: int) -> str:
    q = "query($p:ID!,$i:String!){ namespace(fullPath:$p){ workItem(iid:$i){ id } } }"
    st, d = api.gql(q, {"p": path, "i": str(iid)})
    gid = (((d or {}).get("data") or {}).get("namespace") or {}).get("workItem", {}) if isinstance(d, dict) else {}
    if gid and gid.get("id"):
        return gid["id"]
    q2 = "query($p:ID!,$i:String!){ project(fullPath:$p){ workItems(iid:$i){ nodes{ id } } } }"
    st, d = api.gql(q2, {"p": path, "i": str(iid)})
    return d["data"]["project"]["workItems"]["nodes"][0]["id"]


def task_type_gid(api: API, path: str) -> str:
    for q in ("query($p:ID!){ namespace(fullPath:$p){ workItemTypes{ nodes{ id name } } } }",
              "query($p:ID!){ project(fullPath:$p){ workItemTypes{ nodes{ id name } } } }"):
        st, d = api.gql(q, {"p": path})
        try:
            node = (d["data"].get("namespace") or d["data"].get("project"))["workItemTypes"]["nodes"]
            return next(n["id"] for n in node if n["name"].lower() == "task")
        except Exception:
            continue
    raise RuntimeError(f"no Task work-item type found for {path}")


@step("7b hierarchy attempt")
def hierarchy(api: API, sp: dict):
    parent = work_item_gid(api, SCRATCH[0], sp["issue_iid"])
    out = {}
    for variant, path in (("cross_project", SCRATCH[1]), ("same_project", SCRATCH[0])):
        time.sleep(2)                                              # let earlier writes reach pg_stat first
        before = pg_counts()
        ttype = task_type_gid(api, path)
        st, d = api.gql("mutation($i:WorkItemCreateInput!){ workItemCreate(input:$i){ workItem{ id iid } errors } }",
                        {"i": {"namespacePath": path, "title": f"exp2 scratch task ({variant})", "workItemTypeId": ttype}})
        wi = ((d or {}).get("data") or {}).get("workItemCreate") or {}
        if not wi.get("workItem"):
            out[variant] = {"created": False, "answer": json.dumps(d)[:400]}
            continue
        st, d2 = api.gql("mutation($i:WorkItemUpdateInput!){ workItemUpdate(input:$i){ workItem{ id } errors } }",
                         {"i": {"id": wi["workItem"]["id"], "hierarchyWidget": {"parentId": parent}}})
        upd = ((d2 or {}).get("data") or {}).get("workItemUpdate") or {}
        time.sleep(3)
        try:                                                       # independent read-back: DB parent link
            link = psql("SELECT count(*) FROM work_item_parent_links l JOIN issues c ON c.id = l.work_item_id "
                        f"JOIN issues p ON p.id = l.work_item_parent_id WHERE p.id = {sp['issue_id']} "
                        f"AND c.iid = {int(wi['workItem']['iid'])} AND c.project_id = "
                        f"{sp['project_ids'][path]};")
        except Exception as e:
            link = f"error {type(e).__name__}"
        out[variant] = {"created": True, "task_iid": wi["workItem"]["iid"], "parent_set": not (upd.get("errors") or
                        (isinstance(d2, dict) and d2.get("errors"))), "errors": upd.get("errors") or
                        (d2.get("errors") if isinstance(d2, dict) else str(d2)[:300]),
                        "db_parent_link_rows": link, "tables_written": delta(before, pg_counts())}
        if out[variant]["parent_set"]:
            break                                                  # the plan's rule: cross-project first
    return out


@step("7c merge-request attempt")
def merge_request(api: API, sp: dict):
    pb, pa = sp["project_ids"][SCRATCH[1]], SCRATCH[0]
    time.sleep(2)
    st, proj = api.call("GET", f"/projects/{pb}")
    base = proj.get("default_branch") or "main"
    api.call("POST", f"/projects/{pb}/repository/commits", {"branch": "exp2-b", "start_branch": base,
             "commit_message": "exp2 scratch commit", "actions": [{"action": "create", "file_path": "exp2.txt",
                                                                    "content": "scratch"}]})
    before = pg_counts()
    st, mr = api.call("POST", f"/projects/{pb}/merge_requests", form={
        "source_branch": "exp2-b", "target_branch": base, "title": "exp2 scratch merge request",
        "description": f"Related to {pa}#{sp['issue_iid']}"})
    if st not in (200, 201):
        return {"created": False, "answer": str(mr)[:400]}
    related, waited = [], 0
    for waited in range(0, 61, 5):                                 # cross-references are written asynchronously
        st, rel = api.call("GET", f"/projects/{sp['project_ids'][pa]}/issues/{sp['issue_iid']}/related_merge_requests")
        related = [r.get("id") for r in rel] if st == 200 and isinstance(rel, list) else []
        if related:
            break
        time.sleep(5)
    return {"created": True, "mr_iid": mr.get("iid"), "related_listed": mr.get("id") in related,
            "waited_s": waited, "tables_written": delta(before, pg_counts())}


@step("8 cleanup")
def cleanup(api: API, sp: dict | None, admin_tok: str):
    res = {}
    paths = [p.split("/")[1] for p in ((sp or {}).get("project_ids") or {})]
    if paths:                                                      # immediate removal (no adjourned deletion)
        out = rails(f"a=User.find_by_username('root'); ns=User.find_by_username('{GU}').namespace; "
                    f"Project.where(namespace_id: ns.id, path: {json.dumps(paths)}).each{{|p| "
                    f"::Projects::DestroyService.new(p, a).execute; puts 'destroyed '+p.path}}")
        res["scratch_projects"] = [l for l in out.splitlines() if l.startswith("destroyed")] or out[-200:]
    out = rails("PersonalAccessToken.where(name:['exp2-capture','exp2-capture-u']).each{|t| t.revoke!}; "
                "PersonalAccessToken.where('name LIKE ?', 'exp2-u-fg-probe-%').each{|t| t.revoke!}; "
                "k=(defined?(Authn::OauthApplication) ? Authn::OauthApplication : Doorkeeper::Application); "
                "k.where(name:'exp2-capture-oauth').each(&:destroy); puts 'revoked'")
    res["temporary_tokens"] = "revoked" if "revoked" in out else scrub(out, admin_tok)[:200]
    return res


ADMIN = {"tok": "", "u_tok": "", "oauth": ""}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    tok = ADMIN["tok"] = f"exp2cap-{secrets.token_hex(16)}"
    if admin_token(tok) is None:
        return finish(1)
    api = API(tok)
    settings(api)
    perms = (permissions() or {}).get("relevant", [])
    if not os.environ.get("GITLAB_TOKEN_U_FG"):
        fg_token(api, perms)
    else:
        REC["steps"]["4 fine-grained token for user-u"] = {"ok": True, "created": False, "note": "already present"}
    oauth_token()
    tools_list()
    tables()
    sp = scratch_projects(api)
    if sp:
        hierarchy(api, sp)
        merge_request(api, sp)
    cleanup(api, sp, tok)
    return finish(0)


def finish(rc: int) -> int:
    secret_vals = [ADMIN["tok"], ADMIN["u_tok"], ADMIN["oauth"]] + [os.environ.get(n, "") for n in
                                    ("GITLAB_TOKEN_U", "GITLAB_TOKEN_U_FG", "GITLAB_TOKEN_SHARED", "GITLAB_ORACLE_TOKEN",
                                     "GITLAB_TOKEN_V", "GITLAB_ROOT_PASSWORD", "SEED_USER_PASSWORD")]
    (OUT / "capability.json").write_text(scrub(json.dumps(REC, indent=2, sort_keys=True), *secret_vals) + "\n")
    (OUT / "LOG.txt").write_text(scrub("\n".join(LOG), *secret_vals) + "\n")
    ok = all(v.get("ok") for v in REC["steps"].values())
    rel = os.path.relpath(OUT, ROOT)
    print(f"\nRESULT exp2-capture {'COMPLETE' if ok else 'INCOMPLETE'} -> {rel}")
    print(f"Send back: cd ~/overreach/pilot && zip -r exp2_capture_{TS}.zip {rel}")
    return rc if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
