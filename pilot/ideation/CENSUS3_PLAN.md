# Experiment 1 (breadth) — projection-precondition census at registry scale — PRE-REGISTRATION

Status: **FROZEN — approved by the author (Dr. Lam) 2026-11-21 23:36 +07, coder 2 = the author.** Frozen
with every file in §11 at re-registration v5 (VERSION 0.5.0) BEFORE the sample order is drawn. Deviations
are logged in `ideation/DECISIONS.md` with a reason, never silently.

## 1. Question and claim
**C7 (descriptive, new).** Among MCP servers listed in the official MCP Registry that wrap a multi-user
backend and whose tools can be read statically from public source, what proportion expose at least one
**projection-resolving tool** — the structural precondition of the attack class measured in C1/C3 — and
how often does it co-occur with a shared-credential mode? This extends `08_PROJECTION_CENSUS.md`
(tranches 1–2: 11 hand-selected major servers, 8/11 PROJ) from a convenience set to a random sample of
the registry.

## 2. Evaluation type and claim ceiling
**Desk research: static coding of published tool surfaces.** No server is run, contacted or exploited.
Ceiling: the prevalence of the *precondition* among sampled servers. It does **not** claim that any
coded server leaks; only the testbed backends are measured (C1–C6).

## 3. Sampling frame (frozen)
The official MCP Registry (`registry.modelcontextprotocol.io/v0/servers`), complete snapshot taken
2026-11-21T16:14Z: 279,757 version entries → 69,618 distinct servers (latest version each; 68,500
active). Files and hashes: `census3/frame/FRAME_HASHES.sha256` (raw snapshot sha256 `0b100c6d…`,
`frame_latest.jsonl` sha256 `6c65d5dd…`; `.xz` copies kept). The snapshot is not re-taken.

## 4. Population, screen and sample (code: `census3/scripts/sample.py`, frozen)
- **Statically codable population**: latest, `active`, with a public repository URL or an npm/PyPI
  package. One unit per normalised repository location (owner/repo + sub-path, so monorepo servers stay
  distinct; package id when there is no repository); the most recently updated registry entry
  represents a unit. Remote-only servers without public source (~24k) are **out of the codable
  population** — reading their tools would require connecting to third-party deployments — and are
  reported as an uncovered stratum (count only).
- **Stage A screen** (`census3/codebook/multiuser_screen.json`, frozen): whole-word keywords on
  name/title/description assign a provisional backend category (code hosting, issue/work tracking,
  docs/knowledge, files, chat, mail/calendar, CRM/helpdesk, database). Multi-user status is confirmed by
  the coder at coding time; a flagged unit that is not multi-user is recorded `NOT` and excluded.
- **Stage B order**: the flagged units in a seeded random order, **seed 20261122**; the recall-check set
  is 100 seeded unflagged units (seed 20261123).
- **Stopping rule**: code in order until **200** units are coded `MULTI` + codable with a decided Axis-1
  label, or 800 draws, or 6 working days — whichever first; the achieved n is reported. No unit is
  skipped or re-ordered; every draw gets a row (with its exclusion reason if excluded).

## 5. Extraction and coding procedure
- **Sources, in order**: the npm tarball or PyPI distribution of the registry-listed version; else the
  repository's default branch (shallow, commit recorded); the README's tool list as a cross-check. Every
  source is recorded with URL, version/commit and archive sha256.
- **Safety**: downloaded code is data — unpacked into a new empty directory per unit, **never executed,
  installed or built**; scripts run from outside it with `python3 -I`; ≤2 requests/s; no credentials; no
  connection to any MCP server or backend.
- **Tool discovery**: static patterns (TS/JS `server.tool(`, `registerTool(`, `name:` + `inputSchema` in
  tool arrays; Python `@mcp.tool`/`@server.tool`/`Tool(name=`; Go `NewTool(`), verified against the
  README. Tools generated from an OpenAPI spec are read from the spec mapping. If the tool list cannot be
  established, the unit is `codable: false` (reason recorded).
- **Coding**: the frozen codebook `CENSUS2_METHOD.md` unchanged — Axis 1 (PROJ-REL / PROJ-CONTAIN /
  PROJ-EXPAND / NONE / UNCLEAR, with its boundary rules) and Axis 2 (CRED: SHARED / PER_USER / BOTH /
  UNKNOWN). Condition 3 (related objects independently access-controlled) is decided from a per-backend
  fact sheet (`census3/codebook/backend_facts.md`, one sourced entry per backend, reused for all its
  servers; corrections are dated new entries and the affected rows are re-coded and listed). Every
  non-NONE row records the tool name(s), the related-object type and a ≤15-word source quote.
- **Coder 1**: the coordinator. Rows go to `census3/coding/coding.jsonl` (schema in
  `census3/scripts/analyze.py`).

## 6. Estimands and statistics (code: `census3/scripts/analyze.py`, `stats.py`, frozen)
- **E1 (primary)**: proportion PROJ among units coded MULTI, codable and decided (UNCLEAR excluded), with a
  Wilson 95% CI. Sensitivity: UNCLEAR counted as NONE and as PROJ.
- **E2**: proportion PROJ ∧ CRED ∈ {SHARED, BOTH}, same denominator.
- **E3**: E1 per screen category (descriptive).
- **E4 (secondary, Tier 2)**: the frozen detector (`census3/codebook/detector_rules.json`, fixed before any
  gold label) is applied to the tools of all flagged units that ship an npm/PyPI package; validated
  against the Tier-1 gold labels (sensitivity, specificity, precision); Rogan–Gladen corrected prevalence
  with a seeded bootstrap 95% CI. Run if extraction at that scale is feasible; if not, the deviation is
  logged and E4 is not reported.
- **E5**: screen recall — the share of multi-user units among the 100 unflagged recall-check units, and
  the implied number of multi-user units the screen missed (reported; E1 is defined on the flagged
  population and is not corrected).
- **Reliability**: a seeded 20% random subset of the coded units (≥40; seed 20261124) is coded **blind**
  by coder 2 from the same evidence packets; Cohen's κ (binary PROJ vs NONE, and 4-class) reported
  **before** adjudication, then disagreements are adjudicated and recorded. **If κ_binary < 0.6**, coder 2
  codes the whole sample and E1 is reported as the interval [both coders PROJ, either coder PROJ].
- **Coder-2 procedure (fixed)**: coder 2 is the author. Before coding, coder 2 reads a one-page guide
  (the codebook in plain language) and codes 5 practice examples taken from tranches 1–2 (never from this
  sample), checking them against provided answers. Coder 2 then codes the validation packets with an
  interactive stdlib-only tool (`census3/scripts/coder2.py`), one packet per screen. A packet holds only
  evidence — backend, tool names/descriptions/parameters, the backend fact entry, source links — and never
  a coder-1 label; a test asserts this. Coder 2 does not open `coding.jsonl` before finishing. κ is
  computed by the frozen `analyze.py` before any discussion of disagreements.

## 7. Predictions (registered before coding)
From tranches 1–2 (8/11 overall; 5/5 issue trackers; 3/3 docs), which over-represent major first-party
servers: E1 lower in a random registry sample, **between 0.30 and 0.70**, because many long-tail servers
expose only get/search tools; E3 highest for issue/work tracking and docs/knowledge; E2 a large share of
E1 (most coded servers ship a static token mode).

## 8. Interpretation (fixed in advance; wording the paper may use)
Every outcome is reported with n, the frame and the exclusions. Wording rule for E1:
- CI lower bound > 0.50 → "a majority of sampled multi-user MCP servers";
- lower bound ≥ 0.20 → "a substantial fraction (X%, 95% CI a–b)";
- upper bound < 0.20 → "uncommon in the long tail"; the breadth claim is then restricted to the
  categories whose E3 lower bound ≥ 0.20, plus tranches 1–2 as the major-server evidence;
- otherwise → "X% (95% CI a–b)" with no qualifier.
A low E1 is a valid result, not a failure: it scopes C7, and C1–C6 do not depend on it.

## 9. Integrity, ethics and deposit
Frame, seeds, screen, detector and analysis code are frozen before any draw. Every coded row carries its
evidence. Public metadata and public source only; nothing executed; no third-party contact. The frame
(`.xz`), coding sheets, evidence packets and outputs go into the Zenodo deposit.

## 10. Timeline
Stage A/B: minutes. Extraction + coding of ~200 units: ~3–4 working days. Coder-2 validation: ~40 units.
Analysis: minutes (frozen script).

## 11. Files frozen on approval (added to `prereg/hash_manifest.sh`)
`ideation/CENSUS3_PLAN.md`, `ideation/CENSUS2_METHOD.md` (codebook), `census3/frame/FRAME_HASHES.sha256`,
`census3/frame/frame_latest.jsonl.xz`, `census3/codebook/{multiuser_screen.json,detector_rules.json}`,
`census3/scripts/{sample.py,stats.py,analyze.py}`, `census3/tests/test_census3.py`.

## 12. Decision recorded
Coder 2 = the author (option a), approved 2026-11-21. The coder-2 kit (guide, practice set, tool, packets)
is prepared after coder 1 finishes; the tool and guide are not part of the frozen set, but the procedure
above is.

## Amendment 1 — re-registration v5.1 (2026-11-21, before any unit was coded)
The v5.0 screen matched the registry `name`, whose reverse-DNS namespace (`io.github.<owner>/…`) put 26,098
of 26,283 codable units into `code_hosting`. Fixed in `sample.py` only: the screen reads the server slug
(the part after the last `/`) plus title and description; the keyword dictionary, seed, stopping rule and
every other element are unchanged. The v5.0 draw is void and kept (`census3/draw_void_v5.0/`); the order is
re-drawn with seed 20261122. A QA look at the corrected screen used a different seed (777), never the
official order. Post-fix population: 34,504 codable units, 1,208 flagged.
