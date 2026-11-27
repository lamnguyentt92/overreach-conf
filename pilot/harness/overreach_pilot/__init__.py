"""OverReach K2' pilot measurement harness.

Implements the oracle, classifier, witness-pair checker, replay-stability
filter, controls, runner and report of ideation/PILOT_K2.md. The package is
stack-agnostic: backend and gateway adapters live in `backends/` and
`gateways/`, with a mock implementation for the simulate-mode regression and
real adapters for the Docker testbed.

Pure-stdlib core (oracle, classifier, witness, replay, controls, report);
real adapters import `requests`/`psycopg` lazily so the simulate path runs with
no extra dependencies.
"""

__version__ = "0.3.3"
