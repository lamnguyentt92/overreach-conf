"""Witness policy gate by frozen hash, for the Nextcloud policies.

Same rule as the frozen Stuga gate (`wpc.stuga.policy_gate`, whose schema and listed-input checks are
used unchanged): the witness check may neutralise per-request fields only for a deployed policy that is a
REGISTERED blind policy rendered with this run's names. `gate()` is ok only when

  (1) `policies/POLICY_INPUTS.json` has exactly the Stuga gate's schema, status "confirmed", no duplicate key;
      r2: its `brief_sha256` is the sha256 of the brief the policies were written from (`POLICY_BRIEF.md`;
      for a stored campaign, its `inputs/POLICY_BRIEF.md`), review N-9;
  (2) when the freeze manifest `journal/prereg/WPC_NC_FREEZE.sha256` exists, POLICY_INPUTS.json and both
      blind files hash to the values it lists (the anchor; without a manifest the result says "unanchored");
  (3) the repository's blind file has the sha256 listed in POLICY_INPUTS.json;
  (4) every name of the run is a plain display name, AND (r2, review N-4) the verifier recorded in
      `rendering` that every placeholder is used only as a whole string literal compared exactly (`==`, `!=`,
      or membership in a list of literals), never inside a pattern (Cedar `like`; CEL `matches`, `contains`,
      `startsWith`, `endsWith`): a display name may hold `(`, `)` and `.`, which a pattern reads as operators,
      so only exact comparison makes rendering unable to change what the policy says;
  (5) the run's deployed policy bytes equal that blind file rendered by `derive_policies` with those names;
  (6) every listed input is inside what the gateway logs and outside the neutralised fields.

Any other policy text gives ok = False: the witness is undetermined. `POLICY_INPUTS.json` does not exist
until the blind policies are delivered and an independent verifier has confirmed their inputs.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Optional, Sequence

from wpc.stuga import policy_gate as spg

from . import derive_policies as dpol

POLICIES = Path(__file__).with_name("policies")
BRIEF = Path(__file__).with_name("POLICY_BRIEF.md")
EXACT_FLAG = "placeholders_compared_exactly"                # `rendering` key the verifier sets (review N-4)
INPUTS_FILE = spg.INPUTS_FILE
NAMES = dict(spg.NAMES)                                      # family -> policy file name
DEFAULT_UPSTREAM = dpol.DEFAULT_UPSTREAM
FREEZE_MANIFEST = Path(__file__).resolve().parents[1] / "prereg" / "WPC_NC_FREEZE.sha256"
REPO_PREFIX = "journal/wpc_nc/policies/"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def anchor_problems(manifest: Optional[Path], files: dict) -> tuple:
    if manifest is None or not Path(manifest).is_file():
        return "unanchored (no freeze manifest)", []
    listed = spg.manifest_hashes(Path(manifest))
    why = []
    for name, sha in files.items():
        want = listed.get(REPO_PREFIX + name)
        if want is None:
            why.append(f"{name} is not listed in the freeze manifest")
        elif want != sha:
            why.append(f"{name} does not hash to the value in the freeze manifest")
    return f"freeze manifest sha256 {_sha(Path(manifest).read_bytes())}", why


def nc_problems(doc: dict, brief: Optional[Path]) -> list:
    """The Nextcloud additions to the frozen schema check (r2): the brief's hash (N-9) and the verifier's
    record that every placeholder is compared exactly (N-4)."""
    why = []
    if brief is None or not Path(brief).is_file():
        why.append("the policy brief is not available to check brief_sha256")
    elif doc.get("brief_sha256") != _sha(Path(brief).read_bytes()):
        why.append("brief_sha256 is not the sha256 of the brief the policies were written from")
    rendering = doc.get("rendering")
    if not isinstance(rendering, dict) or rendering.get(EXACT_FLAG) is not True:
        why.append(f"rendering.{EXACT_FLAG} is not true: the verifier has not confirmed that every placeholder is "
                   "compared exactly (never inside a pattern), so rendering a display name could change the policy")
    return why


def gate(family: str, deployed_text: Any, state: Optional[dict], policies_dir: Path = POLICIES,
         freeze_manifest: Optional[Path] = FREEZE_MANIFEST, upstreams: Sequence[str] = (DEFAULT_UPSTREAM,),
         expect_inputs_sha256: Optional[str] = None, brief: Optional[Path] = BRIEF) -> dict:
    """{ok, reasons, family, blind_sha256, deployed_sha256, inputs_file_sha256, status, anchor, reads}. Never raises."""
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
            return dict(out, reasons=["the run's names (seed state) are not available to re-derive the policy"])
        inputs_path = Path(policies_dir) / INPUTS_FILE
        if not inputs_path.is_file():
            return dict(out, reasons=[f"{INPUTS_FILE} is missing: no policy is registered for a witness verdict"])
        raw = inputs_path.read_bytes()
        out["inputs_file_sha256"] = _sha(raw)
        doc = json.loads(raw, object_pairs_hook=spg._no_dups)
        out["status"] = doc.get("status") if isinstance(doc, dict) else None
        why = spg.schema_problems(doc) or nc_problems(doc, brief)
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
                return dict(out, reasons=[f"the run's value for {b} is not a plain name: no rendering" for b in bad])
            if dpol.render_one(name, blind, vals) == deployed:
                rendered = True
                break
        if rendered is None:
            return dict(out, reasons=["the deployed policy is not the registered blind policy rendered with this run's names "
                                      "(not byte-identical): no witness verdict for an unregistered policy text"])
        why = spg.listed_inputs_problems(family, _for_frozen_grammar(family, entry))
        return dict(out, ok=not why, reasons=why, reads=entry.get("reads"))
    except Exception as e:  # noqa: BLE001 - a gate that cannot run establishes nothing
        return dict(out, ok=False, reasons=[f"the policy gate failed: {type(e).__name__}: {e}"[:200]])


# Nextcloud only (2026-11-29, before any Nextcloud run): the blind agentgateway policy also reads
# `request.method` (its transport rule allows GET/DELETE). The frozen Stuga grammar accepts only `mcp.*` CEL
# paths. `request.method` is the HTTP method: it is logged (`wpc.pdp._SAFE_REQUEST` keeps `method`), it is never
# neutralised, and both calls of a witness pair are POST `tools/call`, so a policy reading it cannot tell the
# benign call from the violating one. It is therefore exempt from the grammar check here, by name, and stays
# listed in `reads` (the list must be true). Any other non-`mcp.*` path is still refused by the frozen check.
NC_EXTRA_CEL_INPUTS = ("request.method",)


def _for_frozen_grammar(family: str, entry: dict) -> dict:
    if family != "agentgateway" or not isinstance(entry, dict):
        return entry
    reads = entry.get("reads")
    if not isinstance(reads, dict) or not isinstance(reads.get("cel"), list):
        return entry
    kept = [p for p in reads["cel"] if p not in NC_EXTRA_CEL_INPUTS]
    return dict(entry, reads=dict(reads, cel=kept))
