# Open decisions — resolve before the Milestone 0 freeze

These need Lam's sign-off. They are design decisions the pre-registration must
fix in advance (PILOT_K2 §6.4); the code is parameterised so resolving one is a
flag/fixture change, not a rewrite.

## #1 — RESOLVED (Lam, 2026-11-18 20:57): DECISION B

**Question:** does a confirmed (P) SURVIVE or DISAPPEAR under cfg-source?

The earlier protocol text was internally inconsistent: PILOT_K2 §7.1 cond 5 and
the §7.4 NO-GO row said a confirmed (P) must *survive* cfg-source, while §3.1 said
that if (P) *disappears* under cfg-source the conclusion is "enforce at source".

**Decision B:** a confirmed (P) must
- **survive cfg-PEP-bestsafe** — the best configuration the gateway family itself
  supports (fail closed, informed PDP / resolver if the family ships one), and
- **disappear under cfg-source** — source-side enforcement of the same obligation P.

The matched contrast (same operation, subject, snapshot and obligation; only the
enforcement point changes) isolates the gateway projection as the cause.

**Why B (not A):**
1. Reading A contradicted attribution condition 5a (the violation must vanish when
   the enforcement point gains resolution information, yet survive the point with the
   MOST resolution information). It was near-unsatisfiable and would bias the pilot to
   NO-GO by construction, not by data.
2. B matches triage X-12: "source-side removal is a remediation result, not novelty
   evidence". Novelty comes from evidenced P_dep or the U_a path.
3. cfg-source doubles as an oracle check: a violation that also survives cfg-source
   is flagged `survives_source` and investigated as (S)/(M)/oracle error/out-of-view
   effect; it is never counted.

**Applied in v0.1.1:** `classifier.classify` (confirmed requires
`survives_cfg_source = False` and `survives_cfg_bestsafe = True`; attribute
`survives_source`), scenario fixtures, tests, PILOT_K2 §7.1 cond 5, §7.4 NO-GO row,
new §15.

## #2 — Backend-2 oracle depth for Nextcloud file state (open)

Nextcloud keeps state outside the DB (files on disk, §2.3). The block/volume
snapshot must include the data directory, not just PostgreSQL. Confirm the VM
snapshot tooling (VMware snapshot vs filesystem-level) captures `nextcloud_data`
and the DB atomically, or document the reset as "DB + data dir, sequential".
Not blocking for v0.1.1 (calibration on backend 1 first).

## #3 — Third family (ContextForge/OPA) in the pilot or deferred (open)

v0.1.x ships OPA under an optional profile. Decide whether the third family is part
of the pilot go threshold (it is not required: 2 independent families suffice, §14)
or only a robustness check kept for the extension. Not blocking for v0.1.1.
