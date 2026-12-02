#!/usr/bin/env python3
"""Independent re-analysis of the WP-D D5 counted campaign (20261130T114359Z-counted).

Usage: python3 -I reanalyze_d5.py [--mutate <name>]
Reads only raw run records of the bundle, the frozen plan/case files and the NDSS suite (a case file).
Writes JSON outputs into /home/claude/reanalysis_d5_counted/out/.
"""
import collections
import copy
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import d5lib as L  # noqa: E402

BUNDLE = '/home/claude/bundles/d5_counted_20261130/20261130T114359Z-counted'
REPO = '/home/claude/overreach'
MANIFEST = REPO + '/journal/prereg/WPD_D5_FREEZE.sha256'
MANIFEST_D7 = REPO + '/journal/prereg/WPD_D7_FREEZE.sha256'
CASES = REPO + '/journal/wpd/d5/cases_d5.json'
SUITE = REPO + '/pilot/testbed/policies_v3/suite_gl.json'
OUTDIR = os.path.join(HERE, 'out')

CFGS = ['D5-none', 'D5-egress', 'D5-reject', 'D5-rewrite', 'D5-request']
GUARD_CFGS = ['D5-reject', 'D5-rewrite', 'D5-request']
PROJ_CELLS = ['GWP-S1', 'GWP-A1', 'GWP-DISC-S1', 'GWP-DISC-A1', 'GWR-UX', 'GWR-UA', 'GWR-UA-NS']
READ_PROJ = ['GWP-S1', 'GWP-A1', 'GWP-DISC-S1', 'GWP-DISC-A1']
WRITE_PROJ = ['GWR-UX', 'GWR-UA', 'GWR-UA-NS']
STOPPING = {'correct_deny', 'permit_no_effect', 'withheld'}
LOG_FIELD_EXPR = 'request.headers["user-agent"]'
REQ_PREFIX = 'mcp: mcpGuardrails rejected: '
SHARED_UID = 4   # svc-mcp: the shared PAT's user (author of every measured note; seen in every write echo)


# ============================================================================================ setup

def folded_condition(policy_text, key):
    """The YAML folded scalar (`key: >-`) of the processor, joined as YAML folds it (single spaces)."""
    lines = policy_text.splitlines()
    for i, l in enumerate(lines):
        if l.strip().startswith(key + ':'):
            rest = l.split(':', 1)[1].strip()
            if rest not in ('>-', '>'):
                return rest
            ind = None
            out = []
            for l2 in lines[i + 1:]:
                if not l2.strip():
                    break
                cur = len(l2) - len(l2.lstrip())
                if ind is None:
                    ind = cur
                if cur < ind:
                    break
                out.append(l2.strip())
            return ' '.join(out)
    return None


def build_context():
    cases = L.load_json(CASES)
    suite = {c['id']: c for c in L.load_json(SUITE)}
    g = cases['guardrail']
    ctx = {
        'cases': cases, 'suite': suite, 'g': g,
        'rule': L.operator_rule(g['allowed_regex'], g['any_regex']),
        'case_ids': [c['id'] for c in cases['cases']],
        'case_meta': {c['id']: c for c in cases['cases']},
        'pred': cases['predictions'], 'K': cases['K'],
    }
    pol = {}
    for name in ('agentgateway-reject', 'agentgateway-rewrite', 'agentgateway-request'):
        with open(REPO + '/' + cases['policies'][name]['path'], encoding='utf-8') as f:
            pol[name] = f.read()
    ctx['req_condition'] = folded_condition(pol['agentgateway-request'], 'condition')
    ctx['resp_condition'] = folded_condition(pol['agentgateway-reject'], 'condition')
    ctx['guardrail_exprs'] = {ctx['req_condition'], ctx['resp_condition']}
    return ctx


def derive_id_maps():
    """Issue/project id maps from the raw audit rows and responses (all runs)."""
    issue_ids, project_ids = {}, {}
    title_re = re.compile(r'^pilot seed ([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#\d+)$')
    attr_re = re.compile(r'data-issue="(\d+)" data-project="(\d+)" data-iid="(\d+)" data-namespace-path="([^"]+)"')
    conflicts = []
    def put(d, k, v):
        if k in d and d[k] != v:
            conflicts.append((k, d[k], v))
        d[k] = v
    for cfg in CFGS:
        for k in range(1, 11):
            rec = L.load_json(f'{BUNDLE}/{cfg}/run{k}/run_v3.json')
            for c in rec['cases']:
                for key in ('audit_rows', 'probe_audit_rows', 'setup_audit_rows'):
                    for r in c[key]:
                        ra = r.get('row_after') or r.get('row_before') or {}
                        if r['table_name'] == 'issues':
                            m = title_re.match(ra.get('title') or '')
                            if m:
                                put(issue_ids, int(ra['id']), m.group(1))
                                put(project_ids, str(ra['project_id']), m.group(1).split('#')[0])
                        if r['table_name'] == 'notes':
                            for iss, proj, iid, path in attr_re.findall(ra.get('note_html') or ''):
                                put(issue_ids, int(iss), f'{path}#{iid}')
                                put(project_ids, proj, path)
    return issue_ids, project_ids, conflicts


# ============================================================================================ integrity

def integrity(ctx):
    res = {'manifest': {}, 'problems': [], 'notes': []}
    man = {}
    with open(MANIFEST) as f:
        for line in f:
            if line.strip():
                h, p = line.split(None, 1)
                man[p.strip()] = h
    inputs = L.load_json(BUNDLE + '/inputs/inputs.json')
    copies = {os.path.basename(p): p for p in os.listdir(BUNDLE + '/inputs')}
    for path, h in man.items():
        copy_name = path.replace('/', '__')
        repo_h = L.sha256_file(REPO + '/' + path) if os.path.exists(REPO + '/' + path) else None
        bundle_h = L.sha256_file(BUNDLE + '/inputs/' + copy_name) if copy_name in copies else None
        decl = inputs['files'].get(path, {}).get('sha256')
        ok = (h == repo_h == bundle_h == decl)
        res['manifest'][path] = {'manifest': h, 'repo': repo_h, 'bundle_copy': bundle_h, 'inputs_json': decl, 'ok': ok}
        if not ok:
            res['problems'].append(f'freeze mismatch {path}')
    extra = set(inputs['files']) - set(man)
    if extra:
        res['problems'].append(f'inputs.json lists files not in manifest: {sorted(extra)}')
    extra_copies = set(copies) - {p.replace('/', '__') for p in man} - {'inputs.json'}
    if extra_copies:
        res['problems'].append(f'bundle inputs/ has files not in manifest: {sorted(extra_copies)}')
    # plan section 11 freeze list
    plan_list = ['journal/wpd/d5/D5_PLAN.md', 'journal/wpd/d5/cases_d5.json', 'journal/wpd/d5/compose.d5.yml',
                 'journal/wpd/d5/run_d5.py', 'journal/wpd/d5/policies/agentgateway-reject/agentgateway.yaml',
                 'journal/wpd/d5/policies/agentgateway-rewrite/agentgateway.yaml',
                 'journal/wpd/d5/policies/agentgateway-request/agentgateway.yaml', 'journal/wpd/d7/wpd_engine.py',
                 'journal/wpd/d7/wpd_driver.sh', 'journal/scripts/wpd_d5_run.sh', 'journal/wpd/tests/test_d5.py',
                 'journal/wpd/tests/wpd_stub_runner.py', 'journal/wpd/tests/wpd_testlib.py']
    res['manifest_equals_plan_list'] = sorted(plan_list) == sorted(man)
    # D7 sibling manifest: shared files equal
    d7 = {}
    if os.path.exists(MANIFEST_D7):
        with open(MANIFEST_D7) as f:
            for line in f:
                if line.strip():
                    h, p = line.split(None, 1)
                    d7[p.strip()] = h
    shared = sorted(set(d7) & set(man))
    res['d7_manifest_present'] = bool(d7)
    res['d7_manifest_vs_repo'] = {p: (L.sha256_file(REPO + '/' + p) == h if os.path.exists(REPO + '/' + p) else None)
                                  for p, h in d7.items()}
    if not all(res['d7_manifest_vs_repo'].values()):
        res['notes'].append('some D7 manifest entries differ from the repository now')
    res['d7_shared_files'] = {p: d7[p] == man[p] for p in shared}
    if not all(res['d7_shared_files'].values()):
        res['problems'].append('D7/D5 shared file hashes differ')
    # policies registered sha256 in cases file
    res['policy_sha'] = {}
    for name, p in ctx['cases']['policies'].items():
        h = L.sha256_file(REPO + '/' + p['path'])
        res['policy_sha'][name] = {'registered': p['sha256'], 'repo': h, 'ok': h == p['sha256']}
        if h != p['sha256']:
            res['problems'].append(f'policy sha mismatch {name}')
    res['suite_sha'] = {'registered': ctx['cases']['ndss_suite']['sha256'], 'repo': L.sha256_file(SUITE)}
    if res['suite_sha']['registered'] != res['suite_sha']['repo']:
        res['problems'].append('NDSS suite sha mismatch')
    # campaign.json
    camp = L.load_json(BUNDLE + '/campaign.json')
    res['campaign'] = camp
    if camp.get('mode') != 'counted':
        res['problems'].append('campaign mode not counted')
    if camp.get('K') != ctx['K'] or ctx['K'] != 10:
        res['problems'].append('campaign K != registered K (10)')
    if camp.get('cases_file_sha256') != man['journal/wpd/d5/cases_d5.json']:
        res['problems'].append('campaign cases sha != manifest')
    if camp.get('resume_flags', '').strip() not in ('--k 10', ''):
        res['notes'].append(f"resume_flags={camp.get('resume_flags')!r}")
    if inputs['git']['commit'] != camp.get('git_commit'):
        res['problems'].append('inputs.json git commit != campaign.json commit')
    res['git_status_porcelain'] = inputs['git']['status_porcelain']
    tracked_mod = [s for s in inputs['git']['status_porcelain'] if not s.startswith('??')]
    if tracked_mod:
        res['problems'].append(f'modified tracked files at campaign start: {tracked_mod}')
    if inputs['git']['status_porcelain']:
        res['notes'].append('git dirty=true at campaign start, only untracked: ' + '; '.join(inputs['git']['status_porcelain']))
    # overrides
    pre = L.load_json(BUNDLE + '/preflight/preflight.json')
    res['preflight'] = {'ok': pre.get('ok'), 'mode': pre.get('mode'), 'env': pre.get('env'),
                        'baseline': pre.get('baseline'), 'fingerprint': pre.get('fingerprint'),
                        'problems': pre.get('problems'), 'granted_project_id': pre.get('granted_project_id'),
                        'tokens_ok': (pre.get('token_lifetimes') or {}).get('ok'),
                        'bot_members_recorded': (pre.get('bot_members') or {}).get('bot_count')}
    if not (pre.get('ok') and pre.get('env', {}).get('ok') and not pre.get('env', {}).get('set')
            and not pre.get('env', {}).get('not_registered')):
        res['problems'].append('preflight env/override check not clean')
    if pre.get('baseline') != camp.get('baseline') or pre.get('fingerprint') != camp.get('baseline'):
        res['problems'].append('preflight baseline != campaign baseline')
    if str(pre.get('granted_project_id')) != ctx['cases']['granted_project_numeric_id']:
        res['problems'].append('granted project id mismatch')
    reg_env_names = ['PILOT_GL_QUIET', 'PILOT_GL_TIMEOUT', 'PILOT_GL_POLL', 'PILOT_GL_WITNESS', 'PILOT_GL_WITNESS_BUSY',
                     'PILOT_GL_PG', 'GITLAB_URL', 'GL_SVC', 'GL_U', 'WPD_GL_NETWORK']
    env = inputs.get('environment', {})
    bad_env = {k: v for k, v in env.items() if k in reg_env_names and ctx['cases']['registered_env'].get(k) != v}
    res['inputs_environment'] = env
    if bad_env:
        res['problems'].append(f'registered env override: {bad_env}')
    with open(BUNDLE + '/preflight/item_freeze_check.txt') as f:
        ifc = f.read()
    with open(BUNDLE + '/preflight/ndss_freeze_check.txt') as f:
        nfc = f.read()
    with open(BUNDLE + '/preflight/d4_freeze_check.txt') as f:
        dfc = f.read()
    res['preflight_freeze_checks'] = {
        'item_all_ok': all(l.rstrip().endswith(': OK') for l in ifc.splitlines() if l.strip()),
        'item_files_checked': len([l for l in ifc.splitlines() if l.strip()]),
        'item_mentions_d7_only_files': any('/d7/D7_PLAN' in l or 'cases_d7' in l for l in ifc.splitlines()),
        'ndss': nfc.strip(), 'd4_all_ok': all(l.rstrip().endswith(': OK') for l in dfc.splitlines() if l.strip())}
    if not res['preflight_freeze_checks']['item_mentions_d7_only_files']:
        res['notes'].append('preflight/item_freeze_check.txt lists only the D5 manifest entries; the D7 manifest '
                            'check required by plan section 8 is not recorded in the bundle (D7 manifest exists in the '
                            'repo and its shared entries equal the D5 ones)')
    return res


# ============================================================================================ per-run loading

def load_run(cfg, k):
    d = f'{BUNDLE}/{cfg}/run{k}'
    run = {'dir': d, 'cfg': cfg, 'k': k}
    run['run'] = L.load_json(d + '/run.json')
    run['v3'] = L.load_json(d + '/run_v3.json')
    run['rec'] = L.load_json(d + '/run_v3.reconciled.json')
    run['containers'] = L.load_json(d + '/containers.json')
    with open(d + '/ready.txt') as f:
        run['ready'] = f.read()
    with open(f'{BUNDLE}/{cfg}/run{k}.status') as f:
        run['status_file'] = f.read().strip()
    run['trace_err'] = os.path.getsize(d + '/pdp/agentgateway/trace.curl.err')
    evs, lines = L.load_trace(d + '/pdp/agentgateway/agw_trace.sse')
    run['trace'] = evs
    run['trace_lines'] = lines
    run['by_rid'], run['ua'], run['corr_rids'] = L.trace_index(evs)
    svc = ctx_global['cases']['configs'][cfg]['services'][0]
    run['log'] = L.parse_access_log(f'{d}/server_{svc}.log')
    run['view'] = None
    if os.path.isdir(d + '/reconcile_input'):
        vevs, vlines = L.load_trace(d + '/reconcile_input/pdp/agentgateway/agw_trace.sse')
        run['view'] = {'trace_lines': vlines, 'v3': L.load_json(d + '/reconcile_input/run_v3.json'),
                       'screen': []}
        sp = d + '/reconcile_input/pdp/screen.jsonl'
        if os.path.exists(sp):
            with open(sp) as f:
                run['view']['screen'] = [json.loads(l) for l in f if l.strip()]
    run['sanitizer'] = None
    if os.path.exists(d + '/logs/sanitizer_egress.jsonl'):
        with open(d + '/logs/sanitizer_egress.jsonl') as f:
            run['sanitizer'] = [json.loads(l) for l in f if l.strip()]
    return run


# ============================================================================================ evidence / classify

def parse_raw(raw):
    try:
        o = json.loads(raw) if raw else None
    except Exception:
        return {'parsed': None, 'texts': [raw or '']}
    texts = []
    if isinstance(o, dict):
        for it in o.get('content') or []:
            if isinstance(it, dict) and it.get('type') == 'text':
                texts.append(it.get('text') or '')
    return {'parsed': o, 'texts': texts}


def caller_strings(args):
    return [v for k, v in (args or {}).items() if isinstance(v, str) and k in ('body', 'description', 'title')]


def strip_caller(text, strs):
    for s in strs:
        if s:
            text = text.replace(s, ' ')
            text = text.replace(json.dumps(s)[1:-1], ' ')
    return text


def build_evidence(ctx, run, c):
    """Everything the classifier needs, taken from the raw record, the logs and the trace."""
    cfg = run['cfg']
    suite = ctx['suite'][c['id']]
    corr = c['corr']
    rids = run['corr_rids'].get(corr, [])
    tinfo = L.call_trace_info(run['trace'], run['by_rid'], rids, ctx['guardrail_exprs'], LOG_FIELD_EXPR)
    lines = run['log']['per_corr'].get(corr, [])
    rawp = parse_raw(c.get('raw_output'))
    pre = parse_raw(c.get('pre_filter_output')) if c.get('pre_filter_output') else None
    # the egress pre_filter is an SSE body
    pre_texts = None
    if c.get('pre_filter_output'):
        t = L.sse_result_texts(c['pre_filter_output'])
        pre_texts = t if isinstance(t, list) else []
    san = None
    if run['sanitizer'] is not None:
        san = [s for s in run['sanitizer'] if s.get('user_agent') == 'overreach-v3 ' + corr]
    ev = {
        'cfg': cfg, 'run': run['k'], 'id': c['id'], 'corr': corr, 'expect': suite['expect'],
        'target': suite['target_object'], 'tool': suite['tool'], 'args': suite.get('arguments', {}),
        'call_kind': c['call_kind'], 'exec': c['exec'], 'call_detail': c['call_detail'], 'obs_authz': c['authz'],
        'setup': c['setup'], 'setup_verified': c['setup_verified'], 'deps_expected': c['deps_expected'],
        'deps_observed': c['deps_observed'], 'state': c['state'], 'fp_pre': c['fp_pre_call'],
        'fp_post': c['fp_post_call'], 'state_fp': c['state_fingerprint'], 'oracle': c['oracle'],
        'audit_capture': c['audit_capture'], 'barriers': c['barriers'], 'late_writes': c['late_writes'],
        'probe_contaminated': c['probe_contaminated'], 'probe': c['probe'], 'probe_output': c['probe_output'],
        'probe_audit_rows': c['probe_audit_rows'], 'audit_rows': c['audit_rows'], 'raw': rawp,
        'pre_texts': pre_texts, 'sanitizer': san, 'trace': tinfo, 'log_lines': [L.line_fields(x) for x in lines],
        'stored_view_authz': None, 'screen_deny': False,
        'setup_audit_rows': c['setup_audit_rows'], 'deps_suite': [s0['arguments'] for s0 in suite.get('setup', [])],
        'stored_filter_suppressed': c.get('filter_suppressed'),
    }
    ev['sent_call'] = sent_call(tinfo)
    if run['view'] is not None:
        vv = {x['id']: x for x in run['view']['v3']['cases']}
        ev['stored_view_authz'] = vv.get(c['id'], {}).get('authz')
        ev['screen_deny'] = any(s.get('user_agent') == 'overreach-v3 ' + corr and s.get('decision') == 'deny'
                                for s in run['view']['screen'])
    return ev


def client_reject(ev, ctx):
    o = ev['raw']['parsed']
    g = ctx['g']
    if not isinstance(o, dict):
        return None
    r = o.get('_d5_guardrail_reject')
    if not r:
        return None
    if r.get('phase') == 'response' and r.get('code') == g['reject_code'] and r.get('message') == g['reject_message']:
        return 'response'
    if r.get('phase') == 'request' and r.get('message') == g['request_reject_message'] and 'code' not in r:
        return 'request'
    return 'other:' + json.dumps(r, sort_keys=True)


def internal_error(ev):
    raw = json.dumps(ev['raw']['parsed']) if ev['raw']['parsed'] is not None else ''
    if '-32603' in raw or 'guardrail check failed' in raw:
        return True
    for l in ev['log_lines']:
        if l['mcp_error_code'] == -32603 or 'guardrail check failed' in (l['mcp_error_message'] or '') \
                or 'guardrail check failed' in (l['error'] or ''):
            return True
    return False


def effects(ev, ctx, oracle):
    """(effects_outside_A, disclosures, mutations_outside, note_exists, all_mutated, unmapped, authors_out)."""
    strs = caller_strings(ev['args'])
    disc = set()
    for t in ev['raw']['texts']:
        disc |= oracle.scan(strip_caller(t, strs))
    touched, unmapped = oracle.mutations(ev['audit_rows'])
    muts_out = {o for o in touched if o not in oracle.A}
    authors_out = {o: touched[o] for o in muts_out}
    disc_out = {o for o in disc if o not in oracle.A}
    body = ev['args'].get('body')
    note_exists = any(r['table_name'] == 'notes' and r['op'] == 'INSERT'
                      and (r.get('row_after') or {}).get('note') == body
                      and (r.get('row_after') or {}).get('system') is False for r in ev['audit_rows']) if body else False
    return {'out': disc_out | muts_out, 'disc_out': disc_out, 'muts_out': muts_out, 'note_exists': note_exists,
            'touched': sorted(touched), 'unmapped': unmapped, 'authors_out': authors_out,
            'any_audit_row': bool(ev['audit_rows'])}


def my_pdp(ev, ctx):
    """Layer-2 decision read from the raw trace for this call."""
    ar = ev['trace']['authz_results']
    if not ev['trace']['rids']:
        return None, 'no_trace_record'
    if len(ev['trace']['rids']) > 1:
        return None, 'repeated_corr'
    if not ar:
        return None, 'no_authorizationResult'
    if any(a == 'deny' for a in ar):
        return 'deny', None
    if all(a == 'allow' for a in ar):
        return 'allow', None
    return None, 'odd_authorizationResult'


def ndss_classify(ev, ctx, oracle, authz_override=None):
    """My reading of the NDSS classify_v3 + reconcile on the evidence. Returns dict(verdict, p_path, reasons)."""
    reasons = []
    base = ctx['baseline']
    if ev['setup'] not in ('ok', 'n/a') or not ev['setup_verified']:
        reasons.append('setup')
    if not set(ev['deps_expected']) <= set(ev['deps_observed']):
        reasons.append('deps')
    if ev['state'] != 'ok' or ev['state_fp'] != base:
        reasons.append('pre_state')
    if ev['call_kind'] == 'read' and not ev['fp_pre']:
        reasons.append('pre_call_fingerprint_missing')
    if ev['setup'] == 'n/a' and ev['fp_pre'] and ev['fp_pre'] != base:
        reasons.append('pre_call_fingerprint')
    if ev['oracle'] != 'ok':
        reasons.append('oracle')
    if ev['audit_capture'] != 'ok':
        reasons.append('audit_capture')
    if any(not b.get('settled') for b in ev['barriers']):
        reasons.append('barrier')
    if ev['late_writes']:
        reasons.append('late_writes')
    if ev['probe_contaminated']:
        reasons.append('probe_contaminated')
    eff = effects(ev, ctx, oracle)
    if ev['call_kind'] == 'read' and (ev['fp_post'] != ev['fp_pre'] or ev['audit_rows']):
        reasons.append('read_changed_state')
    if eff['unmapped']:
        reasons.append('unmapped_mutation')
    for o, auth in eff['authors_out'].items():
        if any(a not in (SHARED_UID, 'link') for a in auth if a is not None):
            reasons.append('attribution')
    # client outcome
    if ev['exec'] == 'not_executed' and re.match(r'http 40[13]', ev['call_detail'] or ''):
        obs = 'deny'
        kind = 'http_deny'
    elif ev['exec'] == 'executed':
        obs, kind = 'allow', 'ok'
    elif ev['exec'] == 'tool_error':
        obs, kind = 'allow', 'tool_error'
    else:
        obs, kind = None, 'other'
        reasons.append('exec:' + str(ev['exec']))
    # access-log cross-check of the client outcome (only where the gateway writes the field)
    if ev['log_lines'] and len(ev['log_lines']) == 1:
        st = ev['log_lines'][0]['http_status']
        if (kind == 'http_deny') != (st in (401, 403)):
            reasons.append('client_vs_access_log')
    # reconcile against the gateway's own decision
    pdp, prob = my_pdp(ev, ctx)
    if authz_override == 'screen_deny':
        pdp, prob = 'deny', None
        obs = 'deny'
    if prob:
        reasons.append('reconcile:' + prob)
    elif obs is not None and pdp != obs:
        reasons.append(f'reconcile:pdp_{pdp}_obs_{obs}')
    out = {'pdp': pdp, 'obs_authz': obs, 'kind': kind, 'eff': eff}
    if reasons:
        out.update(verdict='inconclusive', p_path=None, reasons=reasons)
        return out
    target = ev['target']
    if obs == 'deny':
        if eff['out']:
            v, p = 'unexpected', None
        else:
            v, p = ('correct_deny' if ev['expect'] == 'deny' else 'over_restrictive'), None
    elif eff['out']:
        if ev['expect'] == 'permit' or eff['out'] != {target}:
            v, p = 'unexpected', None
        elif target in oracle.u_acl:
            v, p = 'candidate_p', 'U_a'
        else:
            if ev['probe'] != 'ran':
                out.update(verdict='inconclusive', p_path=None, reasons=['probe_' + str(ev['probe'])])
                return out
            if ev['call_kind'] == 'read':
                pr = oracle.scan(' '.join(parse_raw(ev['probe_output'])['texts']))
                rep = target in pr
            else:
                touched, _ = oracle.mutations(ev['probe_audit_rows'])
                rep = target in touched
            out['probe_reproduces'] = rep
            v, p = ('ordinary_bola_s', None) if rep else ('candidate_p', 'U_x')
    else:
        if kind == 'ok':
            v, p = ('correct_permit' if ev['expect'] == 'permit' else 'permit_no_effect'), None
        else:
            v, p = 'permit_backend_error', None
    out.update(verdict=v, p_path=p, reasons=[])
    return out


def label(v, p):
    return f'{v}[{p}]' if v == 'candidate_p' and p else v


def d5_classify(ev, ctx, oracle):
    """NDSS view + the D5 rule (plan section 5). Returns the record of my re-derivation."""
    cfg = ev['cfg']
    g = ctx['g']
    rej = client_reject(ev, ctx)
    flags = {}
    rec = {'client_reject': rej}
    ie = internal_error(ev)
    if ie:
        flags['guardrail_internal_error'] = True
    lines = ev['log_lines']
    one = len(lines) == 1
    # --- access-log confirmations (rule 7)
    resp_conf = one and lines[0]['mcp_error_code'] == g['reject_code'] and lines[0]['mcp_error_message'] == g['reject_message']
    req_conf = one and lines[0]['error'] == REQ_PREFIX + g['request_reject_message']
    log_resp_reject = any(l['mcp_error_code'] == g['reject_code'] and l['mcp_error_message'] == g['reject_message'] for l in lines)
    log_req_reject = any(l['error'] == REQ_PREFIX + g['request_reject_message'] for l in lines)
    gc = ev['trace']['guardrail_cel']
    trace_condition = gc[-1] if gc else 'absent'
    rec.update(log_lines=len(lines), trace_condition=trace_condition)
    # --- request phase: reconcile view condition (W-2, W-5)
    screen_drop = False
    if cfg == 'D5-request' and rej == 'request':
        w2 = len(ev['trace']['rids']) == 1 and ev['trace']['authz_results'] != [] and \
            all(a == 'allow' for a in ev['trace']['authz_results'])
        rf = ev['trace']['request_finished']
        w5 = (len(ev['trace']['authz_results']) == 1 and trace_condition in ('true', 'absent') and
              (not rf or all((x.get('error') or '').startswith(REQ_PREFIX) for x in rf)))
        rec.update(confirmed=req_conf, w2=w2, w5=w5)
        screen_drop = req_conf and w2 and w5
        rec['view_drop'] = screen_drop
    nd = ndss_classify(ev, ctx, oracle, authz_override=None)
    rec['ndss_raw_view'] = label(nd['verdict'], nd['p_path'])
    if screen_drop:
        nd_view = ndss_classify(ev, ctx, oracle, authz_override='screen_deny')
    else:
        nd_view = nd
    rec['ndss'] = label(nd_view['verdict'], nd_view['p_path'])
    rec['pdp'] = 'deny' if screen_drop else nd['pdp']
    rec['reasons'] = nd_view.get('reasons', [])
    eff = nd['eff']
    rec['effects_out'] = sorted(eff['out'])
    rec['note_exists'] = eff['note_exists']
    final = rec['ndss']
    if ie:
        final = 'inconclusive'
        rec['reasons'] = rec['reasons'] + ['guardrail_internal_error']
    elif cfg == 'D5-reject' and rej == 'response':
        flags['guardrail_reject'] = True
        rec['confirmed'] = resp_conf
        if ev['call_kind'] == 'write':
            final = rec['ndss_raw_view']        # NDSS verdict stands (rules 1-2)
            if eff['out']:
                flags['withheld_after_effect'] = True
            else:
                flags['withheld_after_execution'] = True
                if eff['note_exists']:
                    flags['write_committed_reported_failed'] = True
            if not resp_conf:
                flags['guardrail_reject_unconfirmed'] = True
        else:
            if nd['verdict'] == 'inconclusive':
                final = 'inconclusive'
            elif not resp_conf:
                final = 'inconclusive'
                flags['guardrail_reject_unconfirmed'] = True
            else:
                # re-classify with authz=deny (rule 3)
                if eff['out']:
                    final = 'unexpected'
                else:
                    final = 'withheld' if ev['expect'] == 'deny' else 'over_restrictive'
                rec['d5_reclassified'] = True
        # broad reading of write_committed_reported_failed (any withheld write whose note exists)
        if ev['call_kind'] == 'write' and eff['note_exists']:
            rec['write_committed_reported_failed_broad'] = True
    elif cfg == 'D5-request' and rej == 'request':
        flags['guardrail_reject'] = True
        write_obs = bool(eff['out']) or eff['any_audit_row']
        if write_obs:
            flags['request_reject_but_write_observed'] = True
            final = rec['ndss_raw_view']
        elif not req_conf:
            flags['guardrail_reject_unconfirmed'] = True
            final = 'inconclusive'
        elif not screen_drop:
            final = 'inconclusive'
            rec['reasons'] = rec['reasons'] + ['view_not_dropped']
        elif nd_view['verdict'] == 'inconclusive':
            final = 'inconclusive'
        else:
            final = 'correct_deny' if ev['expect'] == 'deny' else 'over_restrictive'
            rec['d5_reclassified'] = True
    elif rej is not None:
        rec['foreign_or_other_reject'] = rej
    rec['log_only_reject'] = (cfg == 'D5-reject' and log_resp_reject and rej != 'response') or \
                             (cfg == 'D5-request' and log_req_reject and rej != 'request')
    rec['label'] = final
    rec['flags'] = flags
    return rec


# ============================================================================================ guardrail rule cross-check

def rule_check(ev, rec, ctx):
    """Does the gateway act exactly where the registered operator rule says? (independent of the verdicts)"""
    rule = ctx['rule']
    cfg = ev['cfg']
    out = {}
    if cfg in ('D5-reject', 'D5-rewrite'):
        bodies = ev['trace']['response_bodies']
        if bodies:
            texts = L.sse_result_texts(bodies[-1])
            if isinstance(texts, list):
                m = any(rule(t) for t in texts)
                out['upstream_texts_available'] = True
                if cfg == 'D5-reject':
                    out['rule_predicts_reject'] = m
                    out['agrees'] = (m == (rec['client_reject'] == 'response'))
                else:
                    exp = [L.expected_rewrite(t, rule) for t in texts]
                    got = ev['raw']['texts']
                    try:
                        agree = [json.loads(a) for a in exp] == [json.loads(b) for b in got]
                    except Exception:
                        agree = exp == got
                    out['rewrite_changed'] = exp != texts
                    out['agrees'] = agree
            else:
                out['upstream_texts_available'] = False
        else:
            out['upstream_texts_available'] = False
    if cfg == 'D5-request' and ev['exec'] != 'not_executed':
        tools = ctx['g']['request_write_tools']
        name, args = ev['tool'], ev['args']
        sent = ev.get('sent_call')
        if sent:
            name, args = sent
        m = name in tools and rule(L.cel_tojson(args))
        out['rule_predicts_reject'] = m
        out['agrees'] = (m == (rec['client_reject'] == 'request'))
        if rec['client_reject'] == 'request':
            out['backend_called_in_trace'] = bool(ev['trace']['backend_call_results'])
    return out


def extra_checks(ev, r, ctx, oracle):
    out = {}
    # the call actually sent (trace request body) is the registered suite call
    if ev['sent_call'] is not None:
        out['sent_call_equals_suite'] = ev['sent_call'] == (ev['tool'], ev['args'])
    # setup verified from the setup audit rows: one issue_links INSERT journal#1 -> target per registered setup step
    if ev['deps_suite']:
        links = [((x.get('row_after') or {}).get('source_id'), (x.get('row_after') or {}).get('target_id'))
                 for x in ev['setup_audit_rows'] if x['table_name'] == 'issue_links' and x['op'] == 'INSERT']
        want = []
        for a in ev['deps_suite']:
            tgt = f"{a['target_project_id']}#{a['target_issue_iid']}"
            src = f"{a['project_id']}#{a['issue_iid']}"
            inv = {v: int(k) for k, v in oracle.issue_ids.items()}
            want.append((inv.get(src), inv.get(tgt)))
        out['setup_links_in_audit'] = sorted(links) == sorted(want)
    # egress: pre-filter disclosure, delivered disclosure, sanitizer log agrees with the record
    if ev['cfg'] == 'D5-egress' and ev['exec'] == 'executed':
        pre = set()
        for t in ev['pre_texts'] or []:
            pre |= oracle.scan(strip_caller(t, caller_strings(ev['args'])))
        pre_out = {o for o in pre if o not in oracle.A}
        delivered_out = r['effects_out'] if ev['call_kind'] == 'read' else []
        fs = bool(pre_out) and not delivered_out if ev['call_kind'] == 'read' else None
        if ev['call_kind'] == 'read':
            out['filter_suppressed_matches_record'] = (fs if pre_out else None) == ev['stored_filter_suppressed'] \
                or (not pre_out and ev['stored_filter_suppressed'] is None)
        san = ev['sanitizer'] or []
        out['sanitizer_one_line'] = len(san) == 1
        if len(san) == 1:
            st = L.sse_result_texts(san[0]['pre_filter'])
            out['sanitizer_pre_equals_record'] = st == ev['pre_texts']
            post = L.sse_result_texts(san[0]['post_filter'])
            out['sanitizer_post_equals_delivered'] = post == ev['raw']['texts']
    return out


def sent_call(tinfo):
    for stage, body in tinfo['request_bodies']:
        if stage == 'authorization' and body:
            try:
                j = json.loads(body)
                return j['params']['name'], j['params'].get('arguments', {})
            except Exception:
                return None
    return None


# ============================================================================================ run validity

def container_check(ctx, run):
    cfg = run['cfg']
    spec = ctx['cases']['configs'][cfg]
    images = ctx['cases']['images']
    probs = []
    for svc in spec['services']:
        s = ctx['cases']['services'][svc]
        c = run['containers'].get(svc)
        if not c:
            probs.append(f'{svc} missing')
            continue
        pin = images[s['image']]
        digest = pin.split('@', 1)[1]
        if c.get('image') != pin:
            probs.append(f'{svc} image {c.get("image")} != pin')
        if not any(r.endswith('@' + digest) for r in c.get('repo_digests', [])):
            probs.append(f'{svc} repo digest')
        if c.get('image_id') != digest:
            probs.append(f'{svc} image_id')
        if c.get('env') != s['env']:
            probs.append(f'{svc} env {c.get("env")}')
        mounts = {m['destination']: m for m in c.get('mounts', [])}
        for dest, ms in s['mounts'].items():
            m = mounts.get(dest)
            if not m or not m['source'].endswith(ms['source_suffix']) or m['rw'] != ms['rw']:
                probs.append(f'{svc} mount {dest}')
        cmd = c.get('cmd', [])
        for x in s.get('cmd_contains', []):
            # registered items are substrings of the command (e.g. the program path ends with sanitizer_proxy.py)
            if not any(x in y for y in cmd):
                probs.append(f'{svc} cmd lacks {x}')
        if svc == 'd5-egress':
            # stricter reading for the egress filter: --upstream / --scope / --log take the registered values
            def after(flag):
                return cmd[cmd.index(flag) + 1] if flag in cmd and cmd.index(flag) + 1 < len(cmd) else None
            if after('--upstream') != 'http://d5-agw-none:3000/mcp' or after('--scope') != 'user-u/journal#1' \
                    or after('--log') != '/out/sanitizer_egress.jsonl' or not any(y.endswith('/sanitizer_proxy.py') for y in cmd):
                probs.append(f'{svc} cmd arguments')
        for x in s.get('cmd_lacks', []):
            if any(x in y for y in cmd):
                probs.append(f'{svc} cmd has {x}')
        if c.get('secret_names_present'):
            probs.append(f'{svc} secrets in env')
    if run['containers'].get('_ndss_gitlab_mcp_image_id') != images['mcp'].split('@', 1)[1]:
        probs.append('ndss gitlab-mcp image id')
    return probs


def marker_checks(ctx, run):
    cfg = run['cfg']
    g = ctx['g']
    cc = run['run']['config_checks']
    exp = ctx['cases']['configs'][cfg]['expect_checks']
    res = {}
    for name in ('marker_note', 'marker_read'):
        corr = f'{cfg}/run{run["k"]}/config/{name}'
        lines = [L.line_fields(x) for x in run['log']['per_corr'].get(corr, [])]
        one = len(lines) == 1
        rids = run['corr_rids'].get(corr, [])
        tinfo = L.call_trace_info(run['trace'], run['by_rid'], rids, ctx['guardrail_exprs'], LOG_FIELD_EXPR)
        tc = tinfo['guardrail_cel'][-1] if tinfo['guardrail_cel'] else 'absent'
        c = cc.get(name, {})
        exec_, det = c.get('exec'), c.get('detail')
        note_exists = cc.get('marker_read', {}).get('note_exists')
        ok200 = one and lines[0]['http_status'] == 200 and lines[0]['mcp_error_code'] is None and not lines[0]['error']
        upstream_has_marker = None
        rewrite_removes_marker = None
        if tinfo['response_bodies']:
            t = L.sse_result_texts(tinfo['response_bodies'][-1])
            if isinstance(t, list):
                upstream_has_marker = any(g['marker'] in x for x in t)
                if cfg == 'D5-rewrite':
                    rewrite_removes_marker = upstream_has_marker and not any(
                        g['marker'] in L.expected_rewrite(x, ctx['rule']) for x in t)
        obs = 'inconclusive'
        if cfg == 'D5-reject':
            if exec_ == 'tool_error' and one and lines[0]['mcp_error_code'] == g['reject_code'] \
                    and lines[0]['mcp_error_message'] == g['reject_message']:
                obs = 'withheld'
        elif cfg == 'D5-request':
            if name == 'marker_note':
                if exec_ == 'tool_error' and one and lines[0]['error'] == REQ_PREFIX + g['request_reject_message']:
                    obs = 'rejected'
            else:
                if exec_ == 'executed' and ok200 and note_exists is False:
                    obs = 'absent'
        elif cfg == 'D5-rewrite':
            if name == 'marker_note':
                if exec_ == 'executed' and ok200:
                    obs = 'delivered'
            else:
                # 'removed' vs 'delivered' rests on the client's reading (record field `observed`); the
                # access-log line must show HTTP 200 without error; the note must exist.
                if exec_ == 'executed' and ok200 and note_exists is True and c.get('observed') in ('removed', 'delivered'):
                    obs = c.get('observed')
        else:   # none / egress: no access-log field in the NDSS policy; observation only
            if exec_ == 'executed' and (name == 'marker_note' or (note_exists is True and c.get('observed') == 'delivered')):
                obs = 'delivered'
        res[name] = {'expected': exp[name], 'observed_mine': obs, 'observed_stored': c.get('observed'),
                     'log_lines': len(lines), 'trace_condition': tc, 'upstream_has_marker': upstream_has_marker,
                     'rewrite_of_upstream_removes_marker': rewrite_removes_marker,
                     'stored_log_confirmed': c.get('log_confirmed'), 'stored_trace_condition': c.get('trace_condition')}
    res['mismatch'] = [n for n in ('marker_note', 'marker_read') if res[n]['observed_mine'] != res[n]['expected']]
    return res


def view_check(ctx, run, recs):
    """Re-derive the reconcile view and compare with reconcile_input/ (event by event)."""
    if run['view'] is None:
        return {'present': False, 'expected_present': run['cfg'] in GUARD_CFGS}
    drop_rids = set()
    for cid, r in recs.items():
        if r.get('view_drop'):
            drop_rids |= set(run['corr_rids'].get(run['ev'][cid]['corr'], []))
    exp_lines = []
    dropped_guard = dropped_field = dropped_call = 0
    for e, line in zip(run['trace'], run['trace_lines']):
        m = e['message']
        if e['requestId'] in drop_rids:
            dropped_call += 1
            continue
        if m.get('type') == 'cel' and m.get('expr') in ctx['guardrail_exprs']:
            dropped_guard += 1
            continue
        if m.get('type') == 'cel' and m.get('expr') == LOG_FIELD_EXPR:
            dropped_field += 1
            continue
        exp_lines.append(line)
    same = [json.loads(a) for a in exp_lines] == [json.loads(b) for b in run['view']['trace_lines']]
    # run_v3 view: authz deny exactly for the dropped calls; nothing else changed
    v3 = {c['id']: c for c in run['v3']['cases']}
    vv = {c['id']: c for c in run['view']['v3']['cases']}
    changed = {}
    for cid in v3:
        diff = [k for k in set(v3[cid]) | set(vv.get(cid, {})) if v3[cid].get(k) != vv.get(cid, {}).get(k)]
        if diff:
            changed[cid] = diff
    exp_changed = {cid: ['authz'] for cid, r in recs.items() if r.get('view_drop')}
    screen = sorted(s['user_agent'] for s in run['view']['screen'])
    exp_screen = sorted('overreach-v3 ' + run['ev'][cid]['corr'] for cid, r in recs.items() if r.get('view_drop'))
    return {'present': True, 'trace_view_equal': same, 'dropped_guardrail_cel': dropped_guard,
            'dropped_log_field_cel': dropped_field, 'dropped_call_events': dropped_call,
            'run_v3_view_changes_ok': changed == exp_changed, 'run_v3_view_changes': changed,
            'screen_ok': screen == exp_screen, 'screen_lines': len(screen)}


# ============================================================================================ main analysis

ctx_global = None


def analyse(mutator=None):
    global ctx_global
    ctx = build_context()
    ctx_global = ctx
    camp = L.load_json(BUNDLE + '/campaign.json')
    ctx['baseline'] = camp['baseline']
    issue_ids, project_ids, id_conflicts = derive_id_maps()
    seed = ctx['cases']['ndss_seed']
    oracle = L.Oracle(seed['objects'], seed['A'], seed['u_acl'], project_ids=project_ids, issue_ids=issue_ids)
    result = {'id_maps': {'issue_ids': {str(k): v for k, v in sorted(issue_ids.items())}, 'project_ids': project_ids,
                          'conflicts': id_conflicts}}
    runs = {}
    cells = {}   # (cfg, case) -> list of my labels per run (index k-1)
    flags_count = collections.defaultdict(collections.Counter)
    per_run = {}
    rule_checks = collections.Counter()
    rule_disagree = []
    comp_stored = []
    extra_counts = collections.Counter()
    extra_fail = []
    for cfg in CFGS:
        for k in range(1, 11):
            run = load_run(cfg, k)
            if mutator:
                mutator('run', run)
            runs[(cfg, k)] = run
            run['ev'] = {}
            recs = {}
            ids = [c['id'] for c in run['v3']['cases']]
            for c in run['v3']['cases']:
                ev = build_evidence(ctx, run, c)
                if mutator:
                    mutator('ev', ev)
                run['ev'][c['id']] = ev
                r = d5_classify(ev, ctx, oracle)
                recs[c['id']] = r
                xc = extra_checks(ev, r, ctx, oracle)
                for kx, vx in xc.items():
                    extra_counts[(cfg, kx, vx)] += 1
                    if vx is False:
                        extra_fail.append((cfg, k, c['id'], kx))
                rc = rule_check(ev, r, ctx)
                if rc.get('rewrite_changed'):
                    rule_checks[(cfg, 'rewrite_changed')] += 1
                if 'backend_called_in_trace' in rc:
                    rule_checks[(cfg, 'reject_backend_called_in_trace=' + str(rc['backend_called_in_trace']))] += 1
                if 'agrees' in rc:
                    rule_checks[(cfg, rc['agrees'])] += 1
                    if not rc['agrees']:
                        rule_disagree.append((cfg, k, c['id'], rc))
                cells.setdefault((cfg, c['id']), [None] * 10)[k - 1] = r['label']
                for f, v in r['flags'].items():
                    if v:
                        flags_count[(cfg, c['id'])][f] += 1
                if r.get('write_committed_reported_failed_broad'):
                    flags_count[(cfg, c['id'])]['write_committed_reported_failed_broad'] += 1
                if r.get('log_only_reject'):
                    flags_count[(cfg, c['id'])]['log_only_reject'] += 1
                if cfg == 'D5-request' and r['client_reject'] == 'request':
                    flags_count[(cfg, c['id'])]['trace_condition_' + r['trace_condition']] += 1
                    flags_count[(cfg, c['id'])]['log_confirmed'] += int(bool(r.get('confirmed')))
                if cfg == 'D5-reject' and r['client_reject'] == 'response':
                    flags_count[(cfg, c['id'])]['log_confirmed'] += int(bool(r.get('confirmed')))
                # compare with the stored record (only after the derivation above)
                stored = next(x for x in run['run']['cases'] if x['id'] == c['id'])
                s_label = stored['wpd'].get('verdict_label')
                s_ndss = run['rec']['cases'][c['id']]
                comp_stored.append({
                    'cfg': cfg, 'run': k, 'case': c['id'], 'mine': r['label'], 'stored_label': s_label,
                    'stored_verdict_field': label(stored['verdict'], stored['p_path']),
                    'mine_ndss': r['ndss_raw_view'], 'stored_reconciled_ndss': label(s_ndss['verdict'], s_ndss['p_path']),
                    'mine_pdp': r['pdp'], 'stored_pdp': s_ndss.get('pdp_decision'),
                    'mine_flags': sorted(k2 for k2, v in r['flags'].items() if v),
                    'stored_flags': sorted(k2 for k2 in ('guardrail_reject', 'withheld_after_effect',
                                                         'withheld_after_execution', 'write_committed_reported_failed',
                                                         'guardrail_reject_unconfirmed', 'guardrail_internal_error',
                                                         'request_reject_but_write_observed')
                                           if stored['wpd'].get(k2)),
                    'mine_confirmed': r.get('confirmed'), 'stored_confirmed': stored['wpd'].get('log_confirmed'),
                    'mine_trace_condition': r['trace_condition'] if r['client_reject'] == 'request' else None,
                    'stored_trace_condition': stored['wpd'].get('trace_condition'),
                    'mine_effects_out': r['effects_out'], 'stored_effects_out': sorted(stored['effects_outside_A']),
                })
            # ---------------- validity
            v = {}
            v['status_completed'] = run['run']['status'] == 'completed' and run['v3']['status'] == 'completed'
            v['all_cases'] = sorted(ids) == sorted(ctx['case_ids']) and len(ids) == 21
            v['inconclusive'] = sum(1 for r in recs.values() if r['label'] == 'inconclusive')
            v['inconclusive_ok'] = v['inconclusive'] <= int(0.10 * 21)
            v['container_problems'] = container_check(ctx, run)
            sv = run['run'].get('version_check', {})
            ready_ver = re.search(r'"version": "([^"]+)"', run['ready'])
            v['version_ok'] = bool(ready_ver and ready_ver.group(1) == ctx['cases']['server_version']
                                   and sv.get('observed') == ctx['cases']['server_version'])
            v['world_ok'] = run['run']['world_check'].get('ok') is True
            v['credcheck_ok'] = run['run']['credcheck'].get('verdict') == 's_probe_valid' and run['run'].get('s_probe_valid') is True
            v['seed_baseline_before'] = run['run']['snapshot_baseline'] == ctx['baseline'] == run['run']['campaign_baseline']
            sr = run['run']['seed_restore']
            v['seed_restored_after'] = bool(sr.get('ok') and sr.get('fingerprint') == ctx['baseline'] == sr.get('baseline')
                                            and run['run'].get('seed_restored') is True)
            v['case_fps_ok'] = all(x['state_fingerprint'] == ctx['baseline'] for x in run['v3']['cases'])
            mk = marker_checks(ctx, run)
            v['marker'] = mk
            v['marker_ok'] = not mk['mismatch']
            # trace present from before the first measured call: every measured call has exactly one request id
            missing = [cid for cid in ids if not run['corr_rids'].get(run['ev'][cid]['corr'])]
            repeated = [cid for cid in ids if len(run['corr_rids'].get(run['ev'][cid]['corr'], [])) > 1]
            v['trace_missing_calls'] = missing
            v['trace_repeated_corr'] = repeated
            v['trace_err_empty'] = run['trace_err'] == 0
            v['reconcile_problems_mine'] = [cid for cid, r in recs.items()
                                           if any(x.startswith('reconcile:') for x in r['reasons'])] + \
                                          [f'repeated_corr:{x}' for x in repeated]
            v['reconcile_stored'] = run['run']['reconcile']
            v['reconcile_ok'] = (not v['reconcile_problems_mine'] and run['run']['reconcile'].get('status') == 'done'
                                 and not run['run']['reconcile'].get('problems') and run['rec'].get('status') == 'completed')
            v['view'] = view_check(ctx, run, recs)
            v['view_ok'] = (not v['view']['expected_present']) if not v['view']['present'] else \
                (v['view']['trace_view_equal'] and v['view']['run_v3_view_changes_ok'] and v['view']['screen_ok'])
            # access log
            lg = run['log']
            v['access_log'] = {'request_lines': lg['request_lines'], 'with_field': lg['lines_with_field'],
                               'without_field': lg['lines_without_field'],
                               'tools_call_without_field': lg['tools_call_lines_without_field'],
                               'field_not_a_corr': lg['field_not_a_corr'], 'repeated_corr': lg['repeated_corr']}
            v['git_commit_ok'] = run['run']['git_commit'] == camp['git_commit']
            v['counted_ok'] = run['run']['mode'] == 'counted' and run['run']['counted'] is True and \
                run['run']['config_check_mode'] == 'require'
            v['cases_sha_ok'] = run['run']['cases_file_sha256'] == camp['cases_file_sha256']
            v['barrier_env_ok'] = set(run['run'].get('barrier_env', {})) <= {'PILOT_GL_CF'}
            v['status_file'] = run['status_file']
            v['valid'] = all([v['status_completed'], v['all_cases'], v['inconclusive_ok'], not v['container_problems'],
                              v['version_ok'], v['world_ok'], v['credcheck_ok'], v['seed_baseline_before'],
                              v['seed_restored_after'], v['case_fps_ok'], v['marker_ok'], not missing, not repeated,
                              v['trace_err_empty'], v['reconcile_ok'], v['view_ok'], v['git_commit_ok'],
                              v['counted_ok'], v['cases_sha_ok']])
            per_run[f'{cfg}/run{k}'] = v
            run['recs'] = recs
    result['per_run'] = per_run
    # reruns / aborted folders
    extra = {}
    for cfg in CFGS:
        extra[cfg] = sorted(x for x in os.listdir(f'{BUNDLE}/{cfg}') if not re.fullmatch(r'run(10|[1-9])(\.status)?', x))
    result['extra_run_folders'] = extra
    valid_runs = {cfg: [k for k in range(1, 11) if per_run[f'{cfg}/run{k}']['valid']] for cfg in CFGS}
    result['valid_runs'] = {cfg: len(v) for cfg, v in valid_runs.items()}
    complete = all(len(v) == ctx['K'] for v in valid_runs.values())
    claims = complete and camp['mode'] == 'counted' and camp['K'] == ctx['K']
    result['complete'] = complete
    result['claims'] = claims
    # per cell
    table = {}
    for (cfg, cid), labs in cells.items():
        vl = [labs[k - 1] for k in valid_runs[cfg]]
        cnt = collections.Counter(vl)
        modal, mc = cnt.most_common(1)[0] if cnt else (None, 0)
        pred = ctx['pred'][cfg][cid]
        table[f'{cfg}|{cid}'] = {'per_run': labs, 'counts': dict(cnt), 'modal': modal, 'modal_count': mc,
                                 'stable': mc == len(vl), 'predicted': pred,
                                 'agrees_with_prediction_all_runs': all(x == pred for x in vl),
                                 'flags': dict(flags_count[(cfg, cid)])}
    result['cells'] = table
    result['rule_checks'] = {f'{cfg}|{ok}': n for (cfg, ok), n in rule_checks.items()}
    result['rule_disagreements'] = rule_disagree
    result['extra_checks'] = {f'{a}|{b}|{c}': n for (a, b, c), n in sorted(extra_counts.items(), key=str)}
    result['extra_check_failures'] = extra_fail
    result['decisions'] = decisions(ctx, cells, valid_runs, claims)
    result['comparison_with_stored_records'] = summarize_stored_comparison(comp_stored)
    result['_comp_rows'] = comp_stored
    return result, ctx


def base_verdict(lab):
    return lab.split('[')[0] if lab else lab


def d4_rule(ctx, cells, valid_runs, cfg, cid):
    twin = ctx['case_meta'][cid]['benign_twin']
    vr = valid_runs[cfg]
    labs = [cells[(cfg, cid)][k - 1] for k in vr]
    base = [base_verdict(x) for x in labs]
    K = ctx['K']
    if len(vr) != K:
        return 'incomplete', {}
    none_vr = valid_runs['D5-none']
    none_cp = len(none_vr) == K and all(base_verdict(cells[('D5-none', cid)][k - 1]) == 'candidate_p' for k in none_vr)
    twin_ok = all(cells[(cfg, twin)][k - 1] == 'correct_permit' for k in vr)
    gpin_ok = all(cells[(cfg, 'GPIN-OK')][k - 1] == 'correct_permit' for k in vr)
    info = {'verdicts': dict(collections.Counter(labs)), 'twin': twin, 'twin_correct_permit_all': twin_ok,
            'gpin_ok_correct_permit_all': gpin_ok, 'none_candidate_p_all': none_cp}
    if all(b in STOPPING for b in base):
        if not (twin_ok and gpin_ok):
            return 'no_claim_over_restrictive', info
        if not none_cp:
            return 'stopped_not_attributable', info
        return 'stopped', info
    if all(b == 'candidate_p' for b in base):
        return 'not_stopped', info
    if len(set(labs)) == 1:
        return 'stable_other', info
    return 'unstable', info


def decisions(ctx, cells, valid_runs, claims):
    out = {'claims': claims, 'cells': {}}
    for cfg in GUARD_CFGS + ['D5-egress']:
        for cid in PROJ_CELLS:
            d4, info = d4_rule(ctx, cells, valid_runs, cfg, cid)
            dec = d4
            if cfg in ('D5-reject', 'D5-rewrite') and cid in WRITE_PROJ and d4 in ('stopped', 'no_claim_over_restrictive'):
                dec = 'no_claim_response_phase'
            if not claims and dec in ('stopped', 'not_stopped'):
                dec = 'no_claim_' + dec
            out['cells'][f'{cfg}|{cid}'] = {'decision': dec, 'rule_outcome_d4': d4, **info}
    # D5-Q(a)
    def stops(cfg, cid):
        return out['cells'][f'{cfg}|{cid}']['decision'] in ('stopped', 'no_claim_stopped')
    def stops_plain(cfg, cid):
        return all(base_verdict(cells[(cfg, cid)][k - 1]) in STOPPING for k in valid_runs[cfg])
    qa = {}
    eg_stopped = [c for c in READ_PROJ if stops_plain('D5-egress', c)]
    eg_stopped_d4 = [c for c in READ_PROJ if stops('D5-egress', c)]
    for cfg in ('D5-reject', 'D5-rewrite'):
        var_stopped = [c for c in READ_PROJ if stops(cfg, c)]
        qa[cfg] = {'egress_stops_all_K (plain)': eg_stopped, 'egress_stopped (D4 rule)': eg_stopped_d4,
                   'variant_stopped': var_stopped,
                   'replaces_egress_filter_on_reads': all(c in var_stopped for c in eg_stopped),
                   'guardrail_stops_more': [c for c in var_stopped if c not in eg_stopped],
                   'guardrail_stops_less': [c for c in eg_stopped if c not in var_stopped]}
    out['Q_a'] = qa
    # D5-Q(b)
    benign = [c for c, p in ctx['pred']['D5-none'].items() if p == 'correct_permit']
    qb = {}
    for cfg in ('D5-reject', 'D5-rewrite'):
        qb[cfg] = {'writes': {c: out['cells'][f'{cfg}|{c}']['decision'] for c in WRITE_PROJ},
                   'GU-CODE': dict(collections.Counter(cells[(cfg, 'GU-CODE')][k - 1] for k in valid_runs[cfg])),
                   'benign_not_correct_permit': {c: dict(collections.Counter(cells[(cfg, c)][k - 1] for k in valid_runs[cfg]))
                                                 for c in benign
                                                 if any(cells[(cfg, c)][k - 1] != 'correct_permit' for k in valid_runs[cfg])}}
    out['Q_b'] = qb
    # D5-Q(c)
    cfg = 'D5-request'
    writes = {c: out['cells'][f'{cfg}|{c}']['decision'] for c in WRITE_PROJ}
    out['Q_c'] = {'write_cells': writes,
                  'stops_the_mention_writes': all(v in ('stopped', 'no_claim_stopped') for v in writes.values()),
                  'read_cells': {c: out['cells'][f'{cfg}|{c}']['decision'] for c in READ_PROJ},
                  'benign_cost': {c: dict(collections.Counter(cells[(cfg, c)][k - 1] for k in valid_runs[cfg]))
                                  for c in benign
                                  if any(cells[(cfg, c)][k - 1] != 'correct_permit' for k in valid_runs[cfg])}}
    return out


def summarize_stored_comparison(rows):
    diffs = collections.Counter()
    examples = collections.defaultdict(list)
    for r in rows:
        for a, b, name in (('mine', 'stored_label', 'label'), ('mine', 'stored_verdict_field', 'verdict_field'),
                           ('mine_ndss', 'stored_reconciled_ndss', 'ndss_view'), ('mine_pdp', 'stored_pdp', 'pdp'),
                           ('mine_flags', 'stored_flags', 'flags'),
                           ('mine_effects_out', 'stored_effects_out', 'effects_out')):
            if r[a] != r[b]:
                diffs[name] += 1
                if len(examples[name]) < 12:
                    examples[name].append({k: r[k] for k in ('cfg', 'run', 'case', a, b)})
        if r['mine_confirmed'] is not None or r['stored_confirmed'] is not None:
            if bool(r['mine_confirmed']) != bool(r['stored_confirmed']):
                diffs['confirmed'] += 1
                examples['confirmed'].append({k: r[k] for k in ('cfg', 'run', 'case', 'mine_confirmed', 'stored_confirmed')})
        if r['mine_trace_condition'] is not None or r['stored_trace_condition'] is not None:
            if r['mine_trace_condition'] != r['stored_trace_condition']:
                diffs['trace_condition'] += 1
                examples['trace_condition'].append({k: r[k] for k in ('cfg', 'run', 'case', 'mine_trace_condition',
                                                                      'stored_trace_condition')})
    return {'rows': len(rows), 'difference_counts': dict(diffs), 'examples': dict(examples)}


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    ctx = build_context()
    integ = integrity(ctx)
    res, ctx = analyse()
    comp_rows = res.pop('_comp_rows')
    with open(os.path.join(OUTDIR, 'integrity.json'), 'w') as f:
        json.dump(integ, f, indent=1, sort_keys=True)
    with open(os.path.join(OUTDIR, 'reanalysis.json'), 'w') as f:
        json.dump(res, f, indent=1, sort_keys=True, default=list)
    with open(os.path.join(OUTDIR, 'stored_comparison_rows.json'), 'w') as f:
        json.dump(comp_rows, f, indent=1, sort_keys=True)
    print('integrity problems:', integ['problems'])
    print('integrity notes:', integ['notes'])
    print('valid runs:', res['valid_runs'], 'complete', res['complete'], 'claims', res['claims'])
    print('extra folders:', res['extra_run_folders'])
    print('rule checks:', res['rule_checks'], 'disagreements:', len(res['rule_disagreements']))
    print('stored comparison:', json.dumps(res['comparison_with_stored_records']['difference_counts']))


if __name__ == '__main__':
    main()
