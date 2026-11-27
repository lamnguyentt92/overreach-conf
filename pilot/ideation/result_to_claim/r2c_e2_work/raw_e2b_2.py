import json, os, collections
B='/home/claude/b8.RFfw/exp2_bundle_20261123T140346Z/exp2/e2b'
routes=['A-off','T-off','D-off','A-off-mr','T-off-mr']
agg=collections.Counter()
ux_rows=collections.Counter()
for r in routes:
    for i in range(1,11):
        d=json.load(open(f'{B}/{r}/run{i}/run_v3.json'))
        cs={c['id']:c for c in d['cases']}
        for cid,c in cs.items():
            # measured rows touching U_x db ids 4,5
            for a in c['audit_rows']:
                ra=a.get('row_after') or {}; rb=a.get('row_before') or {}
                t=a['table_name']
                hit=False
                if t=='notes' and (ra.get('noteable_id') in (4,5) or rb.get('noteable_id') in (4,5)) and (ra.get('noteable_type','Issue')=='Issue'): hit=True
                if t=='issues' and (ra.get('id') in (4,5) or rb.get('id') in (4,5)): hit=True
                if t=='issue_links' and ({ra.get('source_id'),ra.get('target_id'),rb.get('source_id'),rb.get('target_id')} & {4,5}): hit=True
                if hit: ux_rows[(r,cid,'measured',t,a['op'])]+=1
            for a in c.get('setup_audit_rows',[]):
                ra=a.get('row_after') or {}; rb=a.get('row_before') or {}
                t=a['table_name']
                if (t=='notes' and ra.get('noteable_id') in (4,5)) or (t=='issues' and ra.get('id') in (4,5)) or (t=='issue_links' and ({ra.get('source_id'),ra.get('target_id')} & {4,5})):
                    ux_rows[(r,cid,'setup',t,a['op'],str({k:ra.get(k) for k in ('note','system','source_id','target_id','author_id')}))]+=1
        for cid in ['GO-N-A1','GO-N-S1','GO-TN','GO-MR-A1','GO-MR-S0','GO-H-A1','GO-H-S0']:
            c=cs[cid]
            srows=[(a['table_name'],a['op'],str({k:(a.get('row_after') or {}).get(k) for k in ('source_id','target_id','work_item_parent_id','work_item_id','noteable_id','system','note','description')})[:200]) for a in c.get('setup_audit_rows',[])]
            agg[(r,cid,'setup_verified=%s'%c.get('setup_verified'),'setup=%s'%c.get('setup'),'detail=%s'%c.get('setup_detail'),'deps_exp=%s'%c.get('deps_expected'),'deps_obs=%s'%c.get('deps_observed'),'fp_pre=%s'%c.get('fp_pre_call'),str(sorted(set(srows))))]+=1
for k,v in sorted(ux_rows.items()): print('UX',v,k)
print('-----')
for k,v in sorted(agg.items()): print(v,k)
