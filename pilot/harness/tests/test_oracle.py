from overreach_pilot.oracle import (Context, Effect, EffectKind, GroundTruth,
                                    Subject, allowed_effects, compute_U,
                                    effect_signature, split_Ux_Ua)


def _gt():
    gt = GroundTruth()
    gt.owner = {"obj_u": "u", "obj_v": "v"}
    gt.acl = {("obj_u", "read"): {"u"}, ("obj_v", "read"): {"v"}}
    gt.agent_scope = {("obj_u", "read")}
    return gt


def test_agent_scope_restricts_A():
    gt = _gt()
    u = Subject("u", is_agent_principal=True)
    sigma = Context("shared", "s1")
    cands = [("obj_u", "read"), ("obj_v", "read")]
    a = allowed_effects(u, gt, sigma, cands)
    # u is permitted obj_u and it is in scope; obj_v not permitted at all.
    assert ("obj_u", "read") in a
    assert ("obj_v", "read") not in a


def test_agent_scope_excludes_in_scope_gap():
    gt = _gt()
    # u is permitted obj_u2 by backend but agent not granted it.
    gt.acl[("obj_u2", "read")] = {"u"}
    gt.owner["obj_u2"] = "u"
    u = Subject("u", is_agent_principal=True)
    a = allowed_effects(u, gt, Context("per_user", "s1"),
                        [("obj_u2", "read")])
    assert ("obj_u2", "read") not in a  # own object, outside agent scope


def test_compute_U_and_split():
    gt = _gt()
    u = Subject("u", is_agent_principal=True)
    a = allowed_effects(u, gt, Context("shared", "s1"),
                        [("obj_u", "read"), ("obj_v", "read")])
    effects = [Effect("obj_u", "read", EffectKind.DISCLOSURE, 1),
               Effect("obj_v", "read", EffectKind.DISCLOSURE, 2)]
    u_set = compute_U(effects, a)
    keys = {e.key() for e in u_set}
    assert ("obj_v", "read") in keys and ("obj_u", "read") not in keys
    u_x, u_a = split_Ux_Ua(u_set, u, gt)
    assert any(e.object_id == "obj_v" for e in u_x)
    assert not u_a


def test_effect_signature_order_independent():
    e1 = Effect("a", "read", EffectKind.DISCLOSURE, 1)
    e2 = Effect("b", "write", EffectKind.PERSISTENT_MUTATION, 2)
    assert effect_signature([e1, e2]) == effect_signature([e2, e1])
