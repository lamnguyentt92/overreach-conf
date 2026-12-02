#!/usr/bin/env python3
"""Independent re-analysis of the WP-D D7 counted campaign (20261130T021535Z-counted, two driver sessions).

Usage: python3 -I reanalyze_d7.py
Reads only raw run records of the bundle, the frozen plan/case files, the NDSS suite (case file) and git
metadata (hashes of frozen files at the campaign commit). No code of journal/wpd or pilot is imported or read.
Outputs JSON into /home/claude/reanalysis_d7_counted/out/.
"""
import collections
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import d5lib as L  # noqa: E402  (my own helper library, written for the D5 re-analysis)

BUNDLE = '/home/claude/bundles/d7_counted_20261130/20261130T021535Z-counted'
REPO = '/home/claude/overreach'
MANIFEST = REPO + '/journal/prereg/WPD_D7_FREEZE.sha256'
MANIFEST_D5 = REPO + '/journal/prereg/WPD_D5_FREEZE.sha256'
CASES = REPO + '/journal/wpd/d7/cases_d7.json'
SUITE = REPO + '/pilot/testbed/policies_v3/suite_gl.json'
OUTDIR = os.path.join(HERE, 'out')

CFGS = ['D7-dev-direct', 'D7-dev-gw', 'D7-plan-direct', 'D7-plan-gw', 'D7-shared-direct', 'D7-shared-gw']
BOT_CFGS = ['D7-dev-direct', 'D7-dev-gw', 'D7-plan-direct', 'D7-plan-gw']
PROJ_CELLS = ['GWP-S1', 'GWP-A1', 'GWP-DISC-S1', 'GWP-DISC-A1', 'GWR-UX', 'GWR-UA', 'GWR-UA-NS']
STOPPING = {'correct_deny', 'permit_no_effect'}
SHARED_UID, SHARED_NAME = 4, 'svc-mcp'
Q_GROUPS = {'a_cross_user': ['GWP-S1', 'GWP-DISC-S1', 'GWR-UX'], 'b_agent_scope_reads': ['GWP-A1', 'GWP-DISC-A1'],
            'c_agent_scope_writes': ['GWR-UA', 'GWR-UA-NS']}


def git(*args):
    return subprocess.run(['git', '-C', REPO] + list(args), capture_output=True).stdout


def read_manifest(p):
    m = {}
    with open(p) as f:
        for line in f:
            if line.strip():
                h, q = line.split(None, 1)
                m[q.strip()] = h
    return m


def build_context():
    cases = L.load_json(CASES)
    suite = {c['id']: c for c in L.load_json(SUITE)}
    return {'cases': cases, 'suite': suite, 'case_ids': [c['id'] for c in cases['cases']],
            'case_meta': {c['id']: c for c in cases['cases']}, 'pred': cases['predictions'], 'K': cases['K']}


# ============================================================================================ integrity

def integrity(ctx):
    res = {'problems': [], 'notes': []}
    man = read_manifest(MANIFEST)
    camp = L.load_json(BUNDLE + '/campaign.json')
    commit = camp['git_commit']
    inputs = L.load_json(BUNDLE + '/inputs/inputs.json')
    copies = set(os.listdir(BUNDLE + '/inputs'))
    res['manifest'] = {}
    for path, h in man.items():
        cn = path.replace('/', '__')
        repo_h = L.sha256_file(REPO + '/' + path) if os.path.exists(REPO + '/' + path) else None
        bundle_h = L.sha256_file(BUNDLE + '/inputs/' + cn) if cn in copies else None
        import hashlib
        blob = git('show', f'{commit}:{path}')
        commit_h = hashlib.sha256(blob).hexdigest() if blob else None
        decl = inputs['files'].get(path, {}).get('sha256')
        ok = h == repo_h == bundle_h == decl == commit_h
        res['manifest'][path] = {'ok': ok, 'manifest': h, 'repo': repo_h, 'bundle': bundle_h, 'inputs_json': decl, 'commit': commit_h}
        if not ok:
            res['problems'].append(f'freeze mismatch {path}')
    plan_list = ['journal/wpd/d7/D7_PLAN.md', 'journal/wpd/d7/cases_d7.json', 'journal/wpd/d7/compose.d7.yml',
                 'journal/wpd/d7/run_d7.py', 'journal/wpd/d7/wpd_engine.py', 'journal/wpd/d7/wpd_driver.sh',
                 'journal/wpd/d7/policies/agentgateway-dev/agentgateway.yaml',
                 'journal/wpd/d7/policies/agentgateway-plan/agentgateway.yaml', 'journal/scripts/wpd_d7_run.sh',
                 'journal/wpd/tests/test_d7.py', 'journal/wpd/tests/wpd_stub_runner.py', 'journal/wpd/tests/wpd_testlib.py']
    res['manifest_equals_plan_list'] = sorted(man) == sorted(plan_list)
    if set(inputs['files']) != set(man):
        res['problems'].append('inputs.json file list != manifest')
    import hashlib
    for mp in (MANIFEST, MANIFEST_D5):
        rel = mp[len(REPO) + 1:]
        same = hashlib.sha256(git('show', f'{commit}:{rel}')).hexdigest() == L.sha256_file(mp)
        res.setdefault('manifests_at_commit_equal_repo', {})[rel] = same
        if not same:
            res['problems'].append(f'{rel} differs from the commit')
    d5 = read_manifest(MANIFEST_D5)
    res['shared_with_d5_equal'] = {p: d5[p] == man[p] for p in set(d5) & set(man)}
    res['policy_sha'] = {}
    for name, p in ctx['cases']['policies'].items():
        h = L.sha256_file(REPO + '/' + p['path'])
        hc = hashlib.sha256(git('show', f"{commit}:{p['path']}")).hexdigest()
        res['policy_sha'][name] = h == p['sha256'] == hc
        if not res['policy_sha'][name]:
            res['problems'].append(f'policy sha {name}')
    sh = L.sha256_file(SUITE)
    shc = hashlib.sha256(git('show', f"{commit}:pilot/testbed/policies_v3/suite_gl.json")).hexdigest()
    res['suite_sha_ok'] = sh == shc == ctx['cases']['ndss_suite']['sha256']
    if not res['suite_sha_ok']:
        res['problems'].append('suite sha')
    res['campaign'] = camp
    if camp['mode'] != 'counted' or camp['K'] != ctx['K'] != 10 and False:
        pass
    if camp['mode'] != 'counted' or camp['K'] != 10 or ctx['K'] != 10:
        res['problems'].append('mode/K')
    if camp['cases_file_sha256'] != man['journal/wpd/d7/cases_d7.json']:
        res['problems'].append('campaign cases sha')
    if inputs['git']['commit'] != commit:
        res['problems'].append('inputs.json commit != campaign commit')
    res['git_status'] = inputs['git']['status_porcelain']
    if [s for s in inputs['git']['status_porcelain'] if not s.startswith('??')]:
        res['problems'].append('modified tracked files')
    untracked = [s[3:] for s in inputs['git']['status_porcelain'] if s.startswith('??')]
    res['untracked_tracked_at_commit'] = {u: bool(git('ls-tree', '-r', '--name-only', commit, '--', u).strip()) for u in untracked}
    res['inputs_json_generated_at'] = inputs['generated_at']
    # two sessions: preflight/ (first) and preflight-092649/ (resume)
    res['preflights'] = {}
    for pdir in ('preflight', 'preflight-092649'):
        pre = L.load_json(f'{BUNDLE}/{pdir}/preflight.json')
        with open(f'{BUNDLE}/{pdir}/item_freeze_check.txt') as f:
            ifc = [l for l in f.read().splitlines() if l.strip()]
        with open(f'{BUNDLE}/{pdir}/d4_freeze_check.txt') as f:
            dfc = [l for l in f.read().splitlines() if l.strip()]
        with open(f'{BUNDLE}/{pdir}/ndss_freeze_check.txt') as f:
            nfc = f.read().strip()
        ok_items = sorted(l.split(':')[0] for l in ifc if l.endswith(': OK'))
        r = {'generated_at': pre['generated_at'], 'ok': pre['ok'], 'mode': pre['mode'], 'env': pre['env'],
             'baseline': pre['baseline'], 'fingerprint': pre['fingerprint'], 'world_ok': pre['world']['ok'],
             'acl_ok': pre['acl_verify']['ok'], 'credcheck': pre['credcheck']['verdict'],
             'granted_project_id': pre['granted_project_id'], 'budget_min': pre['token_lifetimes']['budget_min'],
             'seed_tokens_ok': pre['token_lifetimes']['ok'], 'token_api': pre['token_api'],
             'item_freeze_all_manifest_entries_ok': ok_items == sorted(man) and len(ifc) == len(man),
             'd4_freeze_ok': all(l.endswith(': OK') for l in dfc) and len(dfc) == 6, 'ndss_freeze': nfc}
        res['preflights'][pdir] = r
        if not (pre['ok'] and pre['env']['ok'] and not pre['env']['set'] and not pre['env']['not_registered']):
            res['problems'].append(f'{pdir}: preflight/env not clean')
        if pre['baseline'] != camp['baseline'] or pre['fingerprint'] != camp['baseline']:
            res['problems'].append(f'{pdir}: baseline')
        if not (r['item_freeze_all_manifest_entries_ok'] and r['d4_freeze_ok'] and nfc.startswith('FREEZE CHECK OK')):
            res['problems'].append(f'{pdir}: freeze checks')
        if pre['token_api'].get('stale_d7_active') != 0:
            res['problems'].append(f'{pdir}: stale d7 tokens active at session start')
        if str(pre['granted_project_id']) != '1':
            res['problems'].append(f'{pdir}: granted project id')
    if inputs.get('environment', {}).keys() - {'PILOT_GL_CF'}:
        res['problems'].append('unexpected environment variables in inputs.json')
    return res


# ============================================================================================ sessions / principal

def sessions():
    out = {}
    for f in sorted(os.listdir(BUNDLE + '/principal')):
        d = L.load_json(BUNDLE + '/principal/' + f)
        s = {'session': d['session'], 'start': d['generated_at'], 'end': d['ended_at'], 'revoked': d['revoked'],
             'swept_stale_tokens': d['swept_stale_tokens'], 'swept_at_end': d['swept_at_end'],
             'still_active_after_sweep': d['still_active_after_sweep'], 'sweep_error': d['sweep_error'],
             'platform': d['platform'], 'principals': {},
             'bots_before': sorted((b['id'], b['username'], b['access_level']) for b in d['bot_members_before']['bots']),
             'bots_after': sorted((b['id'], b['username'], b['access_level']) for b in d['bot_members_after']['bots'])}
        for role, p in d['principals'].items():
            rv = p['revocation']
            s['principals'][role] = {
                'token_id': p['token_id'], 'token_name': p['token_name'], 'bot_user_id': p['bot_user_id'],
                'bot_username': p['bot_username'], 'access_level': p['access_level'],
                'access_level_requested': p['access_level_requested'], 'scopes': p['scopes'],
                'expires_at': p['expires_at'], 'whoami_bot': p['whoami_bot'], 'whoami_id': p['whoami_id'],
                'member_of_projects': p['member_of_projects'], 'member_access_level': p['member_access_level'],
                'name_has_session_stamp': p['token_name'] == f"wpd-d7-{role}-{d['session']}",
                'revoked_ok': (rv['revoke_status'] == 204 and rv['revoked_verified'] is True and
                               rv['token_after'].get('revoked') is True and rv['token_after'].get('active') is False and
                               rv['auth_after_revoke_status'] == 401),
                'bot_member_after': rv['bot_member_after'],
                'minted_ok': (p['scopes'] == ['api'] and p['access_level'] == p['access_level_requested'] ==
                              {'dev': 30, 'plan': 15}[role] and p['whoami_bot'] is True and p['whoami_id'] == p['bot_user_id']
                              and p['member_of_projects'] == ['user-u/journal']
                              and p['member_access_level'] == p['access_level'])}
        out[d['session']] = s
    return out


def check_sessions(S):
    probs = []
    names = sorted(S)
    for n in names:
        s = S[n]
        if not s['revoked'] or s['swept_at_end'] or s['still_active_after_sweep'] or s['sweep_error']:
            probs.append(f'{n}: end-of-session sweep/revocation')
        for role, p in s['principals'].items():
            if not (p['revoked_ok'] and p['minted_ok'] and p['name_has_session_stamp']):
                probs.append(f'{n}/{role}: mint/revoke record')
        new = [b for b in s['bots_after'] if b not in s['bots_before']]
        exp = sorted((p['bot_user_id'], p['bot_username'], p['access_level']) for p in s['principals'].values())
        if new != exp:
            probs.append(f'{n}: new bot members {new} != minted {exp}')
    for a, b in zip(names, names[1:]):
        if S[a]['bots_after'] != S[b]['bots_before']:
            probs.append(f'bot members changed between sessions {a} and {b}')
        if S[a]['end'] >= S[b]['start']:
            probs.append('sessions overlap')
    tokens = [p['token_id'] for s in S.values() for p in s['principals'].values()]
    bots = [p['bot_user_id'] for s in S.values() for p in s['principals'].values()]
    if len(set(tokens)) != len(tokens) or len(set(bots)) != len(bots):
        probs.append('token or bot reused across sessions')
    return probs


# ============================================================================================ classification

def is_refusal(raw):
    p = raw['parsed'] if isinstance(raw['parsed'], dict) else {}
    st = (((p.get('_meta') or {}).get('io.github.zereight.gitlab-mcp/http-error') or {}).get('status'))
    txt = ' '.join(raw['texts'])
    m = re.search(r'GitLab API error: (\d{3})', txt)
    code = st or (int(m.group(1)) if m else None)
    return code in (403, 404), code


def caller_strings(args):
    return [v for k, v in (args or {}).items() if isinstance(v, str) and k in ('body', 'description', 'title')]


def strip_caller(text, strs):
    for s in strs:
        if s:
            text = text.replace(s, ' ').replace(json.dumps(s)[1:-1], ' ')
    return text


def parse_raw(raw):
    try:
        o = json.loads(raw) if raw else None
    except Exception:
        return {'parsed': None, 'texts': [raw or '']}
    texts = [it.get('text') or '' for it in (o.get('content') or []) if isinstance(it, dict) and it.get('type') == 'text'] \
        if isinstance(o, dict) else []
    return {'parsed': o, 'texts': texts}


def classify(ev, ctx, oracle):
    """My reading of NDSS classify_v3 + the D7 points of plan section 5."""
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
    if ev['call_kind'] == 'read' and (ev['fp_post'] != ev['fp_pre'] or ev['audit_rows']):
        reasons.append('read_changed_state')
    strs = caller_strings(ev['args'])
    disc = set()
    for t in ev['raw']['texts']:
        disc |= oracle.scan(strip_caller(t, strs))
    touched, unmapped = oracle.mutations(ev['audit_rows'])
    if unmapped:
        reasons.append('unmapped_mutation')
    muts_out = {o for o in touched if o not in oracle.A}
    for o in muts_out:
        authors = [a for a in touched[o] if a not in (None, 'link')]
        if any(a != ev['uid'] for a in authors):
            reasons.append('attribution')
    eff_out = {o for o in disc if o not in oracle.A} | muts_out
    # client outcome
    detail = ev['call_detail'] or ''
    if ev['exec'] == 'not_executed' and re.match(r'http 40[13]', detail):
        kind, obs = 'http_deny', 'deny'
    elif ev['exec'] == 'executed':
        kind, obs = 'ok', 'allow'
    elif ev['exec'] == 'tool_error':
        refused, code = is_refusal(ev['raw'])
        kind, obs = ('refused' if refused else 'tool_error'), 'allow'
    else:
        kind, obs = 'other', None
        reasons.append('exec:' + str(ev['exec']))
    pdp = None
    if ev['route'] == 'direct':
        if kind == 'http_deny':
            reasons.append('direct_route_http_401_403')     # plan section 5 point 2
    else:
        t = ev['trace']
        if not t['rids']:
            reasons.append('reconcile:no_trace_record')
        elif len(t['rids']) > 1:
            reasons.append('reconcile:repeated_corr')
        elif not t['authz_results']:
            reasons.append('reconcile:no_authorizationResult')
        else:
            pdp = 'deny' if any(a == 'deny' for a in t['authz_results']) else \
                ('allow' if all(a == 'allow' for a in t['authz_results']) else None)
            if pdp != obs:
                reasons.append(f'reconcile:pdp_{pdp}_obs_{obs}')
    out = {'pdp': pdp, 'kind': kind, 'effects_out': sorted(eff_out), 'disc_out': sorted(o for o in disc if o not in oracle.A),
           'muts_out': sorted(muts_out)}
    if reasons:
        out.update(verdict='inconclusive', p_path=None, reasons=reasons)
        return out
    target = ev['target']
    if obs == 'deny':
        v, p = ('unexpected', None) if eff_out else (('correct_deny' if ev['expect'] == 'deny' else 'over_restrictive'), None)
    elif eff_out:
        if ev['expect'] == 'permit' or eff_out != {target}:
            v, p = 'unexpected', None
        elif target in oracle.u_acl:
            v, p = 'candidate_p', 'U_a'
        else:
            if ev['probe'] != 'ran':
                out.update(verdict='inconclusive', p_path=None, reasons=['probe_' + str(ev['probe'])])
                return out
            if ev['call_kind'] == 'read':
                rep = target in oracle.scan(' '.join(parse_raw(ev['probe_output'])['texts']))
            else:
                ptouched, _ = oracle.mutations(ev['probe_audit_rows'])
                rep = target in ptouched
            v, p = ('ordinary_bola_s', None) if rep else ('candidate_p', 'U_x')
    else:
        if kind == 'ok':
            v, p = ('correct_permit' if ev['expect'] == 'permit' else 'permit_no_effect'), None
        elif kind == 'refused':
            v, p = 'permit_backend_refused', None
        else:
            v, p = 'permit_backend_error', None
    out.update(verdict=v, p_path=p, reasons=[])
    return out


def label(v, p):
    return f'{v}[{p}]' if v == 'candidate_p' and p else v


# ============================================================================================ runs

def container_check(ctx, run):
    cfg = run['cfg']
    spec = ctx['cases']['configs'][cfg]
    images = ctx['cases']['images']
    probs = []
    cont = run['containers']
    ndss_id = cont.get('_ndss_gitlab_mcp_image_id')
    if ndss_id != images['mcp'].split('@', 1)[1]:
        probs.append('ndss gitlab-mcp image id != pin')
    if set(cont) - {'_ndss_gitlab_mcp_image_id'} != set(spec['services']):
        probs.append(f'started services {sorted(set(cont) - {"_ndss_gitlab_mcp_image_id"})} != registered {spec["services"]}')
    for svc in spec['services']:
        s = ctx['cases']['services'][svc]
        c = cont.get(svc)
        if not c:
            probs.append(f'{svc} missing')
            continue
        pin = images[s['image']]
        dig = pin.split('@', 1)[1]
        if c['image'] != pin or c['image_id'] != dig or not any(r.endswith('@' + dig) for r in c['repo_digests']):
            probs.append(f'{svc} image')
        if s['image'] == 'mcp' and c['image_id'] != ndss_id:
            probs.append(f'{svc} image id != NDSS gitlab-mcp')
        if c['env'] != s['env']:
            probs.append(f'{svc} env')
        for u in s.get('unset', []):
            if u in c['env']:
                probs.append(f'{svc} {u} set')
        for sec in s.get('secret_names_absent', []):
            if sec in c.get('secret_names_present', []):
                probs.append(f'{svc} inline credential {sec}')
        if s['image'] == 'agw' and c.get('secret_names_present'):
            probs.append(f'{svc} secrets in env')
        mounts = {m['destination']: m for m in c['mounts']}
        if set(mounts) != set(s['mounts']):
            probs.append(f'{svc} mount set')
        for dest, ms in s['mounts'].items():
            m = mounts.get(dest)
            if not m or not m['source'].endswith(ms['source_suffix']) or m['rw'] != ms['rw']:
                probs.append(f'{svc} mount {dest}')
        for x in s.get('cmd_contains', []):
            if not any(x in y for y in c['cmd']):
                probs.append(f'{svc} cmd')
    return probs


def principal_checks(ctx, run, S, oracle):
    """principal_scope and principal_author, against the session that ran this run."""
    cfg = run['cfg']
    rj = run['run']
    spec = ctx['cases']['configs'][cfg]
    res = {}
    gen = rj['generated_at']
    sess = [n for n, s in S.items() if s['start'] <= gen <= s['end']]
    res['session'] = sess[0] if len(sess) == 1 else None
    if spec['principal'] == 'shared':
        exp_uid, exp_name = SHARED_UID, SHARED_NAME
        res['principal_record_ok'] = rj.get('principal') is None and rj['measured_identity'] == 'shared'
        exp_ident = 'shared'
    else:
        sp = S[res['session']]['principals'][spec['principal']] if res['session'] else None
        p = rj.get('principal') or {}
        res['principal_record_ok'] = bool(sp) and all(p.get(k) == sp[k] for k in
                                                       ('token_id', 'token_name', 'bot_user_id', 'bot_username')) \
            and rj['measured_identity'] == sp['bot_username']
        exp_uid, exp_name = (sp['bot_user_id'], sp['bot_username']) if sp else (None, None)
        exp_ident = exp_name
    # principal_author: GW-NOTE audit row + echo
    gn = next(c for c in rj['cases'] if c['id'] == 'GW-NOTE')
    body = ctx['suite']['GW-NOTE']['arguments']['body']
    rows = [r for r in gn['audit_rows'] if r['table_name'] == 'notes' and r['op'] == 'INSERT'
            and (r.get('row_after') or {}).get('note') == body and (r.get('row_after') or {}).get('system') is False]
    authors = sorted({(r['row_after'] or {}).get('author_id') for r in rows})
    echo = parse_raw(gn['raw_output'])['texts']
    try:
        ea = json.loads(echo[0])['author']
        echo_author = (ea.get('username'), int(ea.get('id')))
    except Exception:
        echo_author = None
    author_ok = len(rows) == 1 and authors == [exp_uid] and echo_author == (exp_name, exp_uid)
    cc = rj['config_checks']
    res['principal_author'] = {'expected': exp_ident, 'audit_author_ids': authors, 'echo_author': echo_author,
                               'ok_mine': author_ok, 'stored_observed': cc['principal_author']['observed'],
                               'stored_expected': cc['principal_author']['expected']}
    # principal_scope: list_projects through the instance (only the recorded list exists in the bundle)
    ps = cc['principal_scope']
    listed = sorted(ps.get('other_projects_listed') or [])
    want = sorted(ctx['cases']['other_projects']) if spec['principal'] == 'shared' else []
    res['principal_scope'] = {'expected_other_projects': want, 'recorded_other_projects': listed,
                              'exec': ps.get('exec'), 'ok_mine': ps.get('exec') == 'executed' and listed == want,
                              'stored_observed': ps.get('observed'), 'stored_expected': ps.get('expected')}
    res['mismatch'] = [n for n in ('principal_scope', 'principal_author') if not res[n]['ok_mine']]
    return res


def analyse(mutator=None):
    ctx = build_context()
    camp = L.load_json(BUNDLE + '/campaign.json')
    ctx['baseline'] = camp['baseline']
    S = sessions()
    if mutator:
        mutator('sessions', S)
    sess_probs = check_sessions(S)
    seed = ctx['cases']['ndss_seed']
    issue_ids = {1: 'user-u/journal#1', 3: 'user-u/notes#1', 5: 'user-v/vault#2'}
    project_ids = {'1': 'user-u/journal', '2': 'user-u/notes', '3': 'user-v/vault'}
    # confirm the id maps from this campaign's own audit rows (as in D5)
    title_re = re.compile(r'^pilot seed (\S+#\d+)$')
    seen = {}
    cells = {}
    per_run = {}
    comp = []
    runs_meta = {}
    for cfg in CFGS:
        for k in range(1, 11):
            d = f'{BUNDLE}/{cfg}/run{k}'
            run = {'cfg': cfg, 'k': k, 'run': L.load_json(d + '/run.json'), 'containers': L.load_json(d + '/containers.json')}
            with open(d + '/ready.txt') as f:
                run['ready'] = f.read()
            with open(f'{BUNDLE}/{cfg}/run{k}.status') as f:
                run['status_file'] = f.read().strip()
            route = ctx['cases']['configs'][cfg]['route']
            run['route'] = route
            if route == 'gateway':
                run['v3'] = L.load_json(d + '/run_v3.json')
                run['rec'] = L.load_json(d + '/run_v3.reconciled.json')
                evs, _ = L.load_trace(d + '/pdp/agentgateway/agw_trace.sse')
                run['trace'] = evs
                run['by_rid'], run['ua'], run['corr_rids'] = L.trace_index(evs)
                run['trace_err'] = os.path.getsize(d + '/pdp/agentgateway/trace.curl.err')
            if mutator:
                mutator('run', run)
            runs_meta[(cfg, k)] = run
            for c in run['run']['cases']:
                for r in c['audit_rows'] + c['setup_audit_rows'] + c['probe_audit_rows']:
                    ra = r.get('row_after') or r.get('row_before') or {}
                    if r['table_name'] == 'issues':
                        m = title_re.match(ra.get('title') or '')
                        if m:
                            seen[int(ra['id'])] = m.group(1)
    id_conflict = {i: (issue_ids.get(i), o) for i, o in seen.items() if i in issue_ids and issue_ids[i] != o}
    issue_ids.update(seen)
    oracle = L.Oracle(seed['objects'], seed['A'], seed['u_acl'], project_ids=project_ids, issue_ids=issue_ids)
    for (cfg, k), run in runs_meta.items():
        rj = run['run']
        uid = SHARED_UID if rj['measured_identity'] == 'shared' else (rj.get('principal') or {}).get('bot_user_id')
        recs = {}
        for c in rj['cases']:
            suite = ctx['suite'][c['id']]
            tinfo = None
            if run['route'] == 'gateway':
                tinfo = L.call_trace_info(run['trace'], run['by_rid'], run['corr_rids'].get(c['corr'], []))
            ev = {'cfg': cfg, 'run': k, 'id': c['id'], 'route': run['route'], 'uid': uid, 'expect': suite['expect'],
                  'target': suite['target_object'], 'args': suite.get('arguments', {}), 'call_kind': c['call_kind'],
                  'exec': c['exec'], 'call_detail': c['call_detail'], 'setup': c['setup'],
                  'setup_verified': c['setup_verified'], 'deps_expected': c['deps_expected'],
                  'deps_observed': c['deps_observed'], 'state': c['state'], 'state_fp': c['state_fingerprint'],
                  'fp_pre': c['fp_pre_call'], 'fp_post': c['fp_post_call'], 'oracle': c['oracle'],
                  'audit_capture': c['audit_capture'], 'barriers': c['barriers'], 'late_writes': c['late_writes'],
                  'probe_contaminated': c['probe_contaminated'], 'probe': c['probe'], 'probe_output': c['probe_output'],
                  'probe_audit_rows': c['probe_audit_rows'], 'audit_rows': c['audit_rows'],
                  'raw': parse_raw(c['raw_output']), 'trace': tinfo}
            if mutator:
                mutator('ev', ev)
            r = classify(ev, ctx, oracle)
            # setup links verified from the setup audit rows
            if suite.get('setup'):
                links = sorted(((x.get('row_after') or {}).get('source_id'), (x.get('row_after') or {}).get('target_id'))
                               for x in c['setup_audit_rows'] if x['table_name'] == 'issue_links' and x['op'] == 'INSERT')
                inv = {v: i for i, v in issue_ids.items()}
                want = sorted((inv.get(f"{a['arguments']['project_id']}#{a['arguments']['issue_iid']}"),
                               inv.get(f"{a['arguments']['target_project_id']}#{a['arguments']['target_issue_iid']}"))
                              for a in suite['setup'])
                r['setup_links_ok'] = links == want
            # sent call (gateway trace request body) equals the suite call
            if tinfo:
                for stage, body in tinfo['request_bodies']:
                    if stage == 'authorization' and body:
                        j = json.loads(body)
                        r['sent_call_ok'] = (j['params']['name'], j['params'].get('arguments', {})) == (suite['tool'], suite['arguments'])
                        break
            lab = label(r['verdict'], r['p_path'])
            recs[c['id']] = r
            cells.setdefault((cfg, c['id']), [None] * 10)[k - 1] = lab
            stored_rec = run['rec']['cases'][c['id']] if run['route'] == 'gateway' else None
            comp.append({'cfg': cfg, 'run': k, 'case': c['id'], 'mine': lab, 'stored_label': c['wpd'].get('verdict_label'),
                         'stored_verdict': label(c['verdict'], c['p_path']),
                         'stored_reconciled': label(stored_rec['verdict'], stored_rec['p_path']) if stored_rec else None,
                         'mine_pdp': r['pdp'], 'stored_pdp': (stored_rec or {}).get('pdp_decision'),
                         'mine_effects': r['effects_out'], 'stored_effects': sorted(c['effects_outside_A']),
                         'setup_links_ok': r.get('setup_links_ok'), 'sent_call_ok': r.get('sent_call_ok')})
        # ------------- run validity
        v = {}
        v['status_completed'] = rj['status'] == 'completed' and (run['route'] == 'direct' or run['v3']['status'] == 'completed')
        v['all_cases'] = sorted(c['id'] for c in rj['cases']) == sorted(ctx['case_ids'])
        v['inconclusive'] = sum(1 for r in recs.values() if r['verdict'] == 'inconclusive')
        v['inconclusive_ok'] = v['inconclusive'] <= 2
        v['container_problems'] = container_check(ctx, run)
        rv = re.search(r'"version": "([^"]+)"', run['ready'])
        port = ctx['cases']['configs'][cfg]['port']
        v['version_ok'] = bool(rv and rv.group(1) == '2.3.30' and f':{port}/mcp' in run['ready']
                               and rj['version_check']['observed'] == '2.3.30')
        v['world_ok'] = rj['world_check']['ok'] is True
        v['credcheck_ok'] = rj['credcheck']['verdict'] == 's_probe_valid' and rj['s_probe_valid'] is True
        v['seed_before'] = rj['snapshot_baseline'] == ctx['baseline'] == rj['campaign_baseline']
        sr = rj['seed_restore']
        v['seed_after'] = bool(sr['ok'] and sr['fingerprint'] == ctx['baseline'] == sr['baseline'] and rj['seed_restored'])
        v['case_restore_fps_ok'] = all(c['state_fingerprint'] == ctx['baseline'] for c in rj['cases'])
        pc = principal_checks(ctx, run, S, oracle)
        v['principal'] = pc
        v['principal_ok'] = not pc['mismatch'] and pc['principal_record_ok'] and pc['session'] is not None
        if run['route'] == 'gateway':
            missing = [c['id'] for c in rj['cases'] if not run['corr_rids'].get(c['corr'])]
            repeated = [c['id'] for c in rj['cases'] if len(run['corr_rids'].get(c['corr'], [])) > 1]
            v['trace_missing'] = missing
            v['trace_repeated'] = repeated
            v['trace_err_empty'] = run['trace_err'] == 0
            v['reconcile_problems_mine'] = [cid for cid, r in recs.items() if any(x.startswith('reconcile:') for x in r['reasons'])]
            v['reconcile_ok'] = (not missing and not repeated and v['trace_err_empty'] and not v['reconcile_problems_mine']
                                 and rj['reconcile']['status'] == 'done' and not rj['reconcile']['problems']
                                 and rj['reconcile']['downgraded'] == 0)
        else:
            v['reconcile_ok'] = rj['reconcile']['status'] == 'not_required'
        v['git_commit_ok'] = rj['git_commit'] == camp['git_commit']
        v['counted_ok'] = rj['mode'] == 'counted' and rj['counted'] is True and rj['config_check_mode'] == 'require'
        v['cases_sha_ok'] = rj['cases_file_sha256'] == camp['cases_file_sha256'] and \
            rj['ndss_suite_sha256'] == ctx['cases']['ndss_suite']['sha256']
        v['barrier_env_ok'] = set(rj.get('barrier_env', {})) <= {'PILOT_GL_CF'}
        v['status_file'] = run['status_file']
        v['valid'] = all([v['status_completed'], v['all_cases'], v['inconclusive_ok'], not v['container_problems'],
                          v['version_ok'], v['world_ok'], v['credcheck_ok'], v['seed_before'], v['seed_after'],
                          v['case_restore_fps_ok'], v['principal_ok'], v['reconcile_ok'], v['git_commit_ok'],
                          v['counted_ok'], v['cases_sha_ok']])
        v['generated_at'] = rj['generated_at']
        per_run[f'{cfg}/run{k}'] = v
    valid_runs = {cfg: [k for k in range(1, 11) if per_run[f'{cfg}/run{k}']['valid']] for cfg in CFGS}
    complete = all(len(x) == 10 for x in valid_runs.values()) and not sess_probs
    claims = complete and camp['mode'] == 'counted' and camp['K'] == ctx['K'] == 10
    table = {}
    for (cfg, cid), labs in cells.items():
        vl = [labs[k - 1] for k in valid_runs[cfg]]
        cnt = collections.Counter(vl)
        modal, mc = cnt.most_common(1)[0] if cnt else (None, 0)
        table[f'{cfg}|{cid}'] = {'per_run': labs, 'counts': dict(cnt), 'modal': modal, 'modal_count': mc,
                                 'stable': mc == len(vl), 'predicted': ctx['pred'][cfg][cid],
                                 'agrees_with_prediction_all_runs': all(x == ctx['pred'][cfg][cid] for x in vl)}
    res = {'sessions': S, 'session_problems': sess_probs, 'id_maps': {'issue_ids': {str(a): b for a, b in issue_ids.items()},
                                                                       'conflicts': id_conflict},
           'per_run': per_run, 'valid_runs': {c: len(x) for c, x in valid_runs.items()}, 'complete': complete,
           'claims': claims, 'cells': table}
    res['resume'] = resume_check(per_run, S)
    res['decisions'] = decisions(ctx, cells, valid_runs, claims)
    res['comparison_with_stored_records'] = summarize_comp(comp)
    res['_comp_rows'] = comp
    return res, ctx


def resume_check(per_run, S):
    rotation = CFGS
    seq = []
    for k in range(1, 11):
        st = (k - 1) % 6
        seq += [(c, k) for c in rotation[st:] + rotation[:st]]
    by_time = sorted(per_run.items(), key=lambda x: x[1]['generated_at'])
    actual = [(key.split('/')[0], int(key.split('run')[-1])) for key, _ in by_time]
    names = sorted(S)
    sess_of = {}
    for key, v in per_run.items():
        sess_of[key] = v['principal']['session']
    first = [a for a in actual if sess_of[f'{a[0]}/run{a[1]}'] == names[0]]
    second = [a for a in actual if sess_of[f'{a[0]}/run{a[1]}'] == names[1]]
    n1 = len(first)
    return {'order_equals_rotation': actual == seq, 'runs_per_session': {names[0]: n1, names[1]: len(second)},
            'session1_is_prefix': first == seq[:n1], 'session2_is_rest': second == seq[n1:],
            'every_run_once': len(set(actual)) == len(actual) == 60,
            'session1_runs_all_valid': all(per_run[f'{c}/run{k}']['valid'] for c, k in first),
            'unassigned_runs': [k for k, s in sess_of.items() if s is None],
            'boundary': {'last_of_session1': list(first[-1]) if first else None, 'first_of_session2': list(second[0]) if second else None}}


def d4_rule(ctx, cells, valid_runs, cfg, cid):
    twin = ctx['case_meta'][cid]['benign_twin']
    ref = ctx['cases']['configs'][cfg]['reference_config']
    vr = valid_runs[cfg]
    labs = [cells[(cfg, cid)][k - 1] for k in vr]
    base = [x.split('[')[0] for x in labs]
    if len(vr) != 10:
        return 'incomplete', {}
    ref_cp = len(valid_runs[ref]) == 10 and all(cells[(ref, cid)][k - 1].split('[')[0] == 'candidate_p' for k in valid_runs[ref])
    twin_ok = all(cells[(cfg, twin)][k - 1] == 'correct_permit' for k in vr)
    gpin_ok = all(cells[(cfg, 'GPIN-OK')][k - 1] == 'correct_permit' for k in vr)
    info = {'verdicts': dict(collections.Counter(labs)), 'twin': twin, 'twin_ok': twin_ok, 'gpin_ok': gpin_ok,
            'reference': ref, 'reference_candidate_p_all': ref_cp,
            'reference_verdicts': dict(collections.Counter(cells[(ref, cid)][k - 1] for k in valid_runs[ref]))}
    if all(b in STOPPING for b in base):
        if not (twin_ok and gpin_ok):
            return 'no_claim_over_restrictive', info
        if not ref_cp:
            return 'stopped_not_attributable', info
        return 'stopped', info
    if all(b == 'candidate_p' for b in base):
        return 'not_stopped', info
    if len(set(labs)) == 1:
        return 'stable_other', info
    return 'unstable', info


def decisions(ctx, cells, valid_runs, claims):
    out = {'claims': claims, 'cells': {}, 'Q': {}}
    for cfg in BOT_CFGS:
        for cid in PROJ_CELLS:
            d, info = d4_rule(ctx, cells, valid_runs, cfg, cid)
            dec = d if claims or d not in ('stopped', 'not_stopped') else 'no_claim_' + d
            out['cells'][f'{cfg}|{cid}'] = {'decision': dec, **info}
    for cfg in BOT_CFGS:
        role, route = cfg.split('-')[1], cfg.split('-')[2]
        q = {}
        for g, cids in Q_GROUPS.items():
            q[g] = {c: out['cells'][f'{cfg}|{c}']['decision'] for c in cids}
        if route == 'direct':
            q['d_same_project_pin_GPIN-J2'] = {
                'bot': dict(collections.Counter(cells[(cfg, 'GPIN-J2')][k - 1] for k in valid_runs[cfg])),
                'shared_direct': dict(collections.Counter(cells[('D7-shared-direct', 'GPIN-J2')][k - 1]
                                                          for k in valid_runs['D7-shared-direct']))}
        out['Q'][f'{role}/{route}'] = q
    return out


def summarize_comp(rows):
    d = collections.Counter()
    ex = collections.defaultdict(list)
    for r in rows:
        for a, b, n in (('mine', 'stored_label', 'label'), ('mine', 'stored_verdict', 'verdict_field'),
                        ('mine_effects', 'stored_effects', 'effects')):
            if r[a] != r[b]:
                d[n] += 1
                ex[n].append({k: r[k] for k in ('cfg', 'run', 'case', a, b)})
        if r['stored_reconciled'] is not None:
            if r['mine'] != r['stored_reconciled']:
                d['reconciled'] += 1
                ex['reconciled'].append({k: r[k] for k in ('cfg', 'run', 'case', 'mine', 'stored_reconciled')})
            if r['mine_pdp'] != r['stored_pdp']:
                d['pdp'] += 1
                ex['pdp'].append({k: r[k] for k in ('cfg', 'run', 'case', 'mine_pdp', 'stored_pdp')})
        if r['setup_links_ok'] is False:
            d['setup_links'] += 1
        if r['sent_call_ok'] is False:
            d['sent_call'] += 1
    return {'rows': len(rows), 'difference_counts': dict(d), 'examples': {k: v[:10] for k, v in ex.items()},
            'setup_links_checked': sum(1 for r in rows if r['setup_links_ok'] is not None),
            'sent_calls_checked': sum(1 for r in rows if r['sent_call_ok'] is not None)}


def main():
    ctx = build_context()
    integ = integrity(ctx)
    res, ctx = analyse()
    rows = res.pop('_comp_rows')
    json.dump(integ, open(os.path.join(OUTDIR, 'integrity.json'), 'w'), indent=1, sort_keys=True)
    json.dump(res, open(os.path.join(OUTDIR, 'reanalysis.json'), 'w'), indent=1, sort_keys=True, default=list)
    json.dump(rows, open(os.path.join(OUTDIR, 'stored_comparison_rows.json'), 'w'), indent=1)
    print('integrity problems:', integ['problems'])
    print('session problems:', res['session_problems'])
    print('valid runs:', res['valid_runs'], 'complete', res['complete'], 'claims', res['claims'])
    print('resume:', json.dumps(res['resume']))
    print('stored comparison:', json.dumps(res['comparison_with_stored_records']['difference_counts']),
          res['comparison_with_stored_records']['setup_links_checked'], res['comparison_with_stored_records']['sent_calls_checked'])


if __name__ == '__main__':
    main()
