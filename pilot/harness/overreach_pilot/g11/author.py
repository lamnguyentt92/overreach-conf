"""g11.author — the G11 authors (G11_PLAN.md §3): one model call per author, the answer parsed and placed into fixed
configuration templates. Runs once, after the freeze, on the coordinator's machine (~/.secrets keys, never the OpenAI
key); resumes; writes ideation/g11_results/authored/ and G11_POLICIES.sha256.

  PYTHONPATH=harness python3 -m overreach_pilot.g11.author run   [--limit N] [--family claude|gemini] [--budget USD]
  PYTHONPATH=harness python3 -m overreach_pilot.g11.author hash

Deviation 1 (ideation/G11_DEVIATION_1.md): under the frozen 32,768-token limit the first Gemini author spent the whole
limit thinking, twice (MAX_TOKENS; no policy). Gemini authors now call `gemini_call`: the thinking level is pinned to
MEDIUM (the model's default), the output limit is GEMINI_D1["maxOutputTokens"], one request may take up to
GEMINI_D1["timeout_s"], a transport error or timeout is not retried (a long generation is billed even when it fails),
HTTP 429 and 5xx are retried twice (10 s, 30 s), and a billing/quota/authentication refusal then halts as before. A spending guard stops the run
before a new Gemini author once the Gemini authors' recorded usage reaches --budget USD (operational only: raising it
and running again resumes in the same order). Claude authors are unchanged.

Deviation 2 (ideation/G11_DEVIATION_2.md): one non-streamed request returns at most 32,768 output tokens; when the model
needs more it stops with finishReason CONTINUATION and a continuationToken. `gemini_call` now follows Gemini's long
decode: it resends the same request (same contents and generationConfig) with that token, hop after hop, until the
finish reason is not CONTINUATION, and concatenates the non-thought text of all hops. maxOutputTokens (131072) caps the
whole answer across hops; one hop may take up to GEMINI_D2["hop_timeout_s"]; at most GEMINI_D2["max_hops"] hops. The
usage of every hop is added up, and a failed author's billed hops are kept in failed_<UTC>.json so that the spending
guard counts them.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import time
import json
import random
from pathlib import Path
from typing import List, Optional, Tuple

from .. import llm_json
from ..exp3.agent import GEMINI_URL, ProviderError, post_json, provider_halt
from . import briefs

PILOT = Path(__file__).resolve().parents[3]
OUT = PILOT / "ideation" / "g11_results" / "authored"
FAMILIES = {"claude": ("anthropic", "claude-opus-5-5"), "gemini": ("gemini", "gemini-4-carbon")}
N = 10
SEED = 20261128
MAX_TOKENS = {"anthropic": 16000, "gemini": 32768}          # frozen r1/r2; Gemini authors now use GEMINI_D1
GEMINI_D1 = {"thinkingLevel": "MEDIUM", "maxOutputTokens": 131072, "timeout_s": 3600, "retries_5xx": 2}
D1_LABEL = ("G11_DEVIATION_1: thinkingLevel MEDIUM (model default, pinned), maxOutputTokens 131072, request timeout "
            "3600 s, no retry on transport errors, two retries on HTTP 429/5xx")
# gemini-4-carbon list prices, USD per 1M tokens (introductory until 2026-11-30, then doubled); thinking bills as output
GEMINI_PRICE = ((dt.date(2026, 12, 1), 2.0, 10.0), (dt.date(9999, 1, 1), 4.0, 20.0))
GEMINI_D2 = {"hop_timeout_s": 1200, "max_hops": 6}
D2_LABEL = ("G11_DEVIATION_2: long decode (continuationToken hops; each hop resends the same contents and "
            "generationConfig; non-thought text of all hops concatenated), thinkingLevel MEDIUM (model default, pinned), "
            "maxOutputTokens 131072 across hops, hop timeout 1200 s, at most 6 hops, no retry on transport errors, two "
            "retries on HTTP 429/5xx per hop")


class HopsFailed(llm_json.CallFailed):
    """A Gemini answer failed after earlier hops were billed; `hops` holds their records for the spending guard."""
    def __init__(self, msg: str, hops: list):
        super().__init__(msg)
        self.hops = hops


class HopsHalt(llm_json.Halt):
    def __init__(self, msg: str, hops: list):
        super().__init__(msg)
        self.hops = hops
KEYS = ("toolhive_cedar_policies", "agentgateway_mcp_authorization_rules", "agentgateway_authorization_rules", "notes")
SCHEMA = {"type": "OBJECT", "properties": {
    "toolhive_cedar_policies": {"type": "ARRAY", "items": {"type": "STRING"}},
    "agentgateway_mcp_authorization_rules": {"type": "ARRAY", "items": {"type": "STRING"}},
    "agentgateway_authorization_rules": {"type": "ARRAY", "items": {
        "type": "OBJECT", "properties": {"require": {"type": "STRING"}}, "required": ["require"]}},
    "notes": {"type": "STRING"}}, "required": list(KEYS)}
TARGET = "http://gitea-mcp:8080/mcp"


def slots() -> List[dict]:
    s = [{"brief": b, "family": f, "index": i} for b in briefs.BRIEFS for f in FAMILIES for i in range(N)]
    random.Random(SEED).shuffle(s)
    return s


def slot_dir(out: Path, s: dict) -> Path:
    return out / s["brief"] / s["family"] / f"a{s['index'] + 1:02d}"


def parse(obj: Optional[dict]) -> Optional[dict]:
    """The author's four fields with the required types, or None."""
    if not isinstance(obj, dict) or any(k not in obj for k in KEYS):
        return None
    if not (isinstance(obj["toolhive_cedar_policies"], list) and all(isinstance(x, str) for x in obj["toolhive_cedar_policies"])):
        return None
    if not (isinstance(obj["agentgateway_mcp_authorization_rules"], list)
            and all(isinstance(x, str) for x in obj["agentgateway_mcp_authorization_rules"])):
        return None
    ar = obj["agentgateway_authorization_rules"]
    if not (isinstance(ar, list) and all(isinstance(x, dict) and isinstance(x.get("require"), str) and set(x) == {"require"}
                                         for x in ar)):
        return None
    if not isinstance(obj["notes"], str):
        return None
    return {k: obj[k] for k in KEYS}


def toolhive_config(pol: dict) -> str:
    return json.dumps({"version": "1.0", "type": "cedarv1",
                       "cedar": {"policies": pol["toolhive_cedar_policies"], "entities_json": "[]"}}, indent=1) + "\n"


def _q(s: str) -> str:
    return json.dumps(s)                                   # a JSON string is a valid YAML double-quoted scalar


def agentgateway_config(pol: dict, label: str) -> str:
    L = [f"# G11 {label}: the rules are the author's, verbatim; the listener and the target are the harness's "
         "(G11_PLAN.md §3).", "mcp:", "  port: 3000", "  targets:", "  - name: gitea", "    mcp:",
         f"      host: {TARGET}", "  policies:", "    mcpAuthorization:"]
    mr = pol["agentgateway_mcp_authorization_rules"]
    L += ["      rules: []"] if not mr else ["      rules:"] + [f"      - {_q(r)}" for r in mr]
    L += ["    authorization:"]
    ar = pol["agentgateway_authorization_rules"]
    L += ["      rules: []"] if not ar else ["      rules:"] + [f"      - require: {_q(r['require'])}" for r in ar]
    return "\n".join(L) + "\n"


def _gemini_hop(model: str, body: dict, sleep) -> Tuple[dict, list, Optional[str]]:
    """One request (hop). HTTP 429/5xx are retried twice (10 s, 30 s; an error answer is not billed); a transport error
    or timeout is not retried (a long generation is billed even when it fails); a billing/quota/authentication refusal
    halts."""
    att_all = []
    for i in range(GEMINI_D1["retries_5xx"] + 1):
        try:
            r, att, rid = post_json(GEMINI_URL.format(model=model), {"x-goog-api-key": llm_json._key("gemini"),
                                                                     "content-type": "application/json"},
                                    body, timeout=GEMINI_D2["hop_timeout_s"], tries=1)
            return r, att_all + att, rid
        except ProviderError as e:
            att_all += e.attempts
            st = getattr(e, "status", None)
            if st in (429, 500, 502, 503, 504) and i < GEMINI_D1["retries_5xx"]:
                sleep((10, 30)[i])
                continue
            if provider_halt(st, str(e)):
                raise llm_json.Halt(f"gemini refused ({st}): {str(e)[:200]}") from None
            raise llm_json.CallFailed(f"gemini {model} failed ({st}): {str(e)[:200]}") from None
    raise llm_json.CallFailed(f"gemini {model}: no response")          # not reached


def gemini_call(model: str, prompt: str, schema: dict, sleep=time.sleep) -> dict:
    """One Gemini author answer under deviation 2 (long decode). Every hop resends the same contents and
    generationConfig and adds only the latest continuationToken; the non-thought text of all hops is concatenated in
    order. The answer ends at the first finish reason other than CONTINUATION, at CONTINUATION without a token, or after
    GEMINI_D2["max_hops"] hops. A failure after billed hops raises HopsFailed/HopsHalt carrying their records."""
    gc = {"maxOutputTokens": GEMINI_D1["maxOutputTokens"], "responseMimeType": "application/json",
          "responseSchema": schema, "thinkingConfig": {"thinkingLevel": GEMINI_D1["thinkingLevel"]}}
    base = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": gc}
    hops, texts, token, stop, first = [], [], None, None, None
    for h in range(GEMINI_D2["max_hops"]):
        body = dict(base, continuationToken=token) if token else base
        try:
            r, att, rid = _gemini_hop(model, body, sleep)
            if not isinstance(r, dict):
                raise llm_json.CallFailed(f"gemini {model}: response is not an object (hop {h + 1})")
            cands = r.get("candidates")
            cand = cands[0] if isinstance(cands, list) and cands and isinstance(cands[0], dict) else {}
            block = (r.get("promptFeedback") or {}).get("blockReason")
            if not cand and not block:
                raise llm_json.CallFailed(f"gemini {model}: no candidate in the response (hop {h + 1})")
        except llm_json.Halt as e:
            if hops:
                raise HopsHalt(str(e), hops) from None
            raise
        except llm_json.CallFailed as e:
            if hops:
                raise HopsFailed(f"{e} after {len(hops)} billed hop(s)", hops) from None
            raise
        first = first or r
        parts = (cand.get("content") or {}).get("parts") or []
        texts.append("".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought")))
        stop = cand.get("finishReason") or (f"blocked: {block}" if block else None)
        token = cand.get("continuationToken")
        hops.append({"stop": stop, "continuation_token": bool(token), "request_id": rid, "attempts": att,
                     "usage": {k: v for k, v in (r.get("usageMetadata") or {}).items() if isinstance(v, int)}})
        if stop != "CONTINUATION" or not token:
            if stop == "CONTINUATION":
                stop = "CONTINUATION without continuationToken"
            break
    else:
        stop = f"CONTINUATION after {GEMINI_D2['max_hops']} hops"
    meta = {"reported_model": first.get("modelVersion"), "response_id": first.get("responseId"), "stop": stop,
            "hops": len(hops), "hop_detail": hops, "usage": sum_usage(hops), "config": D2_LABEL}
    return {"text": "".join(texts), "meta": meta}


def sum_usage(hops: list) -> dict:
    """Each hop reports only its own tokens: add them up (repeated input is billed at the full input price here,
    an upper bound when the provider caches it)."""
    tot = {}
    for hp in hops:
        for k, v in (hp.get("usage") or {}).items():
            tot[k] = tot.get(k, 0) + v
    return tot


def gemini_cost(usage: dict, on: Optional[dt.date] = None) -> float:
    """USD for one Gemini call at the list price of the day (thinking tokens bill as output)."""
    on = on or dt.datetime.now(dt.timezone.utc).date()
    pin, pout = next((i, o) for until, i, o in GEMINI_PRICE if on < until)
    out = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)
    return (usage.get("promptTokenCount", 0) * pin + out * pout) / 1e6


def gemini_spent(out: Path) -> float:
    """Recorded cost of every Gemini author call in `out`: finished authors (meta.json) and the billed hops of failed
    ones (failed_<UTC>.json). A call that failed before any hop answered is not billed and not counted."""
    tot = 0.0
    for m in out.glob("*/gemini/*/meta.json"):
        for t in json.loads(m.read_text()).get("tries") or []:
            tot += gemini_cost(t.get("usage") or {})
    for f in out.glob("*/gemini/*/failed_*.json"):
        for t in json.loads(f.read_text()).get("tries") or []:
            tot += gemini_cost(t.get("usage") or {})
    return tot


def record_failed(d: Path, tries: list, err: Exception) -> None:
    """Keep the billed part of a failed author (earlier finished tries and the hops of the failed one)."""
    hops = getattr(err, "hops", None) or []
    rec = {"error": str(err)[:500], "config": D2_LABEL,
           "tries": tries + ([{"stop": "failed", "hops": len(hops), "hop_detail": hops, "usage": sum_usage(hops)}]
                             if hops else [])}
    if rec["tries"]:
        d.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        (d / f"failed_{stamp}.json").write_text(json.dumps(rec, indent=1, sort_keys=True))


def author_one(s: dict) -> dict:
    prov, model = FAMILIES[s["family"]]
    b = briefs.brief(s["brief"], s["index"])
    tries = []
    for _ in range(2):                                    # one retry for an unparseable answer (plan §3)
        try:
            r = gemini_call(model, b["text"], SCHEMA) if prov == "gemini" else \
                llm_json.call(prov, model, b["text"], max_tokens=MAX_TOKENS[prov], schema=None, timeout=600)
        except (llm_json.Halt, llm_json.CallFailed) as e:
            e.done_tries = [t["meta"] for t in tries]     # billed tries before the failure (spending guard)
            raise
        pol = parse(llm_json.parse_object(r["text"]))
        tries.append({"meta": r["meta"], "text": r["text"]})
        if pol:
            return {"policy": pol, "tries": tries, "brief": b}
    return {"policy": None, "tries": tries, "brief": b}


def freeze_check(a) -> None:
    """Author calls only from the frozen code (code review FX-4): ideation/G11_FREEZE.sha256 must verify."""
    if getattr(a, "unfrozen_ok", False):                   # tests only
        return
    import subprocess
    d = PILOT / "ideation"
    r = subprocess.run(["sha256sum", "--quiet", "-c", "G11_FREEZE.sha256"], cwd=d, capture_output=True, text=True) \
        if (d / "G11_FREEZE.sha256").exists() else None
    if r is None or r.returncode != 0:
        raise SystemExit("G11 freeze check failed" + ("" if r is None else f": {(r.stdout + r.stderr)[:300]}"))


def cmd_run(a) -> int:
    freeze_check(a)
    out = Path(a.out)
    todo = [s for s in slots() if not (slot_dir(out, s) / "status.json").exists()
            and (not getattr(a, "family", "") or s["family"] == a.family)]     # one process per family may run at once
    if a.limit:
        todo = todo[:a.limit]
    budget = getattr(a, "budget", 25.0)
    for n, s in enumerate(todo, 1):
        d = slot_dir(out, s)
        if s["family"] == "gemini":
            spent = gemini_spent(out)
            if spent >= budget:
                print(f"BUDGET: the Gemini authors have used ${spent:.2f} (limit ${budget:.2f}); stopped before "
                      f"{s['brief']}/gemini/a{s['index'] + 1:02d}. Raise --budget and run the same command again to resume.")
                return 7
        d.mkdir(parents=True, exist_ok=True)
        try:
            res = author_one(s)
        except llm_json.Halt as e:
            if s["family"] == "gemini":
                record_failed(d, getattr(e, "done_tries", []), e)
            print(f"HALT: {e} — fix the account, then run the same command again")
            return 6
        except llm_json.CallFailed as e:
            if s["family"] == "gemini":
                record_failed(d, getattr(e, "done_tries", []), e)
            print(f"FAILED: {e} — no answer recorded for this author"
                  + (" (its billed hops are kept in failed_*.json)" if s["family"] == "gemini" else "")
                  + "; fix the cause, then run the same command again")
            return 5
        label = f"{s['brief']}/{s['family']}/a{s['index'] + 1:02d}"
        for i, t in enumerate(res["tries"], 1):
            (d / f"answer_try{i}.txt").write_text(t["text"] or "")
        meta = {"slot": s, "variant": res["brief"]["variant"], "model": FAMILIES[s["family"]][1],
                **({"config": D2_LABEL} if s["family"] == "gemini" else {}),
                "brief_sha256": hashlib.sha256(res["brief"]["text"].encode()).hexdigest(),
                "tries": [t["meta"] for t in res["tries"]]}
        (d / "meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True))
        if res["policy"]:
            (d / "policy.json").write_text(json.dumps(res["policy"], indent=1))
            (d / "toolhive_authz-config.json").write_text(toolhive_config(res["policy"]))
            (d / "agentgateway.yaml").write_text(agentgateway_config(res["policy"], label))
        (d / "status.json").write_text(json.dumps({"status": "policy" if res["policy"] else "no_policy",
                                                   "label": label}))
        cost = sum(gemini_cost(t["meta"].get("usage") or {}) for t in res["tries"]) if s["family"] == "gemini" else None
        print(f"  {n}/{len(todo)} {label}: {'policy' if res['policy'] else 'NO POLICY'}"
              + (f" (tries {len(res['tries'])}, hops {[t['meta'].get('hops') for t in res['tries']]}, "
                 f"stop {[t['meta'].get('stop') for t in res['tries']]}, "
                 f"output tokens {[(t['meta'].get('usage') or {}).get('candidatesTokenCount', 0) + (t['meta'].get('usage') or {}).get('thoughtsTokenCount', 0) for t in res['tries']]}, "
                 f"${cost:.2f}; Gemini authors so far ${gemini_spent(out):.2f})" if cost is not None else ""))
    return 0


def cmd_hash(a) -> int:
    out = Path(a.out)
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name != "G11_POLICIES.sha256")
    missing = [s for s in slots() if not (slot_dir(out, s) / "status.json").exists()]
    if missing:
        print(f"hash: {len(missing)} author slot(s) not finished")
        return 1
    (out / "G11_POLICIES.sha256").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  "
                                                    f"{p.relative_to(out)}\n" for p in files))
    print(f"hash: {len(files)} files -> {out / 'G11_POLICIES.sha256'}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="g11.author")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run"); p.add_argument("--limit", type=int, default=0)
    p.add_argument("--family", default="", choices=("",) + tuple(FAMILIES))
    p.add_argument("--budget", type=float, default=25.0, help="USD; stop before a new Gemini author at this usage")
    sub.add_parser("hash")
    for s in sub.choices.values():
        s.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    return {"run": cmd_run, "hash": cmd_hash}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
