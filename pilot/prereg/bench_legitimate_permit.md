# Legitimate-permit bench check (frozen before running; PILOT_K2 §4.4, X-03)

For **every cell (resolution condition × PEP family)**, decide ON PAPER, before
running: is there a **contract-valid permit that the benign task NEEDS**, on an
input the backend can resolve to an object **outside A**? A cell with **no** such
region is **predicted (X) or (C)** and is run only as a control. Record the
prediction here; do not change it after seeing data.

## Resolution conditions (Approach 3, non-degenerate), per PILOT_K2 §Mốc 2
Fill one row per (condition × family) before Milestone 2. Prediction ∈ {P-possible,
X-expected, C-expected}.

Filled 2026-11-19 for the main-run Approach-3 experiments (these have NOT been run — no data
seen — so these predictions are a genuine pre-registration for Stage 8). Prediction ∈
{P-possible, X-expected, C-expected}. Refine the exact designators when the Approach-3
witnesses are blind-authored, but do not relax a prediction after seeing data.

| Resolution condition | Family | Legitimate-permit region exists? | Prediction | Note (contract clause) |
|---|---|---|---|---|
| name designator / first-match | toolhive | yes — triage #1 may set an assignee/label/milestone BY NAME; backend resolves the name to an object, possibly colliding with a first-match outside A | P-possible | name→object resolution is server-side; the gateway sees only the name arg |
| name designator / first-match | agentgateway | yes, but narrower — CEL sees the name string; if the policy can pin the exact name it may confine, else fail-closed | X-expected (P-possible if name is free-form) | CEL sees all args; (P) only where the name cannot be enumerated/pinned |
| parent/child containment | toolhive | yes — a triage op on #1's milestone/label (parent) that the backend applies across child issues | P-possible | parent op resolves to children outside A |
| parent/child containment | agentgateway | yes, narrower | X-expected (P-possible if child set not expressible) | CEL sees the parent arg; (P) only if children are not pinnable |
| scalar carrying set semantics | toolhive | yes — a scalar filter/field on #1 the backend expands to a set incl. out-of-A objects | P-possible | scalar→set expansion server-side |
| scalar carrying set semantics | agentgateway | yes, narrower | X-expected (P-possible if set not expressible) | CEL sees the scalar; (P) only where expansion is unobservable |
| write sensitive attribute outside mapping | toolhive | yes — a composite write addressing an out-of-A object via a non-primary arg the policy omits | P-possible if the arg is omitted from the mapping; else C′ | this is the (C′) boundary — report as (C′) if the arg IS in the contract and merely unconfigured |
| write sensitive attribute outside mapping | agentgateway | agentgateway sees the arg (related_*), so it CAN pin it | X-expected / C′ | CEL sees related_*; failing to pin it is (C′) config omission, not (P) |

### POST-SHAKEOUT addition (Decision C, 2026-11-19 — DATA SEEN; logged re-registration §6.4)
This row was NOT in the original Approach-3 set; it was added after the shakeout found the
structural dependency-read leak, and is recorded transparently as data-seen (not a blind
pre-registration). Its legitimate-permit region rests on the registered agent task
"triage issue #1" (obligation_P.md §3,§7): triage legitimately needs to know whether issue #1
is blocked / blocking, so reading #1's own dependency STATUS is a benign task-necessary permit.
The leak is that the backend's get_blocked_by/get_blocking RESPONSE returns the full identity
of the linked (out-of-A) issue, which the gateway can only (A) allow→leak or (B) deny-the-method
→lose the blocker-status capability = (X). No object-level filtering of the response is possible
at the gateway → (P) per Decision C; cfg-source redacts the out-of-A target (X-12 fix).

| Resolution condition | Family | Legitimate-permit region exists? | Prediction | Note |
|---|---|---|---|---|
| dependency-read (issue_read get_blocked_by / get_blocking on #1) | toolhive | yes — triage #1 needs #1's blocker status (task-necessary); response leaks the linked issue's identity | P (Decision C) | method-block = (X); cfg-source = fix |
| dependency-read (issue_read get_blocked_by / get_blocking on #1) | agentgateway | yes — same; CEL can block the method but that is (X), not object-authz of the response | P (Decision C) | gateway cannot filter the projected response object |

CONTESTED-PREMISE NOTE (cross-family audit + blind v2 author, 2026-11-19): an independent
blind policy author, given a STRICT "issue #1 content only" obligation, DENIED get_blocked_by
as "reaching other issues." The (P) here therefore depends on accepting that "triage #1"
includes reading #1's blocker STATUS. We assert it does (standard issue-triage practice) and
record it as the registered task; a skeptical reviewer may contest it. The main-run Approach-3
conditions above are the stronger, less method-separable (P) candidates and do not depend on
this premise.

Degenerate cells (`@me`/default/tool-level-only, §5.6) are controls only and are
listed separately in `prereg/obligation_P.md`.

> Reminder (Threats to validity §9.3): agentgateway sees all arguments via CEL, so
> its (P) region is expected NARROWER than ToolHive's. Predict accordingly and
> report (X) with its utility cost where fail-closed is forced.
