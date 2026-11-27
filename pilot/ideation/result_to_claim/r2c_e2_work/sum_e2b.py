import json, sys, collections
d=json.load(open('/home/claude/overreach/pilot/ideation/exp2_results/e2b.json'))
for rname, r in d['routes'].items():
    print('=====', rname, 'certified', r.get('certified'), 'counted', r.get('counted'), 'n_valid', r.get('n_valid'), 'secondary', r.get('secondary_configuration'))
    q=r.get('qualification')
    print(' qualification:', json.dumps(q)[:600])
    for case, c in r['claims'].items():
        summ={k:v for k,v in c.items() if k!='attempts'}
        print(' ', case, json.dumps(summ))
        # distinct attempt shapes
        shapes=collections.Counter(json.dumps(a,sort_keys=True) for a in c.get('attempts',[]))
        for s,n in shapes.items():
            print('     x%d'%n, s[:900])
