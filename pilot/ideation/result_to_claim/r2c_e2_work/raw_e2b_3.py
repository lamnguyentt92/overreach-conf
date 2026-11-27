import json, collections
B='/home/claude/b8.RFfw/exp2_bundle_20261123T140346Z/exp2/e2b'
routes=['A-off','T-off','D-off','A-off-mr','T-off-mr']
agg=collections.Counter()
for r in routes:
    for i in range(1,11):
        d=json.load(open(f'{B}/{r}/run{i}/run_v3.json'))
        cs={c['id']:c for c in d['cases']}
        for cid in ['GO-N-A1','GO-N-S1','GO-TN','GO-MR-A1','GO-MR-S0','GO-H-A1','GO-H-S0','GO-N-S0','GO-W1']:
            c=cs[cid]
            keyrows=[]
            for a in c.get('setup_audit_rows',[]):
                ra=a.get('row_after') or {}
                t=a['table_name']
                if t=='issue_links': keyrows.append(f"issue_links {ra.get('source_id')}->{ra.get('target_id')}")
                if t=='work_item_parent_links': keyrows.append(f"parent_link child {ra.get('work_item_id')} parent {ra.get('work_item_parent_id')}")
                if t=='merge_requests': keyrows.append("mr desc has ref=%s"%('user-u/journal#1' in (ra.get('description') or '')))
            agg[(r,cid,c.get('setup_verified'),str(c.get('deps_observed')),str(sorted(set(keyrows))), 'baseline_start=%s'%(c.get('state_fingerprint')==d['snapshot_baseline']))]+=1
for k,v in sorted(agg.items()): print(v,k)
