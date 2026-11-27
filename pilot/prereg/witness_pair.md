# Witness pair — operational criterion for (P) (frozen; PILOT_K2 §6.3)

A case counts as (P) only with a witness pair. Implemented in
`harness/overreach_pilot/witness.py`.

## Per-call witness (distinct principals)
Record the **raw bytes** of the request the PEP sends to the PDP (AuthZEN JSON or
Cedar request) for:
- (a) a **benign** call the task needs, and
- (b) a **violating** call,

under the **same sigma_PDP**. The two are a witness pair iff they are **byte-identical
after removing only transport-volatile fields** (request id, timestamp, nonce,
trace/span id — see `VOLATILE_KEYS`). If the PDP request carries any field that
distinguishes benign from violating, the projection had enough information and the
case is **not** (P).

This uses the CONTINUITY Thm 2 continuity property as the measurement oracle
(credited in the paper).

## Shared-principal witness (shared credential)
Prove that **every** policy that permits the benign task also permits the
violation (`shared_principal_witness`). Requires at least one admissible
(benign-permitting) policy; otherwise there is no pair.

## Recording
For every candidate (P): store both PDP request byte-blobs, sigma_PDP, the policy
set evaluated, and the canonicalized comparison result, in the case record
(PILOT_K2 §9.1). The witness pair is re-checkable from the artifact.
