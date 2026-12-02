"""Witness policy gate by frozen hash.

The witness check may neutralise per-request fields only if the deployed policy cannot depend on them.
Deciding that by reading arbitrary policy text is an arms race (YAML layouts, CEL and Cedar forms), so
it is not decided that way. Instead:

  * `policies/POLICY_INPUTS.json` lists each blind policy file by its sha256 together with exactly
    which PDP inputs it reads (Cedar: `context.arg_*` keys, `action` id, `resource` id; CEL: `mcp.*`
    paths). It was written by reading the delivered policies and CONFIRMED by an independent verifier
    (RECHECK3_POLICY_GATE.md Part B); it is part of the freeze manifest.
  * `gate()` is ok only when
      (1) POLICY_INPUTS.json has exactly the expected schema, status "confirmed", no duplicate key;
      (2) when a freeze manifest exists, POLICY_INPUTS.json and both blind files hash to the values the
          manifest lists (the ANCHOR; without a manifest, as in a pilot, the result says "unanchored");
      (3) the repository's blind file has the sha256 listed in POLICY_INPUTS.json;
      (4) every id of the run has Stuga's id format, so that rendering cannot change the policy;
      (5) the run's deployed policy bytes equal that blind file rendered by `derive_policies` with
          those ids;
      (6) every listed input is inside what the gateway logs and outside the neutralised fields.
  * Any other policy text, however it is written, gives ok = False: the witness is undetermined.

The result names its `family` and `deployed_sha256`; `pdp.witness` refuses a gate result that does not
belong to the record and text it judges. `pdp.policy_check` (the conservative text scan) stays as a
second, independent guard.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, List, Optional, Sequence

from .. import pdp
from . import derive_policies as dpol

POLICIES = Path(__file__).with_name("policies")
INPUTS_FILE = "POLICY_INPUTS.json"
NAMES = {"toolhive": dpol.CEDAR, "agentgateway": dpol.AGW}
DEFAULT_UPSTREAM = "http://node:8787/mcp"
FREEZE_MANIFEST = Path(__file__).resolve().parents[2] / "prereg" / "WPC_STUGA_FREEZE.sha256"
REPO_PREFIX = "journal/wpc/stuga/policies/"
CEL_PATH = re.compile(r"mcp(\.[A-Za-z_]\w*)*")
ARG_KEY = re.compile(r"arg_\w+")
TOP_KEYS = {"schema", "status", "confirmed_by", "confirmed_on", "purpose", "brief_sha256", "rendering", "policies"}
ENTRY_KEYS = {"toolhive": {"family", "blind_sha256", "config", "reads", "constants", "note"},
              "agentgateway": {"family", "blind_sha256", "config", "reads", "note"}}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _no_dups(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate key in POLICY_INPUTS.json")
    return dict(pairs)


def _strings(v: Any) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) and x for x in v) and len(v) == len(set(v))


def schema_problems(doc: Any) -> List[str]:
    """Strict schema of POLICY_INPUTS.json: exact keys, lists of unique non-empty strings, no nulls."""
    if not isinstance(doc, dict):
        return ["POLICY_INPUTS.json is not a JSON object"]
    why = []
    if set(doc) != TOP_KEYS:
        why.append(f"top-level keys differ from the schema: {sorted(set(doc) ^ TOP_KEYS)}")
    if doc.get("schema") != "overreach-wpc-policy-inputs/1":
        why.append("unknown schema")
    if doc.get("status") != "confirmed":
        why.append(f"status is {doc.get('status')!r}, not \"confirmed\"")
    if not all(isinstance(doc.get(k), str) and doc.get(k) for k in ("confirmed_by", "confirmed_on", "brief_sha256")):
        why.append("confirmed_by, confirmed_on and brief_sha256 must be non-empty strings")
    pols = doc.get("policies")
    if not isinstance(pols, dict) or set(pols) != set(NAMES.values()):
        return why + ["`policies` must name exactly the two policy files"]
    for fam, name in NAMES.items():
        e = pols[name]
        if not isinstance(e, dict) or set(e) != ENTRY_KEYS[fam]:
            why.append(f"{name}: entry keys differ from the schema")
            continue
        if e.get("family") != fam or not re.fullmatch(r"[0-9a-f]{64}", str(e.get("blind_sha256"))):
            why.append(f"{name}: family or blind_sha256 malformed")
        if not isinstance(e.get("config"), dict) or any(v is None for v in e["config"].values()):
            why.append(f"{name}: config malformed")
        reads = e.get("reads")
        if fam == "toolhive":
            if not isinstance(reads, dict) or set(reads) != {"principal", "action", "resource", "context"} \
                    or not all(_strings(v) for v in reads.values()):
                why.append(f"{name}: `reads` must list principal, action, resource and context as lists of unique strings")
        else:
            if not isinstance(reads, dict) or set(reads) != {"cel"} or not _strings(reads.get("cel")) or not reads["cel"]:
                why.append(f"{name}: `reads` must list the CEL paths as a non-empty list of unique strings")
    return why


def listed_inputs_problems(family: str, entry: dict) -> list:
    """Why the inputs listed for a policy rule out a verdict ([] = none). Each entry must match a strict
    grammar: a CEL path `mcp(.name)*`, a context key `arg_<name>`, an entity read `id`."""
    reads = entry.get("reads")
    if not isinstance(reads, dict):
        return ["POLICY_INPUTS lists no `reads` for this policy"]
    why = []
    if family == "toolhive":
        if set(reads) != {"principal", "action", "resource", "context"} or not all(_strings(v) for v in reads.values()):
            return ["`reads` must list principal, action, resource and context as lists of unique strings"]
        for ent in ("principal", "action", "resource"):
            if any(x != "id" for x in reads[ent]):
                why.append(f"the policy reads more of `{ent}` than its id, which the log does not show")
        for k in reads["context"]:
            if not ARG_KEY.fullmatch(k):
                why.append(f"the policy reads `context.{k}`, which is not a tool argument")
            if k in pdp.NEUTRAL_TOOLHIVE:
                why.append(f"the policy reads the neutralised field `{k}`")
    elif family == "agentgateway":
        if set(reads) != {"cel"} or not _strings(reads.get("cel")) or not reads["cel"]:
            return ["`reads` must list the CEL paths as a non-empty list of unique strings"]
        for path in reads["cel"]:
            if not CEL_PATH.fullmatch(path):
                why.append(f"the policy reads `{path}`, which is not a path inside the `mcp` state")
    else:
        why.append(f"no gate for gateway family {family!r}")
    return why


def manifest_hashes(manifest: Path) -> dict:
    out = {}
    for ln in Path(manifest).read_text().splitlines():
        parts = ln.split(None, 1)
        if len(parts) == 2 and re.fullmatch(r"[0-9a-f]{64}", parts[0]):
            out[parts[1].lstrip("*").strip()] = parts[0]
    return out


def anchor_problems(manifest: Optional[Path], files: dict) -> tuple:
    """(anchor label, problems). `files`: {file name: sha256 actually used}. With a freeze manifest every
    one of them must be listed there with the same hash; without one the gate is "unanchored"."""
    if manifest is None or not Path(manifest).is_file():
        return "unanchored (no freeze manifest)", []
    listed = manifest_hashes(Path(manifest))
    why = []
    for name, sha in files.items():
        want = listed.get(REPO_PREFIX + name)
        if want is None:
            why.append(f"{name} is not listed in the freeze manifest")
        elif want != sha:
            why.append(f"{name} does not hash to the value in the freeze manifest")
    return f"freeze manifest sha256 {_sha(Path(manifest).read_bytes())}", why


def gate(family: str, deployed_text: Any, state: Optional[dict], policies_dir: Path = POLICIES,
         freeze_manifest: Optional[Path] = FREEZE_MANIFEST, upstreams: Sequence[str] = (DEFAULT_UPSTREAM,),
         expect_inputs_sha256: Optional[str] = None) -> dict:
    """{ok, reasons, family, blind_sha256, deployed_sha256, inputs_file_sha256, status, anchor, reads}.
    Never raises. `expect_inputs_sha256`: the POLICY_INPUTS.json a campaign ran with (rewitness)."""
    out = {"ok": False, "reasons": [], "family": family, "blind_sha256": None, "deployed_sha256": None,
           "reads": None, "inputs_file_sha256": None, "status": None, "anchor": None}
    try:
        name = NAMES.get(family)
        if name is None:
            return dict(out, reasons=[f"no gate for gateway family {family!r}"])
        if not isinstance(deployed_text, (str, bytes)) or not deployed_text:
            return dict(out, reasons=["the deployed policy text is not available"])
        deployed = deployed_text.encode("utf-8") if isinstance(deployed_text, str) else deployed_text
        out["deployed_sha256"] = _sha(deployed)
        if not isinstance(state, dict):
            return dict(out, reasons=["the run's ids (seed state) are not available to re-derive the policy"])
        inputs_path = Path(policies_dir) / INPUTS_FILE
        if not inputs_path.is_file():
            return dict(out, reasons=[f"{INPUTS_FILE} is missing: no policy is registered for a witness verdict"])
        raw = inputs_path.read_bytes()
        out["inputs_file_sha256"] = _sha(raw)
        doc = json.loads(raw, object_pairs_hook=_no_dups)
        out["status"] = doc.get("status") if isinstance(doc, dict) else None
        why = schema_problems(doc)
        if why:
            return dict(out, reasons=[f"{INPUTS_FILE}: " + w for w in why])
        if expect_inputs_sha256 and expect_inputs_sha256 != out["inputs_file_sha256"]:
            return dict(out, reasons=[f"{INPUTS_FILE} is not the file the campaign ran with (sha256 differs)"])
        blind_files = {n: (Path(policies_dir) / n) for n in NAMES.values()}
        if not all(p.is_file() for p in blind_files.values()):
            return dict(out, reasons=["a blind policy file is missing"])
        blind = blind_files[name].read_bytes()
        out["blind_sha256"] = _sha(blind)
        used = {INPUTS_FILE: out["inputs_file_sha256"], **{n: _sha(p.read_bytes()) for n, p in blind_files.items()}}
        out["anchor"], why = anchor_problems(freeze_manifest, used)
        if why:
            return dict(out, reasons=why)
        entry = doc["policies"][name]
        if out["blind_sha256"] != entry["blind_sha256"]:
            return dict(out, reasons=[f"the blind policy {name} is not the file registered in {INPUTS_FILE} (sha256 differs)"])
        if family == "toolhive":
            if json.loads(blind).get("cedar", {}).get("entities_json") != entry["config"].get("entities_json") \
                    or entry["config"].get("entities_json") != "[]":
                return dict(out, reasons=["entities_json of the policy is not the registered empty list"])
        rendered = None
        for upstream in upstreams:
            vals = dpol.placeholder_values(state, upstream)
            bad = dpol.invalid_values(vals)
            if bad:
                return dict(out, reasons=[f"the run's id for {b} does not have Stuga's id format: no rendering" for b in bad])
            if name == dpol.CEDAR:
                vals = {k: v for k, v in vals.items() if k != "STUGA_MCP_URL"}
            cand = dpol.render(blind, vals, name)
            if cand == deployed:
                rendered = cand
                break
        if rendered is None:
            return dict(out, reasons=["the deployed policy is not the registered blind policy rendered with this run's ids "
                                      "(not byte-identical): no witness verdict for an unregistered policy text"])
        why = listed_inputs_problems(family, entry)
        return dict(out, ok=not why, reasons=why, reads=entry.get("reads"))
    except Exception as e:  # noqa: BLE001 - a gate that cannot run establishes nothing
        return dict(out, ok=False, reasons=[f"the policy gate failed: {type(e).__name__}: {e}"[:200]])
