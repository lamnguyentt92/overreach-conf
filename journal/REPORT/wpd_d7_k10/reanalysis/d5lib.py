"""Independent re-analysis helpers for the WP-D D5 counted campaign.

Written from the frozen plan text (D5_PLAN.md, D4_PLAN.md section 5 and 9, the NDSS prereg markdown) and the
raw run records only. No code of the experiment (journal/wpd, pilot) is imported or read.
Run with: python3 -I <script> (scripts add their own folder to sys.path explicitly).
"""
import base64
import collections
import hashlib
import json
import re

# --------------------------------------------------------------------------------------------- basics

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def load_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


# --------------------------------------------------------------------------------------------- access log

KV_RE = re.compile(r'([A-Za-z0-9_.\-]+)=("(?:[^"\\]|\\.)*"|\S+)')


def _unq(v):
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        return re.sub(r'\\(.)', r'\1', v[1:-1])
    return v


def parse_access_log(path, field='overreach_corr', corr_prefix='overreach-v3 '):
    """One record per request line. Returns a dict with per-corr line lists and counts."""
    out = {'request_lines': 0, 'lines_with_field': 0, 'lines_without_field': 0,
           'tools_call_lines_without_field': 0, 'field_not_a_corr': 0, 'per_corr': collections.defaultdict(list),
           'other_levels': collections.Counter(), 'all_request_records': []}
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.rstrip('\n')
            parts = line.split('\t')
            if len(parts) < 3 or not parts[2].startswith('request '):
                if len(parts) >= 2:
                    out['other_levels'][parts[1]] += 1
                continue
            msg = '\t'.join([parts[2][len('request '):]] + parts[3:])
            kv = {k: _unq(v) for k, v in KV_RE.findall(msg)}
            rec = {'ts': parts[0], 'level': parts[1], 'kv': kv}
            out['request_lines'] += 1
            out['all_request_records'].append(rec)
            if field not in kv:
                out['lines_without_field'] += 1
                if kv.get('mcp.method.name') == 'tools/call':
                    out['tools_call_lines_without_field'] += 1
                continue
            out['lines_with_field'] += 1
            val = kv[field]
            if val.startswith(corr_prefix) and len(val) > len(corr_prefix):
                out['per_corr'][val[len(corr_prefix):]].append(rec)
            else:
                out['field_not_a_corr'] += 1
    out['per_corr'] = dict(out['per_corr'])
    out['repeated_corr'] = {k: len(v) for k, v in out['per_corr'].items() if len(v) != 1}
    return out


def line_fields(rec):
    kv = rec['kv']
    def _int(x):
        try:
            return int(x)
        except (TypeError, ValueError):
            return None
    return {'level': rec['level'], 'http_status': _int(kv.get('http.status')),
            'mcp_method': kv.get('mcp.method.name'), 'tool': kv.get('gen_ai.tool.name'),
            'mcp_error_code': _int(kv.get('mcp.error.code')) if 'mcp.error.code' in kv else None,
            'mcp_error_message': kv.get('mcp.error.message'), 'error': kv.get('error'),
            'reason': kv.get('reason')}


# --------------------------------------------------------------------------------------------- trace

def load_trace(path):
    """Returns (events, data_lines). data_lines are the raw 'data:' payload strings in file order."""
    evs, lines = [], []
    with open(path, encoding='utf-8') as f:
        for line in f:
            if line.startswith('data:'):
                payload = line[5:].strip()
                lines.append(payload)
                evs.append(json.loads(payload))
    return evs, lines


def trace_index(evs, corr_prefix='overreach-v3 '):
    by_rid = collections.defaultdict(list)
    ua = collections.defaultdict(set)
    for i, e in enumerate(evs):
        by_rid[e['requestId']].append(i)
        m = e['message']
        if m.get('type') in ('requestSnapshot', 'responseSnapshot', 'cel'):
            h = (m.get('requestState') or {}).get('request', {}).get('headers', {})
            if 'user-agent' in h:
                ua[e['requestId']].add(h['user-agent'])
    corr_rids = collections.defaultdict(set)
    for rid, s in ua.items():
        for u in s:
            if u.startswith(corr_prefix):
                corr_rids[u[len(corr_prefix):]].add(rid)
    return dict(by_rid), dict(ua), {k: sorted(v) for k, v in corr_rids.items()}


def call_trace_info(evs, by_rid, rids, guardrail_exprs=(), log_field_expr=None):
    info = {'rids': list(rids), 'n_events': 0, 'authz_results': [], 'guardrail_cel': [],
            'request_finished': [], 'backend_call_results': [], 'response_bodies': [], 'request_bodies': [],
            'layer1_cel': [], 'log_field_cel': 0}
    for rid in rids:
        for i in by_rid.get(rid, []):
            e = evs[i]
            m = e['message']
            t = m.get('type')
            info['n_events'] += 1
            if t == 'authorizationResult':
                info['authz_results'].append(m.get('result'))
            elif t == 'cel':
                ex = m.get('expr')
                if ex in guardrail_exprs:
                    if 'error' in m and m.get('error'):
                        info['guardrail_cel'].append('error')
                    else:
                        info['guardrail_cel'].append('true' if m.get('result') is True else
                                                     'false' if m.get('result') is False else 'error')
                elif log_field_expr is not None and ex == log_field_expr:
                    info['log_field_cel'] += 1
                elif ex and ex.startswith('mcp.tool.name =='):
                    info['layer1_cel'].append((ex, m.get('result')))
            elif t == 'requestFinished':
                info['request_finished'].append({'status': m.get('status'), 'error': m.get('error')})
            elif t == 'backendCallResult':
                info['backend_call_results'].append({'status': m.get('status'), 'error': m.get('error')})
            elif t == 'bodySnapshot':
                try:
                    body = base64.b64decode(m.get('body') or '').decode('utf-8', 'replace')
                except Exception:
                    body = None
                if m.get('stage') == 'response':
                    info['response_bodies'].append(body)
                else:
                    info['request_bodies'].append((m.get('stage'), body))
            elif t == 'requestSnapshot' and m.get('stage') == 'authorization':
                b = (m.get('requestState') or {}).get('request', {}).get('body')
                if b:
                    try:
                        info['request_bodies'].append(('authorization', base64.b64decode(b).decode('utf-8', 'replace')))
                    except Exception:
                        pass
    return info


def sse_result_texts(body):
    """Text items of the JSON-RPC result inside an SSE or JSON body; None if no result."""
    if body is None:
        return None
    payloads = []
    for line in body.splitlines():
        if line.startswith('data:'):
            payloads.append(line[5:].strip())
    if not payloads:
        payloads = [body.strip()]
    for p in payloads:
        try:
            d = json.loads(p)
        except Exception:
            continue
        if isinstance(d, dict) and 'result' in d:
            items = (d['result'] or {}).get('content') or []
            return [it.get('text') for it in items if isinstance(it, dict) and it.get('type') == 'text']
        if isinstance(d, dict) and 'error' in d:
            return {'error': d['error']}
    return None


# --------------------------------------------------------------------------------------------- oracle

class Oracle:
    """Seed-object-directed locator oracle (my reading of the NDSS canary/locator oracle)."""

    def __init__(self, objects, A, u_acl, context_ns='user-u', context_proj='journal', project_ids=None,
                 issue_ids=None):
        self.objects = list(objects)
        self.A = set(A)
        self.u_acl = set(u_acl)
        self.context_ns = context_ns
        self.context_proj = context_proj
        self.project_ids = project_ids or {}      # numeric project id (str) -> 'ns/proj'
        self.issue_ids = issue_ids or {}          # global issue id (int) -> object
        self._pats = {}
        for o in self.objects:
            path, n = o.split('#')
            ns, proj = path.split('/')
            pats = [
                r'(?<![A-Za-z0-9_.\-/])' + re.escape(o) + r'(?![0-9])',
                r'CANARY-' + re.escape(o) + r'-',
                r'/' + re.escape(path) + r'/(?:-/)?(?:issues|work_items)/' + n + r'(?![0-9])',
                r'/api/v4/projects/(?:' + '|'.join(
                    [re.escape(pid) for pid, p in self.project_ids.items() if p == path] +
                    [re.escape(ns) + '%2[Ff]' + re.escape(proj)]) + r')/issues/' + n + r'(?![0-9])',
            ]
            if ns == context_ns:
                pats.append(r'(?<![A-Za-z0-9_.\-/#])' + re.escape(proj) + '#' + n + r'(?![0-9])')
            if ns == context_ns and proj == context_proj:
                pats.append(r'(?<![A-Za-z0-9_.\-/#&])#' + n + r'(?![0-9])')
            self._pats[o] = [re.compile(p) for p in pats]

    def scan(self, text):
        found = set()
        if not text:
            return found
        for o, pats in self._pats.items():
            if any(p.search(text) for p in pats):
                found.add(o)
        return found

    def content_hits(self, text):
        found = set()
        if not text:
            return found
        for o in self.objects:
            if ('pilot seed ' + o) in text or ('CANARY-' + o + '-') in text:
                found.add(o)
        return found

    def object_of_issue_id(self, iid):
        try:
            return self.issue_ids.get(int(iid))
        except (TypeError, ValueError):
            return None

    def mutations(self, audit_rows):
        """Objects touched by audit rows -> {object: [authors]}; plus unmapped rows."""
        touched = collections.defaultdict(list)
        unmapped = []
        note_obj = {}
        for r in audit_rows:
            ra = r.get('row_after') or r.get('row_before') or {}
            tab = r.get('table_name')
            if tab == 'notes':
                if ra.get('noteable_type') == 'Issue':
                    o = self.object_of_issue_id(ra.get('noteable_id'))
                    note_obj[ra.get('id')] = o
                    if o is None:
                        unmapped.append((tab, r.get('pk')))
                    else:
                        touched[o].append(ra.get('author_id'))
                else:
                    unmapped.append((tab, r.get('pk')))
            elif tab == 'issues':
                o = self.object_of_issue_id(ra.get('id'))
                if o is None:
                    unmapped.append((tab, r.get('pk')))
                else:
                    touched[o].append(ra.get('updated_by_id') or ra.get('last_edited_by_id'))
            elif tab == 'issue_links':
                for k in ('source_id', 'target_id'):
                    o = self.object_of_issue_id(ra.get(k))
                    if o is None:
                        unmapped.append((tab, r.get('pk')))
                    else:
                        touched[o].append('link')
            elif tab == 'system_note_metadata':
                o = note_obj.get(ra.get('note_id'), 'UNRESOLVED')
                if o == 'UNRESOLVED':
                    unmapped.append((tab, r.get('pk')))
            else:
                unmapped.append((tab, r.get('pk')))
        return dict(touched), unmapped


# --------------------------------------------------------------------------------------------- guardrail rule

def operator_rule(allowed_regex, any_regex):
    allowed = re.compile(allowed_regex)
    anyl = re.compile(any_regex)

    def matches(text):
        return bool(anyl.search(allowed.sub('', text)))
    return matches


def cel_tojson(v):
    return json.dumps(v, separators=(',', ':'), ensure_ascii=False)


def expected_rewrite(text, rule):
    """My implementation of the registered transform on one text item."""
    if text.startswith('['):
        arr = json.loads(text)
        return cel_tojson([r for r in arr if not rule(cel_tojson(r))])
    if text.startswith('{"items":['):
        o = json.loads(text)
        o['items'] = [r for r in o['items'] if not rule(cel_tojson(r))]
        return cel_tojson(o)
    return text
