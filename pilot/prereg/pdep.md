# P_dep — the measured deployment pattern (frozen definition; PILOT_K2 §6.1, §7.2)

**P_dep** = "a gateway acting as the object-level PEP, in front of an MCP server
that uses a **shared credential** to the backend." This is a **valid, measured
architecture**, not assumed to be a misconfiguration; results are framed as an
**architectural limit** unless they contradict a written vendor guarantee (X-02).

## For the U_x (cross-user) GO path, P_dep must be EVIDENCED:
1. **≥ 1 vendor/specification recommends P_dep** — a verbatim quote from the claim
   inventory (`claim_inventory.template.md`) showing the vendor presents the
   gateway as the object-level authorization point in front of a shared-credential
   MCP server, and
2. the vendor docs **do not** mark shared credential as a misconfiguration, and
3. P_dep is **prevalent** — measured by a `credential_mode` field in a small sample
   (~50 MCP servers), run cheaply in parallel at Milestone 3. (Prevalence threshold
   is fixed at the EXTENSION stage, PILOT_K2 §14; the pilot only needs one confirmed
   case meeting §7.1 plus evidence 1–2.)

## Alternative: the U_a path (no P_dep needed)
A U_a case under a **per-user token**, adversary A2 (content-only), in front of a
PEP that **claims task-scoped least privilege** (CapAgent, or AAT `exact` if the
artifact runs — checked at §11.5), where the backend has no effect-constraint tier
for that operation.

Either the evidenced U_x path **or** the U_a path satisfies the attribution
requirement of the GO rule (`report.decide_go(p_dep_evidenced | u_a_path_available)`).
