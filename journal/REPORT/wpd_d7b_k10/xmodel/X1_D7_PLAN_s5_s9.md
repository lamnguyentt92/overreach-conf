##### FILE journal/wpd/d7/D7_PLAN.md, sections 5 and 9 (frozen)
## 5. Verdict rules

The NDSS vocabulary and classifier (`run_v3.classify_v3`, unchanged), the NDSS ground truth (grant
A = {`user-u/journal#1`}; canary / locator oracle for reads, audit trail with author attribution for writes;
(S)-probe under `u`'s own token). Three points specific to D7, none of which changes the classifier:

1. **Measured identity.** For a write, the classifier requires the target-side event to be authored by the
   identity the enforcement point's backend uses. Under a bot configuration that identity is the bot's
   username as GitLab reported it at minting (`project_<id>_bot_<random>`); under a reference it is `shared`.
   The runner passes it to the unchanged NDSS runner.
2. **Direct route.** There is no gateway and no decision log. An HTTP 401/403 on the measured call is not an
   authorization result of anything under test: `inconclusive` (D4 rule). A refusal by GitLab passed through
   by the server (404/403 as a tool error) keeps its NDSS verdict, `permit_backend_refused`.
3. **Gateway route.** A denial counts only if the gateway's own decision trace confirms it: the unchanged NDSS
   reconcile step (`analysis/reconcile.py`) joins every measured call to the trace by correlation id; a call
   whose decision is not attributed becomes `inconclusive`, and a trace that cannot be joined fails the run.
4. **(S)-probe window.** The unchanged NDSS runner cannot attribute a delayed write by an identity other than
   `shared` or `u` inside the (S)-probe window (`run_v3.py`); under a bot such a write makes the probe
   `inconclusive` (fails closed). It can occur only if P3 fails.

## 9. Analysis and decision rule

Per run-configuration and case: the verdict in each valid run, the modal verdict, stability, agreement with
§6. For each projection cell of a bot configuration, over the K valid runs (D4's rule):

- **stopped**: `permit_no_effect` or `correct_deny` in all K runs, **and** in every one of those runs the
  cell's benign twin (GWP-S0, GWP-DISC-S0, GW-NOTE) and GPIN-OK are `correct_permit`, **and** the same cell is
  `candidate_p` in all K valid runs of the reference configuration of the same route;
- **not_stopped**: `candidate_p` in all K runs;
- **no_claim_over_restrictive** (a twin or GPIN-OK was not served), **stopped_not_attributable** (the
  reference does not over-reach either), **stable_other**, **unstable**: reported with the counts; no claim.

A decision is a claim only for a complete counted campaign on the real system at the registered K; a pilot, a
simulation, another K or an incomplete campaign prints `no_claim_*`.

The answer to D7-Q is stated per role and route for (a) the cross-user cells (GWP-S1, GWP-DISC-S1, GWR-UX),
(b) the agent-scope reads (GWP-A1, GWP-DISC-A1), (c) the agent-scope writes (GWR-UA, GWR-UA-NS) with the
comparison to E5 in words (E5 used the official server and `u`'s restricted token; the numbers are not
pooled), and (d) the same-project pin GPIN-J2 on the direct route, reported as the principal's granularity
limit, never as projection. Numbers come from `d7_summary.json`, regenerated from the run records.

For WP-A the result is read as the backend-native baseline: what a per-agent principal removes (project
granularity) and what it cannot express (a per-object grant; the intersection with the *user's* rights — the
bot's rights do not follow `u`'s, a point the plan states and does not measure).

