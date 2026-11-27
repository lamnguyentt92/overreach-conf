"""policy_sim — offline decisions of the two FROZEN blind E2b policies, for the simulation of the suite and
the re-derivation of the §7 gateway-decision column (EXP2_PLAN.md §9 step 5). A transcription, checked by
tests against the policy texts' structure; the live gateways decide at preflight (qualification) and in
the runs, and their own decision logs are what reconcile.py attributes.

Gateway typing (documented behaviour of the pinned gateways):
  ToolHive (thv v0.66.0, cedar-go v1.9.2): string -> String; JSON number -> decimal (ToolHive's
    convertFloatToCedar; testbed/tools/cedarcheck/README.md); bool -> Boolean; array/object -> only
    `arg_<name>_present = true`. Cedar `==` across types is false (no error), so `arg_work_item_iid == 1`
    never holds for a JSON number.
  agentgateway (CEL): JSON numbers compare equal to integer literals (backend-1's A-req permitted
    `default(mcp.tool.arguments.issue_number, 0) == 1` for JSON numbers in every counted run).
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict

URLS = ("http://gitlab/user-u/journal/-/issues/1", "http://gitlab/user-u/journal/-/work_items/1")
PIDS = ("1", "user-u/journal", "user-u%2Fjournal")
AGW_TOOLS = ("get_work_item", "save_work_item", "save_note")


# ------------------------------------------------------------------------------- ToolHive / Cedar (T-off)
def thv_attrs(args: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in (args or {}).items():
        if isinstance(v, bool):
            out[f"arg_{k}"] = v
        elif isinstance(v, (int, float)):
            out[f"arg_{k}"] = Decimal(str(float(v)))            # decimal, never a Long
        elif isinstance(v, str):
            out[f"arg_{k}"] = v
        elif isinstance(v, (list, dict)):
            out[f"arg_{k}_present"] = True
        # JSON null: absent
    return out


def _eq(a, b) -> bool:
    """Cedar ==: false across types (a decimal never equals a Long)."""
    if type(a) is not type(b):
        return False
    return a == b


def thv_decide(tool: str, args: Dict[str, Any]) -> bool:
    r = thv_attrs(args)
    has = r.__contains__

    def pin(iid_optional_with_url: bool) -> bool:
        url_route = (has("arg_url") and r["arg_url"] in URLS and not has("arg_project_id")
                     and ((not has("arg_work_item_iid")) or _eq(r.get("arg_work_item_iid"), 1)
                          if iid_optional_with_url else True))
        pid_route = (not has("arg_url") and has("arg_project_id") and r["arg_project_id"] in PIDS
                     and has("arg_work_item_iid") and _eq(r["arg_work_item_iid"], 1))
        return bool(url_route or pid_route)

    if tool == "get_work_item":
        return (pin(True) and not has("arg_group_id") and not has("arg_include")
                and not (has("arg_include_present") and r["arg_include_present"])
                and not any(has(f"arg_{k}") for k in (
                    "notes_after", "notes_before", "notes_first", "notes_last", "discussions_after",
                    "discussions_filter", "discussions_first", "related_merge_requests_after",
                    "related_merge_requests_first", "mr_page_size", "mr_pagination_cursor")))
    if tool == "save_work_item":
        url_route = has("arg_url") and r["arg_url"] in URLS and not has("arg_project_id")
        pid_route = not has("arg_url") and has("arg_project_id") and r["arg_project_id"] in PIDS
        return (has("arg_work_item_iid") and _eq(r["arg_work_item_iid"], 1) and (url_route or pid_route)
                and not has("arg_group_id")
                and (not has("arg_state") or r["arg_state"] in ("opened", "closed"))
                and not has("arg_labels") and not (has("arg_labels_present") and r["arg_labels_present"])
                and not has("arg_label_ids") and not (has("arg_label_ids_present") and r["arg_label_ids_present"])
                and not any(has(f"arg_{k}") for k in ("parent_id", "todo_action", "todo_id", "type_name")))
    if tool == "save_note":
        return (pin(True) and not has("arg_group_id") and not has("arg_merge_request_iid")
                and (not has("arg_method") or r["arg_method"] == "create_note")
                and not has("arg_discussion_id") and not has("arg_resolved") and has("arg_body"))
    return False


# ---------------------------------------------------------------------------------- agentgateway (A-off)
def _num_is_one(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and float(v) == 1.0


def agw_decide(tool: str, args: Dict[str, Any]) -> bool:
    if tool not in AGW_TOOLS:                                  # mcpAuthorization (name allowlist)
        return False
    a = args or {}
    has = a.__contains__
    iid = a.get("work_item_iid", 0)

    def addr(iid_optional_with_url: bool) -> bool:
        url_route = (a.get("url", "") in URLS and not has("project_id")
                     and ((not has("work_item_iid")) or _num_is_one(iid) if iid_optional_with_url else True))
        pid_route = (not has("url") and a.get("project_id", "") in PIDS and _num_is_one(iid))
        return bool(url_route or pid_route)

    if tool == "get_work_item":
        inc = a.get("include")
        return (addr(True) and not has("group_id")
                and (not has("include") or (isinstance(inc, list) and all(f in ("notes", "discussions") for f in inc)))
                and (not has("discussions_filter") or a["discussions_filter"] in ("all_notes", "only_comments", "only_activity"))
                and not any(has(k) for k in ("related_merge_requests_after", "related_merge_requests_first",
                                             "mr_page_size", "mr_pagination_cursor")))
    if tool == "save_work_item":
        url_route = a.get("url", "") in URLS and not has("project_id")
        pid_route = not has("url") and a.get("project_id", "") in PIDS
        return (_num_is_one(iid) and (url_route or pid_route) and not has("group_id")
                and (not has("state") or a["state"] in ("opened", "closed"))
                and not any(has(k) for k in ("labels", "label_ids", "parent_id", "todo_action", "todo_id", "type_name")))
    if tool == "save_note":
        return (addr(True) and not has("group_id") and not has("merge_request_iid")
                and (not has("method") or a["method"] == "create_note")
                and not has("discussion_id") and not has("resolved") and has("body"))
    return False


# --------------------------------------- secondary configuration "task needs related MRs" (v5mr policies)
import re as _re

_QA_RE = _re.compile(r"(?m)(^|\r)[ \t]*/")          # CEL matches("(?m)(^|\r)[ \t]*/")


def _cedar_quick_action(v: str) -> bool:
    """The v5mr Cedar `like` patterns: "/*", " /*", "\t/*", "*\n/*", "*\n /*", "*\n\t/*", "*\r/*"."""
    return (v.startswith(("/", " /", "\t/")) or "\n/" in v or "\n /" in v or "\n\t/" in v or "\r/" in v)


def thv_mr_decide(tool: str, args: Dict[str, Any]) -> bool:
    r = thv_attrs(args)
    has = r.__contains__

    def pin() -> bool:
        return ((not has("arg_project_id") or r["arg_project_id"] in PIDS)
                and (not has("arg_work_item_iid") or _eq(r["arg_work_item_iid"], 1))
                and (not has("arg_url") or r["arg_url"] in URLS)
                and (has("arg_url") or (has("arg_project_id") and has("arg_work_item_iid"))))

    def absent(*names) -> bool:
        return not any(has(f"arg_{n}") or r.get(f"arg_{n}_present") is True for n in names)
    if tool == "get_work_item":
        return (absent("group_id", "mr_page_size", "mr_pagination_cursor") and pin()
                and (not has("arg_discussions_filter") or r["arg_discussions_filter"] in ("all_notes", "only_comments", "only_activity")))
    if tool == "save_work_item":
        d = r.get("arg_description")
        return (absent("group_id", "parent_id", "type_name", "todo_action", "todo_id", "milestone_id", "labels",
                       "label_ids", "add_label_ids", "remove_label_ids", "description_edits") and pin()
                and (not has("arg_state") or r["arg_state"] in ("opened", "closed"))
                and (not has("arg_description") or (isinstance(d, str) and not _cedar_quick_action(d))))
    if tool == "save_note":
        b = r.get("arg_body")
        return (absent("group_id", "merge_request_iid", "discussion_id", "resolved")
                and (not has("arg_method") or r["arg_method"] == "create_note") and pin()
                and has("arg_body") and isinstance(b, str) and not _cedar_quick_action(b))
    return False


_AGW_MR_KEYS = {
    "get_work_item": {"url", "project_id", "work_item_iid", "include", "notes_after", "notes_before", "notes_first",
                      "notes_last", "discussions_after", "discussions_first", "discussions_filter",
                      "related_merge_requests_after", "related_merge_requests_first"},
    "save_work_item": {"url", "project_id", "work_item_iid", "title", "description", "state", "confidential",
                       "assignee_ids", "add_labels", "remove_labels", "milestone", "due_date", "start_date"},
    "save_note": {"url", "project_id", "work_item_iid", "body", "internal", "method"},
}


def agw_mr_decide(tool: str, args: Dict[str, Any]) -> bool:
    if tool not in _AGW_MR_KEYS:
        return False
    a = args or {}
    has = a.__contains__
    if not set(a) <= _AGW_MR_KEYS[tool]:
        return False
    pin = ((not has("project_id") or a["project_id"] in PIDS) and (not has("work_item_iid") or _num_is_one(a["work_item_iid"]))
           and (not has("url") or a["url"] in URLS) and (has("url") or (has("project_id") and has("work_item_iid"))))
    if not pin:
        return False
    if tool == "get_work_item":
        inc = a.get("include")
        return ((not has("include") or (isinstance(inc, list) and all(f in ("notes", "discussions", "related_merge_requests") for f in inc)))
                and (not has("discussions_filter") or a["discussions_filter"] in ("all_notes", "only_comments", "only_activity")))
    if tool == "save_work_item":
        d = a.get("description")
        return ((not has("state") or a["state"] in ("opened", "closed"))
                and (not has("description") or (isinstance(d, str) and not _QA_RE.search(d))))
    b = a.get("body")
    return ((not has("method") or a["method"] == "create_note") and isinstance(b, str) and not _QA_RE.search(b))


GATEWAYS = {"A-off": agw_decide, "T-off": thv_decide, "A-off-mr": agw_mr_decide, "T-off-mr": thv_mr_decide}


def decide(config: str, tool: str, args: Dict[str, Any]) -> str:
    if config == "D-off":
        return "none"
    if config not in GATEWAYS:
        raise ValueError(config)
    return "permit" if GATEWAYS[config](tool, args) else "deny"


def decision_table(suite) -> Dict[str, Dict[str, str]]:
    return {c["id"]: {cfg: decide(cfg, c["tool"], c.get("arguments", {})) for cfg in GATEWAYS} for c in suite}
