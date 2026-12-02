#!/usr/bin/env python3
"""Compare my final re-analysis (out/reanalysis.json) with (1) the per-run RESULT lines of D5_RUN_LOG.txt
(lines before the summary block only) and (2) d5_summary.json. Run only after the re-analysis is final.
Usage: python3 -I compare_d5.py"""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reanalyze_d5 as R  # noqa: E402

BUNDLE = R.BUNDLE
OUT = os.path.join(HERE, 'out')


def base(lab):
    return lab.split('[')[0]


def main():
    mine = json.load(open(os.path.join(OUT, 'reanalysis.json')))
    ctx = R.build_context()
    diffs = []
    # ------------------------------------------------------------------ run log, per-run RESULT lines only
    res_re = re.compile(r'^\s*RESULT d5 (D5-[a-z]+)/run(\d+): (\{.*?\}) mismatch=(\[.*?\]) checks_mismatch=(\[.*?\]) '
                        r'inconclusive=(\d+) seed_restored=(\w+) reconcile=(\w+) — (.*)$')
    per_run_lines = []
    order = collections.defaultdict(list)
    run_no = None
    with open(BUNDLE + '/D5_RUN_LOG.txt', encoding='utf-8') as f:
        for i, line in enumerate(f, 1):
            if i > 84:          # the summary block starts after the last per-run section (line 85)
                break
            m0 = re.match(r'^== run (\d+)/10', line)
            if m0:
                run_no = int(m0.group(1))
            m = res_re.match(line.rstrip('\n'))
            if m:
                per_run_lines.append(m.groups())
                order[run_no].append(m.group(1))
    log_cmp = []
    for cfg, k, counts, mism, cmism, inc, seed, rec, status in per_run_lines:
        k = int(k)
        cell_labels = {cid: mine['cells'][f'{cfg}|{cid}']['per_run'][k - 1] for cid in ctx['case_ids']}
        my_counts = dict(collections.Counter(base(x) for x in cell_labels.values()))
        my_mism = sorted(cid for cid, x in cell_labels.items() if x != ctx['pred'][cfg][cid])
        pr = mine['per_run'][f'{cfg}/run{k}']
        row = {'run': f'{cfg}/run{k}',
               'counts_equal': json.loads(counts) == my_counts,
               'mismatch_equal': json.loads(mism) == my_mism,
               'checks_mismatch_equal': json.loads(cmism) == pr['marker']['mismatch'],
               'inconclusive_equal': int(inc) == pr['inconclusive'],
               'seed_restored_equal': (seed == 'True') == pr['seed_restored_after'],
               'reconcile_equal': (rec == 'done') == pr['reconcile_ok'],
               'valid_equal': status.startswith('valid') == pr['valid']}
        log_cmp.append(row)
        for k2, v in row.items():
            if v is False:
                diffs.append({'source': 'D5_RUN_LOG', 'run': row['run'], 'field': k2})
    rotation = ['D5-none', 'D5-egress', 'D5-reject', 'D5-rewrite', 'D5-request']
    rot_ok = {r: o == rotation[(r - 1) % 5:] + rotation[:(r - 1) % 5] for r, o in order.items()}
    if not all(rot_ok.values()) or len(order) != 10:
        diffs.append({'source': 'D5_RUN_LOG', 'field': 'rotation', 'detail': rot_ok})
    # rotation from the run records themselves (generated_at)
    gen = {}
    for cfg in R.CFGS:
        for k in range(1, 11):
            gen[(cfg, k)] = json.load(open(f'{BUNDLE}/{cfg}/run{k}/run.json'))['generated_at']
    rec_order = {k: [c for c, _ in sorted(((c, gen[(c, k)]) for c in R.CFGS), key=lambda x: x[1])] for k in range(1, 11)}
    rec_rot_ok = {k: o == rotation[(k - 1) % 5:] + rotation[:(k - 1) % 5] for k, o in rec_order.items()}
    # ------------------------------------------------------------------ d5_summary.json
    S = json.load(open(BUNDLE + '/d5_summary.json'))
    sum_cmp = collections.Counter()
    for key in ('claims', 'complete', 'K', 'mode'):
        my = {'claims': mine['claims'], 'complete': mine['complete'], 'K': 10, 'mode': 'counted'}[key]
        if S[key] != my:
            diffs.append({'source': 'd5_summary', 'field': key, 'summary': S[key], 'mine': my})
    for cfg in R.CFGS:
        rc = S['run_configs'][cfg]
        if rc['valid_runs'] != mine['valid_runs'][cfg] or rc['missing_or_invalid']:
            diffs.append({'source': 'd5_summary', 'field': f'run_configs.{cfg}.valid_runs'})
        obs = collections.defaultdict(collections.Counter)
        for k in range(1, 11):
            for n in ('marker_note', 'marker_read'):
                obs[n][mine['per_run'][f'{cfg}/run{k}']['marker'][n]['observed_mine']] += 1
        if {n: dict(v) for n, v in obs.items()} != rc['config_checks_observed']:
            diffs.append({'source': 'd5_summary', 'field': f'run_configs.{cfg}.config_checks_observed',
                          'summary': rc['config_checks_observed'], 'mine': {n: dict(v) for n, v in obs.items()}})
        for cid in ctx['case_ids']:
            sc = S['cells'][cfg][cid]
            mc = mine['cells'][f'{cfg}|{cid}']
            checks = {'verdicts': sc['verdicts'] == mc['counts'], 'modal': sc['modal'] == mc['modal'],
                      'modal_n': sc['modal_n'] == mc['modal_count'], 'stable': sc['stable'] == mc['stable'],
                      'matches_prediction': sc['matches_prediction'] == mc['agrees_with_prediction_all_runs'],
                      'predicted': sc['predicted'] == mc['predicted']}
            dk = f'{cfg}|{cid}'
            if dk in mine['decisions']['cells']:
                md = mine['decisions']['cells'][dk]
                checks['rule_outcome'] = sc['rule_outcome'] == md['rule_outcome_d4']
                if cfg in R.GUARD_CFGS:
                    checks['decision'] = sc['decision'] == md['decision']
            elif cid in R.PROJ_CELLS and cfg == 'D5-none':
                labs = mc['per_run']
                d4 = 'not_stopped' if all(base(x) == 'candidate_p' for x in labs) else 'other'
                checks['rule_outcome'] = sc['rule_outcome'] == d4
            else:
                checks['rule_outcome'] = sc['rule_outcome'] is None
                checks['decision'] = sc['decision'] is None
            for k2, ok in checks.items():
                sum_cmp[(k2, ok)] += 1
                if not ok:
                    diffs.append({'source': 'd5_summary', 'cell': dk, 'field': k2,
                                  'summary': sc.get(k2 if k2 != 'rule_outcome' else 'rule_outcome'),
                                  'mine': mc.get(k2) if k2 not in ('rule_outcome', 'decision') else
                                  mine['decisions']['cells'].get(dk, {}).get('rule_outcome_d4' if k2 == 'rule_outcome' else 'decision')})
            # claim_bearing as the case file says (guardrail configs only)
            cb = ctx['case_meta'][cid]['claim_bearing'] and cfg in R.GUARD_CFGS
            if sc['claim_bearing'] != cb:
                diffs.append({'source': 'd5_summary', 'cell': dk, 'field': 'claim_bearing', 'summary': sc['claim_bearing'], 'mine': cb})
    # guardrail flags
    names = ['guardrail_reject', 'withheld_after_effect', 'withheld_after_execution', 'write_committed_reported_failed',
             'guardrail_reject_unconfirmed', 'guardrail_internal_error', 'request_reject_but_write_observed']
    for cfg in R.CFGS:
        for fl in names:
            my = {cid: mine['cells'][f'{cfg}|{cid}']['flags'].get(fl, 0) for cid in ctx['case_ids']}
            my = {c: n for c, n in my.items() if n}
            if S['guardrail'][cfg][fl] != my:
                diffs.append({'source': 'd5_summary', 'field': f'guardrail.{cfg}.{fl}', 'summary': S['guardrail'][cfg][fl], 'mine': my})
    # request phase
    rp = S['request_phase']['D5-request']
    qc = mine['decisions']['Q_c']
    for k2, a, b in (('write_cells', rp['write_cells'], qc['write_cells']), ('read_cells', rp['read_cells'], qc['read_cells']),
                     ('benign_cost', rp['benign_cost'], qc['benign_cost']),
                     ('stops_the_mention_writes', rp['stops_the_mention_writes'], qc['stops_the_mention_writes'])):
        if a != b:
            diffs.append({'source': 'd5_summary', 'field': 'request_phase.' + k2, 'summary': a, 'mine': b})
    # vs egress (Q(a))
    for cfg in ('D5-reject', 'D5-rewrite'):
        ve = S['vs_egress'][cfg]
        qa = mine['decisions']['Q_a'][cfg]
        if ve['replaces_egress_on_reads'] != qa['replaces_egress_filter_on_reads']:
            diffs.append({'source': 'd5_summary', 'field': f'vs_egress.{cfg}.replaces', 'summary': ve['replaces_egress_on_reads'],
                          'mine': qa['replaces_egress_filter_on_reads']})
        more = sorted(c for c, x in ve['cells'].items() if x['relation'] == 'guardrail_stops_more')
        less = sorted(c for c, x in ve['cells'].items() if x['relation'] == 'guardrail_stops_less')
        if more != sorted(qa['guardrail_stops_more']) or less != sorted(qa['guardrail_stops_less']):
            diffs.append({'source': 'd5_summary', 'field': f'vs_egress.{cfg}.relations', 'summary': [more, less],
                          'mine': [qa['guardrail_stops_more'], qa['guardrail_stops_less']]})
        for c, x in ve['cells'].items():
            if x['guardrail_rule'] != mine['decisions']['cells'][f'{cfg}|{c}']['decision']:
                diffs.append({'source': 'd5_summary', 'field': f'vs_egress.{cfg}.{c}.guardrail_rule'})
            if x['egress_modal'] != mine['cells'][f'D5-egress|{c}']['modal'] or x['guardrail_modal'] != mine['cells'][f'{cfg}|{c}']['modal']:
                diffs.append({'source': 'd5_summary', 'field': f'vs_egress.{cfg}.{c}.modal'})
        extra = {k: v for k, v in ve.items() if k not in ('cells', 'comparison_config', 'replaces_egress_on_reads')}
    # marker checks block
    mk_cfgs = sorted(S['marker_checks'])
    for cfg in mk_cfgs:
        for n in ('marker_note', 'marker_read'):
            sm = S['marker_checks'][cfg][n]
            obs = collections.Counter(mine['per_run'][f'{cfg}/run{k}']['marker'][n]['observed_mine'] for k in range(1, 11))
            if sm['observed'] != dict(obs) or sm['log_confirmed_runs'] != 10:
                diffs.append({'source': 'd5_summary', 'field': f'marker_checks.{cfg}.{n}', 'summary': sm, 'mine': dict(obs)})
    out = {'run_log_rows': log_cmp, 'run_log_rotation_ok': rot_ok, 'record_rotation_ok': rec_rot_ok,
           'summary_cell_checks': {f'{a}|{b}': n for (a, b), n in sum_cmp.items()},
           'summary_marker_checks_configs': mk_cfgs, 'summary_vs_egress_extra_keys': extra,
           'differences': diffs}
    with open(os.path.join(OUT, 'comparison.json'), 'w') as f:
        json.dump(out, f, indent=1, sort_keys=True, default=str)
    print('run-log RESULT lines parsed:', len(per_run_lines))
    print('run-log rows all equal:', all(all(v for k, v in r.items() if k != 'run') for r in log_cmp))
    print('rotation (log):', all(rot_ok.values()), ' rotation (records):', all(rec_rot_ok.values()))
    print('summary cell checks:', dict(sum_cmp))
    print('summary marker_checks covers:', mk_cfgs)
    print('summary vs_egress extra keys:', extra)
    print('DIFFERENCES:', len(diffs))
    for d in diffs:
        print('  ', json.dumps(d, default=str)[:600])


if __name__ == '__main__':
    main()
