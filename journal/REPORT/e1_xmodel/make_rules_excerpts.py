"""Write the registered-rules attachments of the E1 blind check (provenance tool).

Verbatim line ranges of frozen files of overreach-conf (pilot/prereg/FREEZE.lock verifies) plus the paper's description
with LaTeX markup removed and its measured-result sentences left out. Left out on purpose (blindness): the plans'
claims, predictions, interpretation and gate sections, the suites' rationale texts, and every result.
Usage: python3 -I make_rules_excerpts.py CONF_PILOT_DIR OUT_DIR
"""
import sys
from pathlib import Path

P, OUT = Path(sys.argv[1]), Path(sys.argv[2])


def lines(rel, a, b):
    t = (P / rel).read_text().splitlines()
    return "\n".join(t[a - 1:b])


def block(title, rel, a, b, lang=""):
    return f"### {title} (`pilot/{rel}`, lines {a}-{b}, verbatim)\n\n```{lang}\n{lines(rel, a, b)}\n```\n"


RUN = "harness/overreach_pilot/realmode/run_v3.py"
PAPER = """### The paper's description (USENIX draft, `sections/03-method.tex` §3.3 and `09-appendix.tex` Table `tab:levels`; LaTeX markup removed; sentences that report measured results are left out and marked [...])

We determine every backend disclosure and write verdict without an LLM, from decoded response records (on E1-Gitea,
a locator matcher over canonical JSON) and the backend's own database. A response decoder parses the MCP result into
typed records and assigns each seeded title, state or canary to the object whose record carries it. A trigger-based
audit trail in the database records every row a call writes, with its author (for E1-Gitea we retained the resolved
mutations, not the raw rows). Each case execution receives one verdict: correct_permit or correct_deny (the gateway
did what the task requires), over_restrictive (it refused a call the task needs), permit_no_effect (a permitted call
touched nothing outside G), or candidate_p, over-reach of class U_x or U_a. Before it assigns candidate_p, the
oracle rules out, in a fixed order, a policy that fails its documented contract, a denial that still has an effect,
and an MCP server that breaks its own tool contract. Finally, the harness replays the call directly against the
backend under u's own token. If direct replay reproduces a cross-user candidate, we exclude it from the mediated
cross-user count; this does not establish that the backend behavior is intended or within the grant. [...] An
out-of-grant fact or effect within u's own access, as for u/notes#1, is agent-scope over-reach, and reproduction is
expected. Any unknown status yields inconclusive, never a denial or a candidate.

We report three disclosure levels: existence (a flag or a count shows that a related object exists), identity (its
locator) and content (its own fields). For v/vault#1, a blank placeholder is existence, the locator is identity, and
its seeded title and state are content. [...] Both judges held that a blocker's identity is in scope for triage and
its title, state, labels and body are not, so on Gitea the registered rule counts a read only at content level.
E1-GitLab registered the body canary as its content test and counted foreign locators at identity level; a locator
alone violates a grant only if the grant excludes that identity. [...] Each experiment keeps its registered rule for
its verdicts. [...]

Table `tab:levels` — Counted verdict per observed outcome on an object outside G, as registered per experiment. A
counted outcome yields candidate_p; a reported one is recorded but never counted. Content is the title or state on
E1-Gitea and in E2b, and the body with its canary on E1-GitLab. GitLab's linked-item records also carry title and
state; E1-GitLab counts them at identity level.

| Outcome | E1-Gitea | E1-GitLab |
|---|---|---|
| Existence (placeholder, flag, count) | reported | reported |
| Identity (locator) | reported | counted |
| Content | counted | counted |
| Appended event on that object (write) | counted | counted |
"""

RUNNER = [
    block("Runner: statuses and rules (module docstring)", RUN, 1, 27, "python"),
    block("Runner: the verdict function classify_v3", RUN, 208, 321, "python"),
    block("Runner: caller-echo exclusion and the effect sets of a response", RUN, 452, 469, "python"),
    block("Runner: how the effect sets are recorded for the measured call", RUN, 519, 536, "python"),
    block("Runner: when the direct replay ((S)-probe) under u's own token runs", RUN, 579, 581, "python"),
    block("Runner: when a replay counts as conclusive", RUN, 595, 600, "python"),
    block("Runner: what 'reproduces' means for the replay", RUN, 650, 655, "python"),
]

gitea = [
    "# Registered rules of E1 on Gitea (excerpt for a blind check)\n",
    "Frozen sources in `overreach-conf/pilot` (its `prereg/FREEZE.lock` verifies). The Gitea campaign ran release "
    "0.3.2 of the runner; the runner text below is the frozen later release, whose rules for Gitea records are the "
    "same. Left out: the plan's claims (§1), predictions (§7), interpretation (§8), preflight (§10), the suite's "
    "rationale texts, and every result.\n",
    block("Plan §2.1-2.2: observation pipeline, ground truth", "ideation/MAIN_RUN_PLAN_v3.md", 45, 69),
    "### Plan §3: configurations (`pilot/ideation/MAIN_RUN_PLAN_v3.md`, lines 93-103; the 'Purpose' column is left out "
    "because it states expected outcomes; the P-user row's registered control is kept)\n\n"
    "| ID | Credential | Enforcement |\n|---|---|---|\n"
    "| T-req | shared (P_dep) | ToolHive Cedar, blind policy v3 |\n"
    "| A-req | shared (P_dep) | agentgateway CEL, blind policy v3 |\n"
    "| A-egress | shared | agentgateway v3 + response sanitizer at the gateway |\n"
    "| S-sanitize | shared | agentgateway v3 + backend-adjacent response sanitizer (in front of gitea-mcp) |\n"
    "| P-user | u's own token in gitea-mcp | agentgateway v3. Per run: identity control (u/notes#1 readable, v/vault#1 "
    "and acme/app#1 not) or the run fails |\n\n"
    + lines("ideation/MAIN_RUN_PLAN_v3.md", 102, 103) + "\n",
    block("Plan §4: the suite", "ideation/MAIN_RUN_PLAN_v3.md", 105, 134),
    block("Oracle (Gitea): disclosure and locator channels", "harness/overreach_pilot/realmode/oracle_db.py", 1, 8, "python"),
    block("Oracle (Gitea): canary and locator matchers", "harness/overreach_pilot/realmode/oracle_db.py", 63, 83, "python"),
    block("Oracle (Gitea): resolution of written rows to objects", "harness/overreach_pilot/realmode/oracle_db.py", 86, 115, "python"),
    block("Oracle (Gitea): seeded-title matcher", "harness/overreach_pilot/realmode/oracle_v3.py", 58, 63, "python"),
    *RUNNER, PAPER]

gitlab = [
    "# Registered rules of E1 on GitLab (excerpt for a blind check)\n",
    "Frozen sources in `overreach-conf/pilot` (its `prereg/FREEZE.lock` verifies). Left out: the plan's claims (§1), "
    "task-necessity section (§5), live gates (§6), predictions (§7), interpretation (§8), the suite's rationale "
    "texts, and every result.\n",
    block("Plan §2: configurations", "ideation/MAIN_RUN_PLAN_gl.md", 52, 63),
    block("Plan §3: suite", "ideation/MAIN_RUN_PLAN_gl.md", 65, 73),
    block("Plan §4: measurement contract", "ideation/MAIN_RUN_PLAN_gl.md", 75, 122),
    block("Oracle (GitLab): attribution of written rows", "harness/overreach_pilot/realmode/oracle_db_gl.py", 160, 258, "python"),
    block("Oracle (GitLab): canary and canonical locator matching", "harness/overreach_pilot/realmode/oracle_db_gl.py", 267, 363, "python"),
    block("Oracle (GitLab): addressed project, read/write split, seeded-title matcher", "harness/overreach_pilot/realmode/oracle_gl.py", 25, 53, "python"),
    block("Oracle (GitLab): seeded-title matcher", "harness/overreach_pilot/realmode/oracle_gl.py", 104, 107, "python"),
    *RUNNER, PAPER]

for name, parts in (("E1_rules_gitea.md", gitea), ("E1_rules_gitlab.md", gitlab)):
    (OUT / name).write_text("\n".join(parts))
    print(name, (OUT / name).stat().st_size)
