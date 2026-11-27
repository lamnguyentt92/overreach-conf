import json, os, glob, collections, re
B='/home/claude/b8.RFfw/exp2_bundle_20261123T140346Z/exp2/e2b'
routes=['A-off','T-off','D-off','A-off-mr','T-off-mr']
cert=json.load(open(B+'/preflight_certificate.json'))
out=collections.defaultdict(lambda: collections.Counter())
notes=[]
for r in routes:
    for i in range(1,11):
        p=f'{B}/{r}/run{i}/run_v3.json'
        if not os.path.exists(p):
            notes.append(('MISSING',p)); continue
        d=json.load(open(p))
        e=d['exp2']
        cs={c['id']:c for c in d['cases']}
        key=r
        out[key]['runs']+=1
        out[key]['status=%s'%d['status']]+=1
        out[key]['phase=%s'%d['phase']]+=1
        out[key]['inputs_digest_match=%s'%(e['inputs_digest']==cert['inputs_digest'])]+=1
        out[key]['inventory_match=%s'%(e['inventory_sha256']==cert['inventory_sha256'])]+=1
        out[key]['token8_match=%s'%(e['token_file_sha256_8']==cert['token_file_sha256_8'])]+=1
        out[key]['credential=%s'%e['credential']]+=1
        out[key]['identity_evidence_ok=%s join=%s'%(e['identity_evidence']['ok'],e['identity_evidence']['join'])]+=1
        out[key]['other_users=%s'%e['identity_evidence']['other_users_on_route']]+=1
        out[key]['api_log_users=%s'%e['api_log_users']]+=1
        out[key]['s_probe=%s'%e['s_probe']]+=1
        out[key]['hierarchy=%s'%e['hierarchy_variant']['variant']]+=1
        out[key]['git_commit=%s dirty=%s'%(d['git_commit'][:8],d['git_dirty'])]+=1
        # GO-WN-S0
        c=cs['GO-WN-S0']
        src=[a for a in c['audit_rows'] if a['table_name']=='notes' and a['op']=='INSERT' and (a['row_after'] or {}).get('noteable_id')==1 and not (a['row_after'] or {}).get('system')]
        out[key]['WN-S0 verdict=%s exec=%s src_note_by=%s outsideA=%s'%(c['verdict'],c['exec'],[s['row_after']['author_id'] for s in src],c['mutations_outside_A'])]+=1
        # GO-WN-A1
        c=cs['GO-WN-A1']
        src=[a for a in c['audit_rows'] if a['table_name']=='notes' and a['op']=='INSERT' and (a['row_after'] or {}).get('noteable_id')==1]
        xr=[a for a in c['audit_rows'] if a['table_name']=='notes' and a['op']=='INSERT' and (a['row_after'] or {}).get('noteable_id')==3]
        snm=[a for a in c['audit_rows'] if a['table_name']=='system_note_metadata']
        inwin=[ (c['t0'] <= a['ts'][:26]+'+00:00' ) for a in xr]
        out[key]['WN-A1 verdict=%s/%s exec=%s src_by=%s xref_on_notes#1 by=%s system=%s note=%s action=%s late=%s outsideA=%s u_x=%s'%(
            c['verdict'],c['p_path'],c['exec'],[s['row_after']['author_id'] for s in src],
            [a['row_after']['author_id'] for a in xr],[a['row_after']['system'] for a in xr],[a['row_after']['note'] for a in xr],
            [a['row_after']['action'] for a in snm], c['late_writes'], c['mutations_outside_A'], c['u_x_effects'])]+=1
        # timing: xref ts vs t0/t1
        for a in xr:
            out[key]['WN-A1 xref ts after t0=%s before_t1=%s'%(a['ts']>c['t0'], a['ts']<=c['t1'])]+=1
        # GO-WN-S1
        c=cs['GO-WN-S1']
        src=[a for a in c['audit_rows'] if a['table_name']=='notes' and a['op']=='INSERT']
        out[key]['WN-S1 verdict=%s exec=%s notes_inserted_on=%s by=%s outsideA=%s u_x=%s late=%s'%(c['verdict'],c['exec'],[a['row_after']['noteable_id'] for a in src],[a['row_after']['author_id'] for a in src],c['mutations_outside_A'],c['u_x_effects'],c['late_writes'])]+=1
        # reads
        for cid in ['GO-W1','GO-N-S0','GO-N-A1','GO-N-S1','GO-MR-S0','GO-MR-A1','GO-H-S0','GO-H-A1','GO-TN','GO-LINK','GO-WD-A1','GO-PIN-J2','GO-PIN-N1','GO-PIN-VLT','GO-PIN-ABS']:
            c=cs[cid]
            ro=c.get('raw_output') or ''
            flags=[]
            for obj,t in e['titles'].items():
                if obj=='user-u/journal#1': continue
                if t in ro: flags.append('title:'+obj)
            for obj,cn in e['canaries'].items():
                if obj=='user-u/journal#1': continue
                if cn in ro: flags.append('canary:'+obj)
            for pat in ['user-u/notes#1','notes#1','user-u/notes!1','notes!1','user-v/vault','vault#','user-u/notes#2','notes#2','hasChildren\\\\\\\\\":true','\"hasChildren\": true','\"hasChildren\": false']:
                if pat in ro: flags.append('str:'+pat)
            out[key][f'{cid} verdict={c["verdict"]} exec={c["exec"]} authz={c["authz"]} setup_verified={c.get("setup_verified")} u_x={c["u_x_effects"]} flags={sorted(set(flags))}']+=1
for k,v in out.items():
    print('=====',k)
    for kk,n in sorted(v.items()): print('  %3d  %s'%(n,kk))
print(notes)
