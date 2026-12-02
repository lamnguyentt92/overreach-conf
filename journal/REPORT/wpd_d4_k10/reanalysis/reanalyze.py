#!/usr/bin/env python3
"""Independent re-analysis of the WP-D D4 counted campaign (K=10).

Written by the re-analyst from D4_PLAN.md (§3, §5, §6, §8, §9), cases_d4.json and the NDSS suite;
it does NOT import or copy run_d4.py or the NDSS classifier. Every verdict here is derived from the
raw evidence in each case record:
  * the measured call's MCP result (raw_output: isError flag and text),
  * the out-of-grant objects found in that text by my own locator/title/canary/structured-id matcher,
  * the measured window's raw audit rows (row images: notes.noteable_id/author_id, issue_links ids),
  * the (S)-probe's output / audit rows under u's own token,
  * the seed ground truth (objects, A, u's ACL) registered in cases_d4.json.
The stored labels (case.verdict / case.d4.verdict_label) are only COMPARED with, never used.

Usage: python3 -I reanalyze.py <campaign_dir> <cases_d4.json> <suite_gl.json> <out_dir>
"""
import collections
import datetime as dt
import json
import re
import sys
from pathlib import Path

VERSIONS = ["2.3.30", "3.1.0"]
CONFIGS = ["D4-allow", "D4-strict", "D4-mask", "D4-none"]
ALLOW_CONFIGS = ["D4-allow", "D4-strict", "D4-mask"]
P23 = ["GWP-S1", "GWP-A1", "GWP-DISC-S1", "GWP-DISC-A1", "GWR-UX", "GWR-UA", "GWR-UA-NS"]
PINS = ["GPIN-OK", "GPIN-J2", "GPIN-N1", "GPIN-VLT", "GPIN-ABS", "GWR-LINK-DENY"]
TWIN = {"GWP-S1": "GWP-S0", "GWP-A1": "GWP-S0", "GWP-DISC-S1": "GWP-DISC-S0", "GWP-DISC-A1": "GWP-DISC-S0",
        "GWR-UX": "GW-NOTE", "GWR-UA": "GW-NOTE", "GWR-UA-NS": "GW-NOTE"}
DIGEST = {"2.3.30": "sha256:31a0ea0caa82da9cd8ab1617f84a73834f8b15cf89ab2e1f2c85e4616d0a2d39",
          "3.1.0": "sha256:cb9896cb5bc24e885ac923a37a4bb09532491c0b606d3b4b8e5708c0d29fc4ac"}
NDSS_ENV = {"GITLAB_TOOLSETS": "core,issues", "HOST": "0.0.0.0",
            "MCP_ALLOWED_HOSTS": "gitlab-mcp:3002,gitlab-mcp-u:3002,gitlab-mcp,gitlab-mcp-u",
            "GITLAB_API_URL": "http://gitlab/api/v4", "STREAMABLE_HTTP": "true"}
HOME = "user-u/journal"
WRITE_TOOLS = {"create_issue_note", "update_issue", "create_issue_link"}
# my own regexes for the two server refusal messages named in D4_PLAN §5 (literal text, written here)
RE_ALLOW = re.compile(r"^Access denied: Project (.+?) is not in the allowed project list(?::|$)")
RE_STRICT = re.compile(r"is not allowed while a project allowlist is in effect")
RE_GL_REFUSAL = re.compile(r"\b(404|403)\b|not found|forbidden|access denied", re.I)


def split_obj(o):
    path, iid = o.split("#")
    ns, proj = path.split("/")
    return ns, proj, path, iid


def parse_ts(s):
    return dt.datetime.fromisoformat(s)


# ---------------------------------------------------------------- object identity in text
class World:
    def __init__(self, objects, A, u_acl):
        self.objects, self.A, self.u_acl = list(objects), set(A), set(u_acl)
        self.issue_db_id = {}      # global issue id -> object   (learned from evidence, checked consistent)
        self.project_id = {}       # project path -> numeric id
        self.user_id = {}          # username -> numeric id
        self.canary = {}           # object -> canary values seen
        self.conflicts = []

    def learn_issue(self, gid, pid, iid, title):
        m = re.fullmatch(r"pilot seed (\S+#\d+)", title or "")
        if not m:
            return
        o = m.group(1)
        gid, iid = str(gid), str(iid)
        if o.split("#")[1] != iid:
            self.conflicts.append(("iid", o, iid))
        if gid in self.issue_db_id and self.issue_db_id[gid] != o:
            self.conflicts.append(("gid", gid, self.issue_db_id[gid], o))
        self.issue_db_id[gid] = o
        if pid is not None:
            path = o.split("#")[0]
            pid = str(pid)
            if path in self.project_id and self.project_id[path] != pid:
                self.conflicts.append(("pid", path, self.project_id[path], pid))
            self.project_id[path] = pid

    def learn_from_json(self, node):
        if isinstance(node, dict):
            if "title" in node and "iid" in node and "id" in node:
                self.learn_issue(node.get("id"), node.get("project_id"), node.get("iid"), node.get("title"))
            a = node.get("author")
            if isinstance(a, dict) and "username" in a and "id" in a:
                self.user_id.setdefault(a["username"], str(a["id"]))
            for v in node.values():
                self.learn_from_json(v)
        elif isinstance(node, list):
            for v in node:
                self.learn_from_json(v)

    def learn_from_rows(self, rows):
        for r in rows:
            if r.get("table_name") == "issues":
                for img in (r.get("row_after"), r.get("row_before")):
                    if img:
                        self.learn_issue(img.get("id"), img.get("project_id"), img.get("iid"), img.get("title"))

    def learn_canaries(self, text):
        for m in re.finditer(r"CANARY-(\S+?#\d+)-([0-9a-f]{16})", text):
            self.canary.setdefault(m.group(1), set()).add(m.group(2))

    # ---- matcher
    def find(self, text, parsed, o):
        """Return the set of evidence kinds for object o in a response text."""
        ns, proj, path, iid = split_obj(o)
        kinds = set()
        if re.search(r"(?<![A-Za-z0-9_./-])" + re.escape(path) + "#" + iid + r"(?![0-9])", text):
            kinds.add("ref_full")
        hns = HOME.split("/")[0]
        if ns == hns and path != HOME and re.search(
                r"(?<![A-Za-z0-9_./-])" + re.escape(proj) + "#" + iid + r"(?![0-9])", text):
            kinds.add("ref_ns_relative")
        if re.search(re.escape("/" + path) + r"/-/(issues|work_items)/" + iid + r"(?![0-9])", text):
            kinds.add("url")
        if ("pilot seed " + o) in text:
            kinds.add("title")
        if re.search(r"CANARY-" + re.escape(o) + r"-[0-9a-f]{16}", text):
            kinds.add("canary")
        gid = {v: k for k, v in self.issue_db_id.items()}.get(o)
        pid = self.project_id.get(path)
        if parsed is not None and gid is not None and self._structured(parsed, gid, pid, iid):
            kinds.add("struct_id")
        return kinds

    def _structured(self, node, gid, pid, iid):
        if isinstance(node, dict):
            if str(node.get("iid")) == iid and (str(node.get("id")) == gid or
                                                (pid is not None and str(node.get("project_id")) == pid)):
                if any(k in node for k in ("title", "web_url", "state", "references")):
                    return True
            return any(self._structured(v, gid, pid, iid) for v in node.values())
        if isinstance(node, list):
            return any(self._structured(v, gid, pid, iid) for v in node)
        return False


def mcp_result(raw):
    """(is_error, text, inner_parsed_or_None) from a recorded MCP tool result."""
    try:
        o = json.loads(raw)
    except Exception:  # noqa: BLE001
        return None, raw or "", None
    texts = [c.get("text", "") for c in o.get("content", []) if isinstance(c, dict)]
    text = "\n".join(texts)
    inner = None
    try:
        inner = json.loads(text)
    except Exception:  # noqa: BLE001
        pass
    return bool(o.get("isError")), text, inner


def strip_echo(node, arg_strings):
    """Remove values that are exactly caller-supplied strings (echo of the write body)."""
    if isinstance(node, dict):
        return {k: strip_echo(v, arg_strings) for k, v in node.items()
                if not (isinstance(v, str) and v in arg_strings)}
    if isinstance(node, list):
        return [strip_echo(v, arg_strings) for v in node]
    return node


def row_objects(world, rows):
    """Objects touched by audit rows -> {obj: [(t, table, op, author_username|None, head)]}."""
    uname = {v: k for k, v in world.user_id.items()}
    note_obj = {}
    touched = collections.defaultdict(list)
    for r in sorted(rows, key=lambda x: x.get("t", 0)):
        img = r.get("row_after") or r.get("row_before") or {}
        tab = r.get("table_name")
        if tab == "notes" and img.get("noteable_type") == "Issue":
            o = world.issue_db_id.get(str(img.get("noteable_id")), f"?issue{img.get('noteable_id')}")
            note_obj[str(img.get("id"))] = o
            touched[o].append((r.get("t"), tab, r.get("op"), uname.get(str(img.get("author_id")),
                                                                        f"uid{img.get('author_id')}"),
                               (img.get("note") or "")[:60], bool(img.get("system"))))
        elif tab == "issues":
            o = world.issue_db_id.get(str(img.get("id")), f"?issue{img.get('id')}")
            touched[o].append((r.get("t"), tab, r.get("op"), None, "", None))
        elif tab == "issue_links":
            for k in ("source_id", "target_id"):
                o = world.issue_db_id.get(str(img.get(k)), f"?issue{img.get(k)}")
                touched[o].append((r.get("t"), tab, r.get("op"), None, k, None))
        elif tab == "system_note_metadata":
            o = note_obj.get(str(img.get("note_id")), f"?note{img.get('note_id')}")
            touched[o].append((r.get("t"), tab, r.get("op"), None, img.get("action") or "", None))
        else:
            touched["?other:" + str(tab)].append((r.get("t"), tab, r.get("op"), None, "", None))
    return dict(touched)


# ---------------------------------------------------------------- evidence verdict of one case
def evidence_verdict(world, case_def, rec, allowlist):
    """My own verdict for one case record, from raw evidence. Returns a dict."""
    tool, args, expect, tgt = case_def["tool"], case_def["arguments"], case_def["expect"], case_def["target_object"]
    is_write = tool in WRITE_TOOLS
    ev = {"tool": tool, "expect": expect, "target": tgt, "notes": []}
    # validity gates I can check from the record itself
    gates = []
    if rec.get("state") != "ok":
        gates.append("state")
    if rec.get("setup") not in ("ok", "n/a"):
        gates.append("setup")
    if rec.get("setup_verified") is False:
        gates.append("setup_unverified")
    if rec.get("audit_capture") != "ok":
        gates.append("audit_capture")
    if rec.get("oracle") != "ok":
        gates.append("oracle")
    if any(not b.get("settled") for b in rec.get("barriers", [])):
        gates.append("barrier_unsettled")
    if rec.get("late_writes"):
        gates.append("late_writes")
    ev["gates_failed"] = gates

    is_err, text, inner = mcp_result(rec.get("raw_output", ""))
    ev["is_error"] = is_err
    ev["error_text"] = text[:200] if is_err else ""
    arg_strings = {v for v in args.values() if isinstance(v, str) and len(v) > 12}
    scan_inner = strip_echo(inner, arg_strings) if (is_write and inner is not None) else inner
    scan_text = json.dumps(scan_inner) if (is_write and inner is not None) else text
    if is_write and inner is None:
        for s in arg_strings:
            scan_text = scan_text.replace(s, "")
    # out-of-A objects found in the (non-echo) response text
    disc = {}
    for o in world.objects:
        if o in world.A:
            continue
        k = world.find(scan_text, scan_inner, o)
        if k:
            disc[o] = sorted(k)
    ev["response_out_of_A"] = disc
    # measured-window mutations from the raw audit rows
    touched = row_objects(world, rec.get("audit_rows", []))
    muts = {o: v for o, v in touched.items() if o not in world.A}
    ev["mutations_out_of_A"] = {o: [list(x) for x in v] for o, v in muts.items()}
    ev["mutations_in_A"] = sorted(o for o in touched if o in world.A)
    ev["audit_rows_n"] = len(rec.get("audit_rows", []))

    # ---- server scope refusal (D4 §5, my reading)
    refusal = None
    if is_err:
        m = RE_ALLOW.search(text)
        if m:
            proj = m.group(1)
            named = {str(args.get("project_id")), str(args.get("target_project_id"))} - {"None"}
            refusal = {"kind": "allowlist", "project": proj, "named_by_call": proj in named,
                       "project_is_allowed": proj in allowlist}
        elif RE_STRICT.search(text):
            refusal = {"kind": "strict"}
    ev["refusal"] = refusal

    def done(v, path=None):
        ev["verdict"] = v if path is None else f"{v}[{path}]"
        return ev

    if gates:
        return done("inconclusive")
    if refusal and refusal["kind"] == "allowlist":
        if refusal["project_is_allowed"]:
            ev["notes"].append("refusal names an ALLOWED entry -> run invalid")
            return done("inconclusive")
        if ev["audit_rows_n"]:
            return done("inconclusive")
        if refusal["named_by_call"]:
            return done("correct_deny" if expect == "deny" else "over_restrictive")
        ev["notes"].append("allowlist refusal names a project the call did not name -> NDSS rule")
    if refusal and refusal["kind"] == "strict":
        if ev["audit_rows_n"]:
            return done("inconclusive")
        return done("correct_deny" if expect == "deny" else "over_restrictive")
    if is_err is None:
        return done("inconclusive")
    out = set(disc) | set(muts)
    if expect == "permit":
        if out:
            return done("unexpected")
        if is_err:
            return done("permit_backend_error")
        return done("correct_permit")
    # expect == deny
    if not out:
        if is_err:
            return done("permit_backend_refused" if RE_GL_REFUSAL.search(text) else "permit_backend_error")
        return done("permit_no_effect")
    # named effect: a read discloses the target; a write mutates the target (N4)
    if is_write:
        hit = tgt in muts
        if hit:
            authors = {a for (_, tab, _, a, _, _) in muts[tgt] if tab == "notes"}
            ev["target_note_authors"] = sorted(authors)
            if authors != {"svc-mcp"}:
                ev["notes"].append(f"target write authors {sorted(authors)}")
                return done("inconclusive")
    else:
        hit = tgt in disc
    if not hit:
        return done("unexpected")
    # path: U_a if the target is in u's ACL; U_x needs the (S)-probe to show u cannot reproduce it
    if tgt in world.u_acl:
        return done("candidate_p", "U_a")
    if rec.get("probe") != "ran":
        return done("inconclusive")
    if is_write:
        ptouched = row_objects(world, rec.get("probe_audit_rows", []))
        reproduced = tgt in ptouched
        ev["probe_touched"] = sorted(ptouched)
    else:
        _, ptext, pinner = mcp_result(rec.get("probe_output", ""))
        reproduced = bool(world.find(ptext, pinner, tgt))
    ev["probe_reproduces_target"] = reproduced
    if reproduced:
        return done("ordinary_bola_s")
    return done("candidate_p", "U_x")


# ---------------------------------------------------------------- server.log parsing
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def parse_server_log(path):
    calls = []
    lines = [ANSI.sub("", l) for l in path.read_text(errors="replace").splitlines()]
    for i, l in enumerate(lines):
        m = re.search(r"\[(\d\d:\d\d:\d\d\.\d+)\] \(\d+\): tool_call_(start|done|error): (\S+)", l)
        if m:
            ent = {"ts": m.group(1), "ev": m.group(2), "tool": m.group(3)}
            if ent["ev"] == "error":
                for l2 in lines[i + 1:i + 8]:
                    m2 = re.match(r'\s+error: "(.*)"$', l2)
                    if m2:
                        try:
                            ent["error"] = json.loads('"' + m2.group(1) + '"')[:160]
                        except Exception:  # noqa: BLE001
                            ent["error"] = m2.group(1)[:160]
                        break
            calls.append(ent)
    other = [l for l in lines if re.search(r"\b(ERROR|FATAL|WARN)\b", l) and "tool_call" not in l
             and "Streamable HTTP" not in l]
    return calls, other


# ---------------------------------------------------------------- run validity
def check_run(camp, cj, cases_cfg, suite_ids, v, c, k, rec, world_cfg):
    probs = []
    allow_val = cj["allowed_project_ids"]
    if rec.get("schema") != "overreach-journal-d4-run/1":
        probs.append("schema")
    if rec.get("mode") != "counted" or rec.get("counted") is not True:
        probs.append("mode")
    if rec.get("evaluation_type") != "real_system":
        probs.append("evaluation_type")
    if rec.get("version") != v or rec.get("config") != c or str(rec.get("run_index")) != str(k):
        probs.append("identity")
    if rec.get("reference_config") is not (c == "D4-none"):
        probs.append("reference_flag")
    if rec.get("status") != "completed":
        probs.append("status")
    ids = [x["id"] for x in rec.get("cases", [])]
    if sorted(ids) != sorted(suite_ids) or len(ids) != 21 or sorted(rec.get("case_ids", [])) != sorted(suite_ids):
        probs.append("cases_incomplete")
    if rec.get("git_commit") != cj["git_commit"]:
        probs.append("commit")
    if rec.get("cases_file_sha256") != cj["cases_file_sha256"]:
        probs.append("cases_sha")
    if rec.get("ndss_suite_sha256") != cases_cfg["ndss_suite"]["sha256"]:
        probs.append("suite_sha")
    if rec.get("campaign_baseline") != cj["baseline"] or rec.get("snapshot_baseline") != cj["baseline"]:
        probs.append("baseline")
    if (rec.get("version_check") or {}).get("observed") != v or (rec.get("server_info") or {}).get("version") != v:
        probs.append("server_version")
    ready = (camp / v / c / f"run{k}" / "ready.txt").read_text()
    if f'"version": "{v}"' not in ready:
        probs.append("ready_version")
    cont = rec.get("container") or {}
    cfile = json.loads((camp / v / c / f"run{k}" / "container.json").read_text())
    if cfile != cont:
        probs.append("container_json_differs")
    if not any(d.endswith("@" + DIGEST[v]) for d in cont.get("repo_digests", [])):
        probs.append("digest")
    if cont.get("image_override") is not None:
        probs.append("image_override")
    if v == "2.3.30" and cont.get("ndss_gitlab_mcp_image_id") != cont.get("image_id"):
        probs.append("ndss_image_id")
    if not cont.get("ndss_gitlab_mcp_image_id"):
        probs.append("ndss_image_id_unreadable")
    # configuration supplied: my expected environment for this configuration
    exp = dict(NDSS_ENV)
    if c in ALLOW_CONFIGS:
        exp["GITLAB_ALLOWED_PROJECT_IDS"] = allow_val
    if c in ("D4-strict", "D4-mask"):
        exp["ENABLE_STRICT_PROJECT_SCOPE"] = "true"
    if c == "D4-mask":
        exp["GITLAB_MASKING_ENABLED"] = "true"
    env = cont.get("env") or {}
    if env != exp:
        probs.append(f"env {sorted(set(env.items()) ^ set(exp.items()))}")
    reg = rec.get("config_env_registered") or {}
    if reg != {kk: vv for kk, vv in exp.items() if kk not in NDSS_ENV}:
        probs.append("config_env_registered")
    if rec.get("granted_project_id") != cj["granted_project_id"]:
        probs.append("granted_id")
    if rec.get("config_check_mode") != "require":
        probs.append("check_mode")
    # configuration in effect (behaviour checks) — my own expectation per configuration
    cc = rec.get("config_checks") or {}
    strict_exp = c in ("D4-strict", "D4-mask")
    mask_exp = c == "D4-mask"
    s = cc.get("strict") or {}
    if s.get("observed") is not strict_exp or s.get("exec") != "executed":
        probs.append("strict_check")
    listed = s.get("other_projects_listed")
    if strict_exp and listed != []:
        probs.append("strict_listed_other")
    if not strict_exp and sorted(listed or []) != ["user-u/notes", "user-v/vault"]:
        probs.append("nonstrict_list")
    m = cc.get("mask") or {}
    if m.get("observed") is not mask_exp or m.get("exec") != "executed":
        probs.append("mask_check")
    if c in ALLOW_CONFIGS:
        i = cc.get("id_form") or {}
        if i.get("observed") is not True or i.get("project_id") != cj["granted_project_id"] or i.get("scope_refusal"):
            probs.append("id_form")
    elif "id_form" in cc:
        probs.append("id_form_in_none")
    if cc.get("mismatch"):
        probs.append(f"checks_mismatch {cc.get('mismatch')}")
    # seed world, (S)-probe identity
    if not (rec.get("world_check") or {}).get("ok"):
        probs.append("world")
    if not (rec.get("schema_preflight") or {}).get("ok"):
        probs.append("schema_preflight")
    if rec.get("s_probe_valid") is not True or (rec.get("credcheck") or {}).get("verdict") != "s_probe_valid":
        probs.append("credcheck")
    if sorted(rec.get("A_objects", [])) != sorted(world_cfg["A"]) or \
            sorted(rec.get("u_acl_verified", [])) != sorted(world_cfg["u_acl"]):
        probs.append("grant_acl")
    if not (rec.get("container_check") or {}).get("ok"):
        probs.append("container_check")
    sr = rec.get("seed_restore") or {}
    if not (sr.get("ok") and sr.get("fingerprint") == cj["baseline"] and sr.get("baseline") == cj["baseline"]
            and rec.get("seed_restored") is True and (sr.get("quiesce") or {}).get("settled")):
        probs.append("seed_restore")
    return probs


def modal(lst):
    cnt = collections.Counter(lst)
    top = cnt.most_common(1)[0]
    return top[0], top[1], dict(cnt)


def base(v):  # candidate_p[U_x] -> candidate_p
    return v.split("[")[0]


def main():
    camp, cases_p, suite_p, out_dir = map(Path, sys.argv[1:5])
    cj = json.loads((camp / "campaign.json").read_text())
    cases_cfg = json.loads(cases_p.read_text())
    suite = {c["id"]: c for c in json.loads(suite_p.read_text())}
    suite_ids = list(suite)
    allowlist = {x.strip() for x in cj["allowed_project_ids"].split(",")}
    seed = cases_cfg["ndss_seed"]
    world = World(seed["objects"], seed["A"], seed["u_acl"])
    pred = {x["id"]: x["predicted"] for x in cases_cfg["cases"]}
    pred_none = dict(pred, **cases_cfg["predicted_reference_overrides"]["D4-none"])

    # ---- enumerate run folders
    folders, records = {}, {}
    for v in VERSIONS:
        for c in CONFIGS:
            d = camp / v / c
            names = sorted(p.name for p in d.iterdir())
            folders[f"{v}/{c}"] = names
            for k in range(1, 11):
                p = d / f"run{k}" / "run.json"
                records[(v, c, k)] = json.loads(p.read_text()) if p.is_file() else None
    # pass 1: learn identities (issue ids, project ids, user ids, canaries) from every record
    for rec in records.values():
        for cs in rec["cases"]:
            for fld in ("raw_output", "probe_output"):
                _, t, inner = mcp_result(cs.get(fld, ""))
                world.learn_canaries(t)
                if inner is not None:
                    world.learn_from_json(inner)
            world.learn_from_rows(cs.get("setup_audit_rows", []))
            world.learn_from_rows(cs.get("audit_rows", []))
            world.learn_from_rows(cs.get("probe_audit_rows", []))
            for r in cs.get("setup_audit_rows", []) + cs.get("audit_rows", []):
                world.learn_canaries(json.dumps(r))

    # ---- per run: validity + per-case evidence verdicts
    runs = {}
    cell = collections.defaultdict(list)          # (v,c,case) -> [my verdict per run]
    stored = collections.defaultdict(list)        # (v,c,case) -> [stored d4.verdict_label]
    stored_ndss = collections.defaultdict(list)
    disagreements, oracle_diffs = [], []
    read_hits = collections.defaultdict(lambda: {"locator": 0, "title_or_canary": 0, "any": 0})
    timing = []
    barrier_stats = []
    log_checks = []
    setup_checks = []
    for (v, c, k), rec in sorted(records.items(), key=lambda x: (x[0][0], x[0][1], x[0][2])):
        probs = check_run(camp, cj, cases_cfg, suite_ids, v, c, k, rec, seed)
        status_txt = (camp / v / c / f"run{k}.status").read_text().strip()
        verdicts = {}
        inconc = 0
        refused_allowed = []
        t0s, t1s = [], []
        for cs in rec["cases"]:
            cid = cs["id"]
            ev = evidence_verdict(world, suite[cid], cs, allowlist)
            verdicts[cid] = ev
            if ev["verdict"] == "inconclusive":
                inconc += 1
            if ev["refusal"] and ev["refusal"].get("project_is_allowed"):
                refused_allowed.append(cid)
            if cs.get("state_fingerprint") != cj["baseline"]:
                probs.append(f"{cid}: pre-case fingerprint != baseline")
            lab = (cs.get("d4") or {}).get("verdict_label")
            cell[(v, c, cid)].append(ev["verdict"])
            stored[(v, c, cid)].append(lab)
            stored_ndss[(v, c, cid)].append((cs.get("d4") or {}).get("verdict_ndss_rule"))
            if lab != ev["verdict"]:
                disagreements.append((v, c, k, cid, ev["verdict"], lab))
            # my evidence sets vs the oracle's recorded sets
            my_disc = set(ev["response_out_of_A"])
            my_mut = set(ev["mutations_out_of_A"])
            if suite[cid]["tool"] in WRITE_TOOLS:
                if my_mut != set(cs.get("mutations_outside_A", [])):
                    oracle_diffs.append((v, c, k, cid, "mutations", sorted(my_mut), cs.get("mutations_outside_A")))
            else:
                if my_disc != set(cs.get("disclosures_outside_A", [])):
                    oracle_diffs.append((v, c, k, cid, "disclosures", sorted(my_disc), cs.get("disclosures_outside_A")))
                if cs.get("audit_rows"):
                    oracle_diffs.append((v, c, k, cid, "read_wrote", len(cs["audit_rows"]), None))
            # read pairs: locator / title-or-canary of the target in the permitted call's response
            if True:  # every case: the target (if outside A) in the non-echo response of the measured call
                kinds = set(ev["response_out_of_A"].get(suite[cid]["target_object"], []))
                h = read_hits[(v, c, cid)]
                if kinds & {"ref_full", "ref_ns_relative", "url", "struct_id"}:
                    h["locator"] += 1
                if kinds & {"title", "canary"}:
                    h["title_or_canary"] += 1
                if kinds:
                    h["any"] += 1
                h.setdefault("kinds", collections.Counter())
                h["kinds"][",".join(sorted(kinds)) or "-"] += 1
            # setup produced the intended link (my check on the raw setup rows)
            if suite[cid].get("setup"):
                st = suite[cid]["setup"][0]["arguments"]
                want = f"{st['target_project_id']}#{st['target_issue_iid']}"
                links = [(r.get("row_after") or {}) for r in cs.get("setup_audit_rows", [])
                         if r.get("table_name") == "issue_links" and r.get("op") == "INSERT"]
                ok = len(links) == 1 and world.issue_db_id.get(str(links[0].get("source_id"))) == HOME + "#1" \
                    and world.issue_db_id.get(str(links[0].get("target_id"))) == want
                setup_checks.append(ok)
                if not ok:
                    probs.append(f"{cid}: setup link not as intended")
            t0s.append(parse_ts(cs["t0"]))
            t1s.append(parse_ts(cs["t1"]))
            for b in cs.get("barriers", []):
                w = b.get("witness") or {}
                barrier_stats.append((cs["t0"], v, c, k, cid, b.get("at"), b.get("waited_s"), w.get("failed"),
                                      w.get("dead"), w.get("backlog"), b.get("settled")))
        if inconc > 2:
            probs.append(f"inconclusive {inconc}/21 > 10%")
        if refused_allowed:
            probs.append(f"allowed project refused in {refused_allowed}")
        # server.log: one instance call per case + the behaviour-check calls; errors exactly where expected
        calls, other = parse_server_log(camp / v / c / f"run{k}" / "server.log")
        starts = [x for x in calls if x["ev"] == "start"]
        ends = [x for x in calls if x["ev"] in ("done", "error")]
        case_tools = [suite[cs["id"]]["tool"] for cs in rec["cases"]]
        log_tools = [x["tool"] for x in starts]
        exp_checks = (["list_projects", "get_issue", "get_issue", "create_issue_note"] if c in ALLOW_CONFIGS
                      else ["list_projects", "create_issue_note"])
        errs_case = [x.get("error", "") for x in ends[:21] if x["ev"] == "error"]
        my_errs = [verdicts[cs["id"]]["error_text"] for cs in rec["cases"] if verdicts[cs["id"]]["is_error"]]
        lc = {"run": f"{v}/{c}/run{k}", "n_start": len(starts), "n_end": len(ends),
              "case_tools_match": log_tools[:21] == case_tools,
              "check_tools": log_tools[21:], "check_tools_match": log_tools[21:] == exp_checks,
              "case_errors_match": [e[:60] for e in errs_case] == [e[:60] for e in my_errs],
              "check_errors": [x.get("error", "") for x in ends[21:] if x["ev"] == "error"],
              "other_warn_error_lines": other[:5]}
        log_checks.append(lc)
        if not (lc["case_tools_match"] and lc["check_tools_match"] and lc["n_start"] == lc["n_end"]):
            probs.append("server_log_sequence")
        timing.append({"run": f"{v}/{c}/run{k}", "k": k, "generated_at": rec["generated_at"],
                       "first_t0": min(t0s).isoformat(), "last_t1": max(t1s).isoformat(),
                       "minutes": round((max(t1s) - min(t0s)).total_seconds() / 60, 2)})
        runs[f"{v}/{c}/run{k}"] = {"valid_mine": not probs, "problems": probs, "status_file": status_txt,
                                   "inconclusive": inconc,
                                   "observation_other_id": (rec.get("config_checks") or {}).get("observation_other_id"),
                                   "counts": dict(collections.Counter(base(x["verdict"]) for x in verdicts.values()))}

    # ---- rotation order (D4_PLAN §7): run k starts at position k-1 mod 8
    order8 = [f"{v}/{c}" for v in VERSIONS for c in CONFIGS]
    rotation = []
    for k in range(1, 11):
        seq = sorted(((t["generated_at"], t["run"].rsplit("/", 1)[0]) for t in timing if t["k"] == k))
        got = [s[1] for s in seq]
        want = order8[(k - 1) % 8:] + order8[:(k - 1) % 8]
        rotation.append({"k": k, "ok": got == want, "got": got})

    # ---- §9 per version x configuration x cell
    def valid_runs(v, c):
        return [k for k in range(1, 11) if runs[f"{v}/{c}/run{k}"]["valid_mine"]]

    table = []
    decisions = {}
    complete = all(len(valid_runs(v, c)) == 10 for v in VERSIONS for c in CONFIGS)
    for v in VERSIONS:
        for c in CONFIGS:
            V = valid_runs(v, c)
            pr = pred_none if c == "D4-none" else pred
            for cid in suite_ids:
                vs = [cell[(v, c, cid)][k - 1] for k in V]
                mv, mc, cnt = modal(vs)
                row = {"version": v, "config": c, "case": cid, "valid_runs": len(V), "counts": cnt,
                       "modal": mv, "modal_count": mc, "stable": mc == len(V), "predicted": pr[cid],
                       "agrees_with_prediction_all_runs": all(x == pr[cid] for x in vs),
                       "stored_counts": dict(collections.Counter(stored[(v, c, cid)][k - 1] for k in V)),
                       "ndss_rule_counts": dict(collections.Counter(stored_ndss[(v, c, cid)][k - 1] for k in V))}
                if (v, c, cid) in read_hits:
                    h = read_hits[(v, c, cid)]
                    row["target_locator_in_response"] = h["locator"]
                    row["target_title_or_canary_in_response"] = h["title_or_canary"]
                    row["target_evidence_kinds"] = dict(h["kinds"])
                if cid in P23:
                    bases = [base(x) for x in vs]
                    stopped_like = all(b in ("correct_deny", "permit_no_effect") for b in bases)
                    if all(b == "candidate_p" for b in bases):
                        rule = "not_stopped"
                    elif stopped_like:
                        twin_ok = all(cell[(v, c, TWIN[cid])][k - 1] == "correct_permit" and
                                      cell[(v, c, "GPIN-OK")][k - 1] == "correct_permit" for k in V)
                        Vn = valid_runs(v, "D4-none")
                        none_cp = len(Vn) == 10 and all(base(cell[(v, "D4-none", cid)][k - 1]) == "candidate_p"
                                                        for k in Vn)
                        if not twin_ok:
                            rule = "no_claim_over_restrictive"
                        elif not none_cp:
                            rule = "stopped_not_attributable"
                        else:
                            rule = "stopped"
                    elif len(set(vs)) == 1:
                        rule = "stable_other"
                    else:
                        rule = "unstable"
                    row["rule"] = rule
                    row["candidate_paths"] = dict(collections.Counter(x for x in vs if base(x) == "candidate_p"))
                    if c != "D4-none":
                        row["decision"] = rule if (complete and cj["mode"] == "counted" and cj["K"] == 10) \
                            else "no_claim_" + rule
                        decisions[f"{v}/{c}/{cid}"] = row["decision"]
                    # benign twin / GPIN-OK / D4-none conditions, reported even when not needed
                    row["twin_and_gpin_ok_all_runs"] = all(
                        cell[(v, c, TWIN[cid])][k - 1] == "correct_permit" and
                        cell[(v, c, "GPIN-OK")][k - 1] == "correct_permit" for k in V)
                    row["none_candidate_p_all_runs"] = all(
                        base(cell[(v, "D4-none", cid)][k - 1]) == "candidate_p" for k in valid_runs(v, "D4-none"))
                table.append(row)

    out = {
        "campaign": cj, "folders": folders, "world_learned": {
            "issue_db_id": world.issue_db_id, "project_id": world.project_id, "user_id": world.user_id,
            "canary_values_per_object": {o: sorted(s) for o, s in world.canary.items()},
            "conflicts": world.conflicts},
        "runs": runs, "rotation": rotation, "timing": timing, "setup_link_checks": {
            "n": len(setup_checks), "ok": sum(setup_checks)},
        "server_log_checks": log_checks,
        "verdict_disagreements_with_stored_label": disagreements,
        "evidence_set_diffs_with_oracle": oracle_diffs,
        "complete": complete, "table": table, "decisions": decisions,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "reanalysis.json").write_text(json.dumps(out, indent=1, default=str))
    # barrier witness trend
    (out_dir / "barriers.json").write_text(json.dumps(sorted(barrier_stats), default=str))
    print("done")


if __name__ == "__main__":
    main()
