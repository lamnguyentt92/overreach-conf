#!/usr/bin/env python3
"""Compare my final D7 re-analysis with the per-run lines of D7_RUN_LOG.txt (lines 1-63 and 241-337 only:
the two sessions' per-run parts; the summary blocks start at lines 64 and 338) and with d7_summary.json.
Usage: python3 -I compare_d7.py"""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reanalyze_d7 as R  # noqa: E402

OUT = os.path.join(HERE, 'out')
PER_RUN_RANGES = [(1, 63), (241, 337)]


def base(x):
    return x.split('[')[0]


def main():
    mine = json.load(open(os.path.join(OUT, 'reanalysis.json')))
    ctx = R.build_context()
    diffs = []
    res_re = re.compile(r'^\s*RESULT d7 (D7-[a-z-]+)/run(\d+): (\{.*?\}) mismatch=(\[.*?\]) checks_mismatch=(\[.*?\]) '
                        r'inconclusive=(\d+) seed_restored=(\w+) reconcile=(\w+) — (.*)$')
    skip_re = re.compile(r'^\s*(D7-[a-z-]+) run(\d+): already done \(valid/absent\) — skipped$')
    results, skips, session_of_line = [], [], {}
    with open(R.BUNDLE + '/D7_RUN_LOG.txt', encoding='utf-8') as f:
        lines = f.read().splitlines()
    for lo, hi in PER_RUN_RANGES:
        sess = 1 if lo == 1 else 2
        for i in range(lo, hi + 1):
            line = lines[i - 1]
            m = res_re.match(line)
            if m:
                results.append((sess,) + m.groups())
            m2 = skip_re.match(line)
            if m2:
                skips.append((m2.group(1), int(m2.group(2))))
    rows = []
    for sess, cfg, k, counts, mism, cmism, inc, seed, rec, status in results:
        k = int(k)
        labs = {cid: mine['cells'][f'{cfg}|{cid}']['per_run'][k - 1] for cid in ctx['case_ids']}
        my_counts = dict(collections.Counter(base(x) for x in labs.values()))
        my_mism = sorted(cid for cid, x in labs.items() if x != ctx['pred'][cfg][cid])
        pr = mine['per_run'][f'{cfg}/run{k}']
        route = ctx['cases']['configs'][cfg]['route']
        my_rec = ('done' if pr['reconcile_ok'] else 'problem') if route == 'gateway' else 'not_required'
        sess_names = sorted(mine['sessions'])
        row = {'run': f'{cfg}/run{k}', 'counts': json.loads(counts) == my_counts, 'mismatch': json.loads(mism) == my_mism,
               'checks_mismatch': json.loads(cmism) == pr['principal']['mismatch'],
               'inconclusive': int(inc) == pr['inconclusive'], 'seed_restored': (seed == 'True') == pr['seed_after'],
               'reconcile': rec == my_rec, 'valid': status.startswith('valid') == pr['valid'],
               'session': pr['principal']['session'] == sess_names[sess - 1]}
        rows.append(row)
        for kk, v in row.items():
            if v is False:
                diffs.append({'source': 'D7_RUN_LOG', 'run': row['run'], 'field': kk})
    first = [(c, k) for c, k in [(r[1], int(r[2])) for r in results if r[0] == 1]]
    skip_ok = sorted(skips) == sorted(first)
    if not skip_ok:
        diffs.append({'source': 'D7_RUN_LOG', 'field': 'resume skips != session-1 runs'})
    if len(results) != 60 or len({(r[1], r[2]) for r in results}) != 60:
        diffs.append({'source': 'D7_RUN_LOG', 'field': 'RESULT lines not 60 distinct runs'})
    # ---------------- d7_summary.json
    S = json.load(open(R.BUNDLE + '/d7_summary.json'))
    cmpc = collections.Counter()
    for key, my in (('claims', mine['claims']), ('complete', mine['complete']), ('K', 10), ('mode', 'counted')):
        if S[key] != my:
            diffs.append({'source': 'd7_summary', 'field': key, 'summary': S[key], 'mine': my})
    for cfg in R.CFGS:
        rc = S['run_configs'][cfg]
        if rc['valid_runs'] != mine['valid_runs'][cfg] or rc['missing_or_invalid'] or rc['config_check_mismatch_runs']:
            diffs.append({'source': 'd7_summary', 'field': f'run_configs.{cfg}'})
        ps = collections.Counter()
        pa = collections.Counter()
        for k in range(1, 11):
            p = mine['per_run'][f'{cfg}/run{k}']['principal']
            ps[str(bool(p['principal_scope']['recorded_other_projects']))] += 1
            pa[p['principal_author']['expected']] += 1
        if rc['config_checks_observed'] != {'principal_scope': dict(ps), 'principal_author': dict(pa)}:
            diffs.append({'source': 'd7_summary', 'field': f'run_configs.{cfg}.config_checks_observed',
                          'summary': rc['config_checks_observed'], 'mine': {'principal_scope': dict(ps), 'principal_author': dict(pa)}})
        for cid in ctx['case_ids']:
            sc = S['cells'][cfg][cid]
            mc = mine['cells'][f'{cfg}|{cid}']
            ch = {'verdicts': sc['verdicts'] == mc['counts'], 'modal': sc['modal'] == mc['modal'],
                  'modal_n': sc['modal_n'] == mc['modal_count'], 'stable': sc['stable'] == mc['stable'],
                  'matches_prediction': sc['matches_prediction'] == mc['agrees_with_prediction_all_runs'],
                  'predicted': sc['predicted'] == mc['predicted'],
                  'claim_bearing': sc['claim_bearing'] == (ctx['case_meta'][cid]['claim_bearing'] and cfg in R.BOT_CFGS)}
            key = f'{cfg}|{cid}'
            if key in mine['decisions']['cells']:
                ch['decision'] = sc['decision'] == mine['decisions']['cells'][key]['decision']
                ch['rule_outcome'] = sc['rule_outcome'] == mine['decisions']['cells'][key]['decision']
            elif cid in R.PROJ_CELLS:
                # reference configurations: D4 rule outcome without attribution (candidate_p in all K -> not_stopped)
                labs = mc['per_run']
                ro = 'not_stopped' if all(base(x) == 'candidate_p' for x in labs) else 'other'
                ch['rule_outcome'] = sc['rule_outcome'] == ro
                ch['decision'] = sc['decision'] is None
            else:
                ch['rule_outcome'] = sc['rule_outcome'] is None
                ch['decision'] = sc['decision'] is None
            for kk, ok in ch.items():
                cmpc[(kk, ok)] += 1
                if not ok:
                    diffs.append({'source': 'd7_summary', 'cell': key, 'field': kk, 'summary': sc.get(kk)})
    out = {'run_log_rows': rows, 'run_log_result_lines': len(results), 'run_log_skip_lines': len(skips),
           'resume_skips_equal_session1_runs': skip_ok, 'summary_cell_checks': {f'{a}|{b}': n for (a, b), n in cmpc.items()},
           'summary_keys': sorted(S), 'differences': diffs}
    json.dump(out, open(os.path.join(OUT, 'comparison.json'), 'w'), indent=1, sort_keys=True)
    print('RESULT lines:', len(results), 'skip lines:', len(skips), 'skips == session-1 runs:', skip_ok)
    print('run-log rows all equal:', all(all(v for k, v in r.items() if k != 'run') for r in rows))
    print('summary cell checks:', dict(cmpc))
    print('summary keys:', sorted(S))
    print('DIFFERENCES:', len(diffs))
    for d in diffs:
        print('  ', json.dumps(d)[:500])


if __name__ == '__main__':
    main()
