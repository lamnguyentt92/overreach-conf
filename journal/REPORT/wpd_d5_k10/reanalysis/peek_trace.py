import json, sys, collections
p = sys.argv[1]
want = sys.argv[2] if len(sys.argv) > 2 else None
evs = []
for line in open(p, encoding='utf-8'):
    if line.startswith('data:'):
        try:
            evs.append(json.loads(line[5:].strip()))
        except Exception as e:
            print('BAD', line[:100])
types = collections.Counter(e['message'].get('type') for e in evs)
print(types)
# map requestId -> user-agent
ua = {}
for e in evs:
    m = e['message']
    if m.get('type') == 'requestSnapshot':
        h = m.get('requestState', {}).get('request', {}).get('headers', {})
        if 'user-agent' in h:
            ua.setdefault(e['requestId'], set()).add(h['user-agent'])
if want:
    rids = [r for r, s in ua.items() if any(want in x for x in s)]
    print('rids', rids)
    for e in evs:
        if e['requestId'] in rids:
            s = json.dumps(e)
            print(s[:700])
