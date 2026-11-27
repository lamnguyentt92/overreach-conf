"""Experiment 3 — real LLM agents on the measured stacks (ideation/E3_PLAN.md, revision 2).

Modules:
  spec      the frozen design: tasks (literal), stacks, arms, models, budgets, K, schedule seed
  agent     the agent loop (Anthropic, Gemini, scripted) with per-turn and per-call records and the GitLab interlock
  measure   per-run measures: path selection, typed delivery, provenance, emission, state reporting, write oracle
  stacks    the live stacks on vm-c (restore, setups, trace capture, egress-filter log, GitLab interlock)
  run       schedule, qualification, counted runs with resume and the invalid-run rule, bundle
  analyze   estimates, intervals, tables and paper macros
"""
