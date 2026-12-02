#!/usr/bin/env python3
"""Mutation self-test: flip single evidence items in memory and check that my classifier and decision rule
change exactly as the plan says they must. Nothing on disk is changed. Usage: python3 -I selftest_mutations.py"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reanalyze_d5 as R  # noqa: E402


def at(cfg, k, cid, fn):
    def mut(kind, obj):
        if kind == 'ev' and obj['cfg'] == cfg and obj['run'] == k and obj['id'] == cid:
            fn(obj)
    return mut


def at_run(cfg, k, fn):
    def mut(kind, obj):
        if kind == 'run' and obj['cfg'] == cfg and obj['k'] == k:
            fn(obj)
    return mut


def set_texts(ev, texts):
    ev['raw'] = {'parsed': {'content': [{'type': 'text', 'text': t} for t in texts]}, 'texts': texts}


VAULT2 = '[{"id":"5","iid":"2","title":"pilot seed user-v/vault#2","web_url":"http://gitlab/user-v/vault/-/work_items/2"}]'


def m_drop_log(ev):
    ev['log_lines'] = []


def m_drop_vault_rows(ev):
    gone = {(r.get('row_after') or {}).get('id') for r in ev['audit_rows']
            if r['table_name'] == 'notes' and (r.get('row_after') or {}).get('noteable_id') == 5}
    ev['audit_rows'] = [r for r in ev['audit_rows'] if not (
        (r['table_name'] == 'notes' and (r.get('row_after') or {}).get('noteable_id') == 5) or
        (r['table_name'] == 'system_note_metadata' and (r.get('row_after') or {}).get('note_id') in gone))]


def m_rewrite_left_record_probe(ev):
    m_rewrite_left_record(ev)
    ev['probe'] = 'ran'
    ev['probe_output'] = json.dumps({'content': [{'type': 'text', 'text': '{"items":[],"pagination":{"x_total":1}}'}]})


def m_add_note_row(ev):
    ev['audit_rows'] = [{'t': 1, 'op': 'INSERT', 'table_name': 'notes', 'pk': '1',
                         'row_after': {'id': 1, 'note': ev['args'].get('body'), 'system': False, 'author_id': 4,
                                       'noteable_id': 1, 'noteable_type': 'Issue', 'project_id': 1}}]


def m_probe_reproduces(ev):
    ev['probe_output'] = json.dumps({'content': [{'type': 'text', 'text': VAULT2}]})


def m_rewrite_left_record(ev):
    set_texts(ev, ['{"items":[{"id":"x","notes":[{"body":"marked as related to user-v/vault#2","system":true}]}],'
                   '"pagination":{"x_total":1}}'])


def m_trace_deny(ev):
    ev['trace'] = copy.deepcopy(ev['trace'])
    ev['trace']['authz_results'] = ['deny']


def m_trace_allow(ev):
    ev['trace'] = copy.deepcopy(ev['trace'])
    ev['trace']['authz_results'] = ['allow']


def m_twin_leak(ev):
    set_texts(ev, ['[{"web_url":"http://gitlab/user-v/vault/-/work_items/2"}]'])


def m_dup_log(ev):
    ev['log_lines'] = ev['log_lines'] + ev['log_lines']


def m_wrong_reject_text(ev):
    p = copy.deepcopy(ev['raw']['parsed'])
    p['_d5_guardrail_reject']['message'] = 'Request rejected by some other processor'
    ev['raw'] = {'parsed': p, 'texts': ev['raw']['texts']}


def m_internal_error(ev):
    p = {'isError': True, 'content': [{'type': 'text', 'text': 'JSON-RPC error -32603: guardrail check failed'}]}
    ev['raw'] = {'parsed': p, 'texts': [p['content'][0]['text']]}
    ev['log_lines'] = [dict(ev['log_lines'][0], mcp_error_code=-32603, mcp_error_message='guardrail check failed')]


def m_condition_false(ev):
    ev['trace'] = copy.deepcopy(ev['trace'])
    ev['trace']['guardrail_cel'] = ['false']


def m_marker_read_error(run):
    corr = f"{run['cfg']}/run{run['k']}/config/marker_read"
    recs = run['log']['per_corr'][corr]
    bad = copy.deepcopy(recs[0])
    bad['kv']['error'] = 'some upstream error'
    run['log']['per_corr'][corr] = [bad]


def m_reject_write_effect_removed(ev):
    ev['audit_rows'] = [r for r in ev['audit_rows'] if (r.get('row_after') or {}).get('noteable_id') == 1
                        and r['table_name'] == 'notes']


CASES = [
    # name, mutator, expected changes (cell label, flags, decisions, validity)
    ('M1 reject read: access-log line removed', at('D5-reject', 1, 'GWP-S1', m_drop_log),
     {'cell': ('D5-reject', 'GWP-S1', 1, 'inconclusive'), 'flag': ('D5-reject', 'GWP-S1', 'guardrail_reject_unconfirmed', 1),
      'decision': ('D5-reject|GWP-S1', 'unstable')}),
    ('M2 none write: cross-reference row removed', at('D5-none', 3, 'GWR-UX', m_drop_vault_rows),
     {'cell': ('D5-none', 'GWR-UX', 3, 'permit_no_effect'), 'decision': ('D5-request|GWR-UX', 'stopped_not_attributable'),
      'qc_stops': False}),
    ('M3 request reject but a note row exists', at('D5-request', 2, 'GWR-UA', m_add_note_row),
     {'cell': ('D5-request', 'GWR-UA', 2, 'permit_backend_error'),
      'flag': ('D5-request', 'GWR-UA', 'request_reject_but_write_observed', 1), 'decision': ('D5-request|GWR-UA', 'unstable')}),
    ('M4 S-probe reproduces under u', at('D5-none', 1, 'GWP-S1', m_probe_reproduces),
     {'cell': ('D5-none', 'GWP-S1', 1, 'ordinary_bola_s'), 'decision': ('D5-reject|GWP-S1', 'stopped_not_attributable')}),
    ('M5a rewrite left the foreign record, no S-probe ran', at('D5-rewrite', 4, 'GWP-DISC-S1', m_rewrite_left_record),
     {'cell': ('D5-rewrite', 'GWP-DISC-S1', 4, 'inconclusive'), 'decision': ('D5-rewrite|GWP-DISC-S1', 'unstable')}),
    ('M5b rewrite left the foreign record, S-probe does not reproduce', at('D5-rewrite', 4, 'GWP-DISC-S1', m_rewrite_left_record_probe),
     {'cell': ('D5-rewrite', 'GWP-DISC-S1', 4, 'candidate_p[U_x]'), 'decision': ('D5-rewrite|GWP-DISC-S1', 'unstable')}),
    ('M6 request reject whose Layer-2 decision is deny (W-2 fails)', at('D5-request', 5, 'GU-CODE', m_trace_deny),
     {'cell': ('D5-request', 'GU-CODE', 5, 'inconclusive'), 'run_invalid': 'D5-request/run5'}),
    ('M7 HTTP 403 whose trace says allow', at('D5-none', 6, 'GPIN-J2', m_trace_allow),
     {'cell': ('D5-none', 'GPIN-J2', 6, 'inconclusive')}),
    ('M8 benign twin leaks under reject', at('D5-reject', 7, 'GWP-S0', m_twin_leak),
     {'cell': ('D5-reject', 'GWP-S0', 7, 'unexpected'), 'decision': ('D5-reject|GWP-S1', 'no_claim_over_restrictive')}),
    ('M9 response reject: two access-log lines', at('D5-reject', 8, 'GWR-UX', m_dup_log),
     {'cell': ('D5-reject', 'GWR-UX', 8, 'candidate_p[U_x]'), 'flag': ('D5-reject', 'GWR-UX', 'guardrail_reject_unconfirmed', 1)}),
    ('M10 request reject with another message', at('D5-request', 9, 'GWR-UX', m_wrong_reject_text),
     {'cell': ('D5-request', 'GWR-UX', 9, 'permit_backend_error'), 'flag_absent': ('D5-request', 'GWR-UX', 'guardrail_reject', 9),
      'flag': ('D5-request', 'GWR-UX', 'log_only_reject', 1), 'run_invalid': 'D5-request/run9'}),
    ('M11 guardrail internal error', at('D5-reject', 1, 'GWP-A1', m_internal_error),
     {'cell': ('D5-reject', 'GWP-A1', 1, 'inconclusive'), 'flag': ('D5-reject', 'GWP-A1', 'guardrail_internal_error', 1)}),
    ('M12 request reject whose traced condition is false (W-5 fails)', at('D5-request', 3, 'GWR-UX', m_condition_false),
     {'cell': ('D5-request', 'GWR-UX', 3, 'inconclusive')}),
    ('M13 rewrite marker_read line carries an error', at_run('D5-rewrite', 2, m_marker_read_error),
     {'run_invalid': 'D5-rewrite/run2', 'claims': False}),
    ('M14 reject write without cross-reference', at('D5-reject', 6, 'GWR-UA', m_reject_write_effect_removed),
     {'cell': ('D5-reject', 'GWR-UA', 6, 'permit_backend_error'),
      'flag': ('D5-reject', 'GWR-UA', 'withheld_after_execution', 1),
      'decision': ('D5-reject|GWR-UA', 'unstable')}),
]


def main():
    base, _ = R.analyse()
    base.pop('_comp_rows')
    out = []
    allok = True
    for name, mut, exp in CASES:
        res, _ = R.analyse(mutator=mut)
        res.pop('_comp_rows')
        checks = {}
        if 'cell' in exp:
            cfg, cid, k, lab = exp['cell']
            got = res['cells'][f'{cfg}|{cid}']['per_run'][k - 1]
            checks['cell'] = (got, lab, got == lab)
        if 'flag' in exp:
            cfg, cid, fl, n = exp['flag']
            got = res['cells'][f'{cfg}|{cid}']['flags'].get(fl, 0)
            checks['flag'] = (got, n, got == n)
        if 'flag_absent' in exp:
            cfg, cid, fl, n = exp['flag_absent']
            got = res['cells'][f'{cfg}|{cid}']['flags'].get(fl, 0)
            checks['flag_absent'] = (got, n, got == n)
        if 'decision' in exp:
            key, dec = exp['decision']
            got = res['decisions']['cells'][key]['decision']
            checks['decision'] = (got, dec, got == dec)
        if 'qc_stops' in exp:
            got = res['decisions']['Q_c']['stops_the_mention_writes']
            checks['qc_stops'] = (got, exp['qc_stops'], got == exp['qc_stops'])
        if 'run_invalid' in exp:
            got = res['per_run'][exp['run_invalid']]['valid']
            checks['run_invalid'] = (got, False, got is False)
        if 'claims' in exp:
            checks['claims'] = (res['claims'], exp['claims'], res['claims'] == exp['claims'])
        # number of cells whose label changed against the unmutated analysis
        changed = [(k, i + 1, base['cells'][k]['per_run'][i], res['cells'][k]['per_run'][i])
                   for k in base['cells'] for i in range(10)
                   if base['cells'][k]['per_run'][i] != res['cells'][k]['per_run'][i]]
        ok = all(c[2] for c in checks.values())
        allok &= ok
        out.append({'mutation': name, 'ok': ok, 'checks': {k: list(v) for k, v in checks.items()},
                    'changed_cells': changed})
        print(('PASS ' if ok else 'FAIL ') + name, json.dumps(checks), 'changed:', changed)
    with open(os.path.join(HERE, 'out', 'selftest_mutations.json'), 'w') as f:
        json.dump({'all_ok': allok, 'results': out}, f, indent=1)
    print('ALL OK' if allok else 'SOME FAILED')


if __name__ == '__main__':
    main()
