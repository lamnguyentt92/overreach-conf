import json, csv, sys
R=json.load(open(sys.argv[1])); D=sys.argv[2]
mine={}
def put(k,v): mine[k]=v
for cfg,v in R['C-WPC-1'].items():
    g,m=cfg.split('_'); put(('NR3',m,g,'claim'),v['final'])
for cfg,v in R['C-WPC-2'].items():
    g,m=cfg.split('_'); put(('NR3',m,g,'pred'),v['final'])
for key,v in R['separate'].items():
    gm,cs=key.split(' '); g,m=gm.split('_'); put((cs.split('/')[0],m,g,'sep'),v.get('final',v.get('decision')))
for cfg,v in R['NR9'].items():
    g,m=cfg.split('_'); put(('NR9',m,g,'pred'),v.get('final',v['decision']))
for key,v in R['permit'].items():
    c,m,g=key.split(' '); put((c,m,g,'permit'),v['decision'])
for key,v in R['expressiveness'].items():
    c,g=key.split(' '); put((c,'C-user',g,'pred'),v['decision'])
for g,v in R['pins'].items(): put(('pins','all',g,'pin'),v['status'])
off={}
for row in csv.DictReader(open(D+'/T-S2_claims.csv')):
    off[(row['case/state'].split('/')[0],row['mode'],row['gateway'],'claim')]=row['decision']
for row in csv.DictReader(open(D+'/T-S3_predictions.csv')):
    c=row['case/state'].split('/')[0]
    off[(c,row['mode'],row['gateway'],'pred')]=row['decision']
for row in csv.DictReader(open(D+'/T-N1_reported_apart.csv')):
    off[(row['case/state'].split('/')[0],row['mode'],row['gateway'],'sep')]=row['decision (separate)']
for row in csv.DictReader(open(D+'/T-N3_permit_controls.csv')):
    off[(row['case/state'].split('/')[0],row['mode'],row['gateway'],'permit')]=row['decision']
for row in csv.DictReader(open(D+'/T-S4_controls.csv')):
    if row['case/state'].startswith('pin controls'):
        off[('pins','all',row['gateway'],'pin')]=row['verdicts']
n=0;diff=[]
for k,v in mine.items():
    if k in off:
        n+=1
        if off[k]!=v: diff.append((k,v,off[k]))
    else: diff.append((k,v,'(absent in official)'))
print('compared',n,'differences',len(diff))
for d in diff: print(d)
