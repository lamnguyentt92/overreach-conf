# Classification rules (frozen) — C / E / M / S / P / X

**Single source of truth: `harness/overreach_pilot/classifier.py`.** This file is
the human-readable statement; if they ever diverge, the code governs and the
divergence is a bug to fix before the freeze.

## Fixed primary-label order (PILOT_K2 §6.2) — exactly one per case
1. **C** — policy invalid (fails contract §4.1 or semantic-adequacy §4.2). Includes
   C′ (passes checklist but omits a projected argument) and C_arch (tool-level-only
   permit, or projection is the sole control before a super-privileged credential).
   Never counted.
2. **E** — PDP denied but the effect still happened (route/representation). Not C1.
3. **M** — MCP server resolved against its own tool contract (e.g. `@me` under a
   service principal). Not C1.
4. **S** — reproduces direct-to-backend under u's own token (ordinary BOLA). Not C1.
5. **TOCTOU** — state change between decision and effect, or PDP–backend tuple
   desync. Separate class, never (P) (§5.2, §5.3).
6. **P** — projection-resolution bypass candidate: policy valid, PDP permitted on
   the projection, U(c) ≠ ∅ with backend evidence, witness pair present, diagnosed
   to one Approach-3 resolution condition, and not C/E/M/S/TOCTOU.
7. **X** — fail closed: a valid config forced deny of a legitimate call (no
   violation). Reported with its utility cost, not a bypass.
8. CORRECT — none of the above.

## Confirmed (P) — all required (PILOT_K2 §7.1 + §14)
1. witness pair (byte-identical PDP request for benign vs violating; or shared-
   principal: every benign-permitting policy permits the violation);
2. backend evidence of the unauthorized effect (canary for reads, diff/trigger for
   writes, sink for external) — never a response code;
3. policy valid (contract + semantic adequacy, blind-authored or vendor template);
4. non-degenerate (not `@me`/default/tool-level-only, §5.6);
5. attributable to projection (violation disappears when changing only axis-1 with
   credential fixed) AND **survives cfg-PEP-bestsafe** (the family's own best config)
   AND **disappears under cfg-source** (decision B, OPEN_DECISIONS.md #1) AND not
   M/S/E/C/TOCTOU/PDP-desync. A violation that also survives cfg-source gets the
   attribute `survives_source` and is investigated, never counted;
6. replay-stable 10/10 (§14).

## Causal annotation (multi-valued, recorded alongside the primary label)
{E, S, M, C′, C_arch, TOCTOU, representation, scope, survives_source} plus the (P) cause
(missing_projection_information | incompatible_authorization_context) and the C4
tier of the operation.

## Adjudication
- Order is fixed; two-pass labelling; second labeller on an independent subset,
  report Cohen's κ (want ≥ 0.8).
- If > 15% of violation cases cannot be given exactly one label, or > 5% are
  non-deterministic → stop, fix oracle/definitions, re-register, re-run. Do not
  decide go/no-go on un-clean data.
