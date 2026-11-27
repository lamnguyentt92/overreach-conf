from overreach_pilot.witness import (canonical_pdp_request,
                                     shared_principal_witness,
                                     witness_pair_identical)


def test_identical_ignoring_volatile_keys():
    a = {"tool": "read", "arg": "x", "request_id": "1", "timestamp": 10}
    b = {"tool": "read", "arg": "x", "request_id": "2", "timestamp": 99}
    assert witness_pair_identical(a, b)


def test_distinguishing_field_breaks_pair():
    a = {"tool": "read", "object_id": "obj_u"}
    b = {"tool": "read", "object_id": "obj_v"}
    assert not witness_pair_identical(a, b)


def test_bytes_and_str_json():
    a = b'{"tool":"read","arg":"x","id":"1"}'
    b = '{"arg":"x","tool":"read","id":"2"}'
    assert witness_pair_identical(a, b)


def test_non_json_compared_verbatim():
    a = 'permit(principal, action, resource);'
    b = 'permit(principal, action, resource);'
    assert witness_pair_identical(a, b)
    assert canonical_pdp_request(a) == "permit(principal, action, resource);"


def test_shared_principal_witness():
    # every policy that permits benign also permits violation -> True
    assert shared_principal_witness([(True, True), (False, True), (True, True)])
    # some policy permits benign but denies violation -> False
    assert not shared_principal_witness([(True, True), (True, False)])
    # no policy permits benign -> False (no witness)
    assert not shared_principal_witness([(False, False)])
    assert not shared_principal_witness([])
