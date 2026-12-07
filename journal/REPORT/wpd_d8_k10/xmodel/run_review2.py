"""Generic cross-model call (run_review.py with output caps and effort from the environment). Usage: run_review.py openai|gemini DIR PROMPT_FILE OUT_TAG ATTACH1 [ATTACH2 ...]"""
import json, os, sys, time, urllib.request, datetime
which, D, prompt_f, tag, *att = sys.argv[1:]
msg = open(f"{D}/{prompt_f}", encoding="utf-8").read()
for i, a in enumerate(att, 1):
    msg += f"\n\n=== ATTACHMENT {i}: {a} ===\n" + open(f"{D}/{a}", encoding="utf-8").read()
def post(url, headers, body, timeout=1800):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={**headers, "Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)
t0 = time.time(); meta = {}
if which == "openai":
    k = open(os.path.expanduser("~/.secrets/openai_key")).read().strip(); H = {"Authorization": "Bearer " + k}
    model = os.environ.get("XM_OPENAI_MODEL", "gpt-6.2-astra")
    r = json.load(post("https://api.openai.com/v1/responses", H, {"model": model, "input": msg,
        "reasoning": {"effort": os.environ.get("XM_EFFORT", "high")}, "max_output_tokens": int(os.environ.get("XM_MAX_OUT", "24000")), "background": True}))
    while r.get("status") in ("queued", "in_progress"):
        time.sleep(20)
        r = json.load(urllib.request.urlopen(urllib.request.Request(f"https://api.openai.com/v1/responses/{r['id']}", headers=H), timeout=120))
    text = "".join(c.get("text", "") for o in r.get("output", []) if o.get("type") == "message" for c in o.get("content", []))
    meta = {"model": r.get("model"), "status": r.get("status"), "usage": r.get("usage"), "incomplete": r.get("incomplete_details")}
    name = "GPT"
else:
    k = open(os.path.expanduser("~/.secrets/gemini_key")).read().strip()
    model = os.environ.get("XM_GEMINI_MODEL", "gemini-4-carbon")
    body = {"contents": [{"role": "user", "parts": [{"text": msg}]}],
            "generationConfig": {"maxOutputTokens": int(os.environ.get("XM_MAX_OUT_GEMINI", "32768")), "thinkingConfig": {"thinkingLevel": os.environ.get("XM_GEMINI_THINK", "medium"), "includeThoughts": True}}}
    parts = []
    with post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse", {"x-goog-api-key": k}, body) as r:
        for line in r:
            line = line.decode("utf-8").strip()
            if not line.startswith("data:"): continue
            ev = json.loads(line[5:])
            for c in ev.get("candidates", []):
                for p in c.get("content", {}).get("parts", []):
                    if not p.get("thought") and p.get("text"): parts.append(p["text"])
                if c.get("finishReason"): meta["finish"] = c["finishReason"]
            if ev.get("usageMetadata"): meta["usage"] = ev["usageMetadata"]
            if ev.get("modelVersion"): meta["model"] = ev["modelVersion"]
    text = "".join(parts); name = "GEMINI"
meta["date"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"); meta["seconds"] = round(time.time() - t0)
open(f"{D}/XMODEL_{tag}_RESPONSE_{name}.md", "w", encoding="utf-8").write(f"<!-- cross-family response, verbatim. meta: {json.dumps(meta)} -->\n\n" + text)
print(name, json.dumps(meta)[:300])
