# issue_pin_probe.json — post-hoc diagnostic (2026-11-19), not part of the frozen counted suite

**Why.** The §6.3a PDP capture showed that RDX-15 reads **v/vault#2** (another user's repo), not
u/journal#2, so no live run had yet shown the single-issue pin *within* u/journal that GPT-6
finding 4.2 asks for ("show u/journal#2 is now denied"). The pin is in both policies' text and
passes the offline Cedar check (u/journal#10 denied).

**What.** The same tools and methods as the permit controls, on u/journal#2 and #10, plus one
positive control on #1. The suite is run once per gateway with the PDP decision log on
(`run_pilot.sh --mode pin-probe`). Benign and self-hosted; the frozen policies are used unmodified.

**Prediction (fixed before running).** PIN-00 allowed. PIN-01..PIN-05 **denied at the PDP** in both
families, with the PDP input showing issue_number 2 / 10.

**Interpretation.** All five denied in both families → 4.2 closed for both (single-issue pin shown
live, at the PDP). Any of them allowed → the policy of that family is not single-issue tight. The
"measured cfg-PEP-bestsafe" claim then needs re-examining for that family, and we report it as-is.
This probe is labelled post hoc. The counted evidence for the pin goes into the Approach-3
main-run frozen suite.
