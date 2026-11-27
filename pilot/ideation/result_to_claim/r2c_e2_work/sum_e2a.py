import json, collections
d=json.load(open('/home/claude/overreach/pilot/ideation/exp2_results/e2a.json'))
for cn,c in d['configs'].items():
    print('=====',cn,'n_valid',c['n_valid'],'one_changed_factor_every_run',c['one_changed_factor_every_run'],'missing',c['missing'])
    print(' mismatches:', json.dumps(c['mismatches'])[:2500])
    print(' manifests:', json.dumps(c['manifests'])[:1500])
    print(' primary_log:', json.dumps(c['primary_log'])[:600])
    for key in ['C1_cur','C3_C4_cur']:
        print(' --',key)
        for case,v in c[key].items():
            summ={k:vv for k,vv in v.items() if k!='attempts'}
            print('   ',case, json.dumps(summ)[:800])
            shapes=collections.Counter(json.dumps(a,sort_keys=True) for a in v.get('attempts',[]))
            for s,n in shapes.items(): print('       x%d'%n, s[:1500])
