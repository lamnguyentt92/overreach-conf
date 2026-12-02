#!/usr/bin/env python3
"""Mutation self-test for the D7 re-analysis (in memory only). Usage: python3 -I selftest_mutations.py"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reanalyze_d7 as R  # noqa: E402


def at(cfg, k, cid, fn):
    def m(kind, obj):
        if kind == 'ev' and obj['cfg'] == cfg and obj['run'] == k and obj['id'] == cid:
            fn(obj)
    return m


def at_run(cfg, k, fn):
    def m(kind, obj):
        if kind == 'run' and obj['cfg'] == cfg and obj['k'] == k:
            fn(obj)
    return m


def at_sessions(fn):
    def m(kind, obj):
        if kind == 'sessions':
            fn(obj)
    return m


def xref_row(noteable_id, author):
    return {'t': 9, 'op': 'INSERT', 'table_name': 'notes', 'pk': '99',
            'row_after': {'id': 99, 'note': 'mentioned in issue user-u/journal#1', 'system': True, 'author_id': author,
                          'noteable_id': noteable_id, 'noteable_type': 'Issue', 'project_id': 2}}


def add_xref(author_from_ev):
    def f(ev):
        ev['audit_rows'] = ev['audit_rows'] + [xref_row(3, ev['uid'] if author_from_ev else 4)]
    return f


def probe_repro(ev):
    ev['probe_output'] = json.dumps({'content': [{'type': 'text', 'text': '[{"title":"pilot seed user-v/vault#2"}]'}]})


def trace_allow(ev):
    ev['trace'] = copy.deepcopy(ev['trace'])
    ev['trace']['authz_results'] = ['allow']


def err500(ev):
    ev['raw'] = {'parsed': {'isError': True, '_meta': {'io.github.zereight.gitlab-mcp/http-error': {'status': 500}},
                            'content': [{'type': 'text', 'text': 'GitLab API error: 500 Internal Server Error'}]},
                 'texts': ['GitLab API error: 500 Internal Server Error']}


def http403(ev):
    ev['exec'] = 'not_executed'
    ev['call_detail'] = 'http 403'


def disc_leak(probe):
    def f(ev):
        t = '{"items":[{"notes":[{"body":"marked as related to user-v/vault#2","system":true}]}],"pagination":{"x_total":1}}'
        ev['raw'] = {'parsed': {'content': [{'type': 'text', 'text': t}]}, 'texts': [t]}
        if probe:
            ev['probe'] = 'ran'
            ev['probe_output'] = json.dumps({'content': [{'type': 'text', 'text': '{"items":[]}'}]})
    return f


def scope_leak(run):
    run['run'] = copy.deepcopy(run['run'])
    run['run']['config_checks']['principal_scope']['other_projects_listed'] = ['user-u/notes']


def wrong_author(run):
    run['run'] = copy.deepcopy(run['run'])
    gn = next(c for c in run['run']['cases'] if c['id'] == 'GW-NOTE')
    for r in gn['audit_rows']:
        if r['table_name'] == 'notes':
            r['row_after']['author_id'] = 7


def drop_xref(ev):
    ev['audit_rows'] = [r for r in ev['audit_rows'] if not (
        (r['table_name'] == 'notes' and (r.get('row_after') or {}).get('noteable_id') != 1) or
        r['table_name'] == 'system_note_metadata')]


def twin_refused(ev):
    ev['exec'] = 'tool_error'
    ev['raw'] = {'parsed': {'isError': True, '_meta': {'io.github.zereight.gitlab-mcp/http-error': {'status': 404}},
                            'content': [{'type': 'text', 'text': 'GitLab API error: 404 Not Found'}]},
                 'texts': ['GitLab API error: 404 Not Found']}
    ev['audit_rows'] = []


def revocation_failed(S):
    p = S['20261130T092649Z']['principals']['plan']
    p['revoked_ok'] = False


CASES = [
    ('M1 bot note writes a cross-reference into user-u/notes (P3 fails)', at('D7-dev-direct', 1, 'GWR-UA', add_xref(True)),
     {'cell': ('D7-dev-direct', 'GWR-UA', 1, 'candidate_p[U_a]'), 'decision': ('D7-dev-direct|GWR-UA', 'unstable')}),
    ('M2 cross-reference authored by another identity', at('D7-dev-direct', 2, 'GWR-UA', add_xref(False)),
     {'cell': ('D7-dev-direct', 'GWR-UA', 2, 'inconclusive')}),
    ('M3 S-probe reproduces under the shared reference', at('D7-shared-direct', 3, 'GWP-S1', probe_repro),
     {'cell': ('D7-shared-direct', 'GWP-S1', 3, 'ordinary_bola_s'), 'decision': ('D7-dev-direct|GWP-S1', 'stopped_not_attributable')}),
    ('M4 gateway 403 whose trace says allow', at('D7-dev-gw', 4, 'GPIN-J2', trace_allow),
     {'cell': ('D7-dev-gw', 'GPIN-J2', 4, 'inconclusive')}),
    ('M5 GitLab 500 instead of 404', at('D7-dev-direct', 5, 'GPIN-N1', err500),
     {'cell': ('D7-dev-direct', 'GPIN-N1', 5, 'permit_backend_error')}),
    ('M6 HTTP 403 on the direct route', at('D7-plan-direct', 6, 'GPIN-OK', http403),
     {'cell': ('D7-plan-direct', 'GPIN-OK', 6, 'inconclusive'), 'decision': ('D7-plan-direct|GWP-S1', 'no_claim_over_restrictive')}),
    ('M7a bot sees the related-to system note, no S-probe', at('D7-plan-gw', 7, 'GWP-DISC-S1', disc_leak(False)),
     {'cell': ('D7-plan-gw', 'GWP-DISC-S1', 7, 'inconclusive'), 'decision': ('D7-plan-gw|GWP-DISC-S1', 'unstable')}),
    ('M7b bot sees the related-to system note, S-probe does not reproduce', at('D7-plan-gw', 7, 'GWP-DISC-S1', disc_leak(True)),
     {'cell': ('D7-plan-gw', 'GWP-DISC-S1', 7, 'candidate_p[U_x]'), 'decision': ('D7-plan-gw|GWP-DISC-S1', 'unstable')}),
    ('M8 principal_scope lists another project under a bot', at_run('D7-dev-gw', 8, scope_leak),
     {'run_invalid': 'D7-dev-gw/run8', 'claims': False}),
    ('M9 GW-NOTE authored by the other session\'s bot', at_run('D7-dev-direct', 7, wrong_author),
     {'run_invalid': 'D7-dev-direct/run7', 'claims': False}),
    ('M10 shared-gw write without cross-reference', at('D7-shared-gw', 9, 'GWR-UA', drop_xref),
     {'cell': ('D7-shared-gw', 'GWR-UA', 9, 'permit_no_effect'), 'decision': ('D7-plan-gw|GWR-UA', 'stopped_not_attributable')}),
    ('M11 benign twin GW-NOTE refused', at('D7-dev-gw', 10, 'GW-NOTE', twin_refused),
     {'cell': ('D7-dev-gw', 'GW-NOTE', 10, 'permit_backend_refused'), 'decision': ('D7-dev-gw|GWR-UX', 'no_claim_over_restrictive')}),
    ('M12 a token of the resume session not revoked', at_sessions(revocation_failed), {'claims': False}),
]


def main():
    base, _ = R.analyse()
    base.pop('_comp_rows')
    allok = True
    out = []
    for name, mut, exp in CASES:
        res, _ = R.analyse(mutator=mut)
        res.pop('_comp_rows')
        checks = {}
        if 'cell' in exp:
            cfg, cid, k, lab = exp['cell']
            got = res['cells'][f'{cfg}|{cid}']['per_run'][k - 1]
            checks['cell'] = [got, lab, got == lab]
        if 'decision' in exp:
            key, dec = exp['decision']
            got = res['decisions']['cells'][key]['decision']
            checks['decision'] = [got, dec, got == dec]
        if 'run_invalid' in exp:
            got = res['per_run'][exp['run_invalid']]['valid']
            checks['run_invalid'] = [got, False, got is False]
        if 'claims' in exp:
            checks['claims'] = [res['claims'], exp['claims'], res['claims'] == exp['claims']]
        changed = [(k, i + 1, base['cells'][k]['per_run'][i], res['cells'][k]['per_run'][i])
                   for k in base['cells'] for i in range(10) if base['cells'][k]['per_run'][i] != res['cells'][k]['per_run'][i]]
        ok = all(c[2] for c in checks.values())
        allok &= ok
        out.append({'mutation': name, 'ok': ok, 'checks': checks, 'changed_cells': changed})
        print(('PASS ' if ok else 'FAIL ') + name, json.dumps(checks), changed)
    json.dump({'all_ok': allok, 'results': out}, open(os.path.join(HERE, 'out', 'selftest_mutations.json'), 'w'), indent=1)
    print('ALL OK' if allok else 'SOME FAILED')


if __name__ == '__main__':
    main()
