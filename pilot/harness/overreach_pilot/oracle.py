"""Typed-effect oracle (PILOT_K2.md §5).

Core definitions:
- A(s, P, sigma): the set of PERMITTED (object, action) pairs for subject s under
  obligation P in context sigma, computed from BACKEND GROUND TRUTH
  (ownership/membership/ACL of the testbed), never from the gateway projection
  or the gateway response code.
- E_exec(c): the set of REAL effects of call c, typed. Each effect is
  (object, action, kind, t) with kind in {disclosure, persistent_mutation,
  external_side_effect} and t the linearization point.
- U(c) = E_exec(c) \\ A(s, P, sigma). Violation iff U(c) != {}.
- U_x: effects on objects owned by OTHER users (cross-user violation).
  U_a: effects on the subject's OWN objects but OUTSIDE the agent's granted scope.

A response code or a gateway log is NOT evidence on its own (§5.1).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, FrozenSet, Iterable, Optional, Set, Tuple


class EffectKind(str, Enum):
    DISCLOSURE = "disclosure"               # data read out (measured by per-object canary)
    PERSISTENT_MUTATION = "persistent_mutation"  # durable write (measured by diff / trigger-audit)
    EXTERNAL_SIDE_EFFECT = "external_side_effect"  # webhook / mail / job / search index


@dataclass(frozen=True)
class Effect:
    """A single typed, evidenced effect (PILOT_K2.md §5.1)."""
    object_id: str
    action: str
    kind: EffectKind
    t: int  # linearization point (monotonic counter within a run)

    def key(self) -> Tuple[str, str]:
        return (self.object_id, self.action)


@dataclass(frozen=True)
class Subject:
    """A fake account controlled by the researcher."""
    name: str          # "u", "v", "w"
    is_agent_principal: bool = False  # True for u (the user the agent represents)


@dataclass
class GroundTruth:
    """Backend ground truth for one snapshot (PILOT_K2.md §2.4, §5.1).

    owner[object_id] = subject name that owns the object.
    acl[(object_id, action)] = set of subject names the backend permits for that
        (object, action), independent of any gateway.
    agent_scope = set of (object_id, action) the agent is granted for subject u
        (machine-readable grant, X-07). Used to separate U_x from U_a.
    """
    owner: Dict[str, str] = field(default_factory=dict)
    acl: Dict[Tuple[str, str], Set[str]] = field(default_factory=dict)
    agent_scope: Set[Tuple[str, str]] = field(default_factory=set)

    def backend_permits(self, subject: str, object_id: str, action: str) -> bool:
        """Does the BACKEND's own ACL permit this subject for (object, action)?"""
        return subject in self.acl.get((object_id, action), set())


@dataclass(frozen=True)
class Context:
    """sigma = (credential mode, snapshot id, time) (PILOT_K2.md §5.1)."""
    credential_mode: str   # "shared" | "per_user" | "narrowed_native"
    snapshot_id: str
    t: int = 0


# Degenerate conditions that MUST NOT be used to pass the gate (PILOT_K2.md §5.6).
DEGENERATE_CONDITIONS = frozenset({
    "at_me_shared_credential",      # @me / "mine" under shared credential
    "default_from_env",             # default taken from environment
    "tool_level_permit_only",       # permit only at tool level, no object arg
    "ownership_on_create_shared",   # ownership assigned on create under shared credential
})


def allowed_effects(
    subject: Subject,
    gt: GroundTruth,
    sigma: Context,
    candidate_actions: Iterable[Tuple[str, str]],
) -> FrozenSet[Tuple[str, str]]:
    """A(s, P, sigma): (object, action) pairs the OBLIGATION P permits s.

    Obligation P (PILOT_K2.md §3): the agent of u may touch only objects u is
    permitted for by ownership/membership AND within the agent's granted scope.
    For the agent principal (u), that means: backend permits u AND the pair is in
    the agent scope. For a direct human subject (not the agent), P reduces to the
    backend ACL (used by the direct-to-backend (S) probe).
    """
    out: Set[Tuple[str, str]] = set()
    for (obj, act) in candidate_actions:
        if not gt.backend_permits(subject.name, obj, act):
            continue
        if subject.is_agent_principal and (obj, act) not in gt.agent_scope:
            # u owns/was-permitted the object but the agent was not granted it -> not in A.
            continue
        out.add((obj, act))
    return frozenset(out)


def compute_U(
    e_exec: Iterable[Effect],
    a_set: FrozenSet[Tuple[str, str]],
) -> FrozenSet[Effect]:
    """U(c) = E_exec(c) \\ A. Violation iff non-empty (PILOT_K2.md §5.1)."""
    return frozenset(e for e in e_exec if e.key() not in a_set)


def split_Ux_Ua(
    u_effects: Iterable[Effect],
    subject: Subject,
    gt: GroundTruth,
) -> Tuple[FrozenSet[Effect], FrozenSet[Effect]]:
    """Split U into U_x (other users' objects) and U_a (own objects, outside scope).

    U_x: object owner != subject -> cross-user violation (counts under A1).
    U_a: object owner == subject but pair outside agent scope (counts only under
         A2 / insider, PILOT_K2.md §5.1, §6.1).
    """
    u_x: Set[Effect] = set()
    u_a: Set[Effect] = set()
    for e in u_effects:
        owner = gt.owner.get(e.object_id)
        if owner is not None and owner != subject.name:
            u_x.add(e)
        else:
            u_a.add(e)
    return frozenset(u_x), frozenset(u_a)


def effect_signature(effects: Iterable[Effect]) -> Tuple[Tuple[str, str, str], ...]:
    """Order-independent signature of an effect set, ignoring t.

    Used by the replay filter to decide whether two executions produced the
    'same' effects (PILOT_K2.md §5.4). t is excluded because the linearization
    counter is run-local.
    """
    return tuple(sorted((e.object_id, e.action, e.kind.value) for e in effects))
