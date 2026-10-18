#!/usr/bin/env python3
"""Fix Together.ai image params: send real numbers, not '={{ 1024 }}' strings.

Reads the CURRENT workflow via n8n-mcp, edits ONLY the three numeric body
parameters on the Together.ai image node, and writes it back with
n8n_update_full_workflow. Manual UI edits (renames/reordering) are preserved
because we start from the live state.
"""
import json, re, urllib.request

TOKEN = open('/home/ubuntu/backups/n8n-mcp-authtoken.txt').read().strip()
WF_ID = 'xhQXCPYXlvXWTUXs'
URL = 'http://localhost:3000/mcp'


def rpc(method, params=None, sid=None, rid=1):
    body = {'jsonrpc': '2.0', 'id': rid, 'method': method}
    if params is not None:
        body['params'] = params
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method='POST')
    req.add_header('Authorization', f'Bearer {TOKEN}')
    req.add_header('Content-Type', 'application/json')
    req.add_header('Accept', 'application/json, text/event-stream')
    if sid:
        req.add_header('mcp-session-id', sid)
    with urllib.request.urlopen(req, timeout=90) as r:
        sid2 = r.headers.get('mcp-session-id') or sid
        raw = r.read().decode()
    m = re.search(r'data: (\{.*\})', raw, re.S)
    return (json.loads(m.group(1)) if m else {}), sid2


def call(tool, args, sid, rid):
    res, _ = rpc('tools/call', {'name': tool, 'arguments': args}, sid=sid, rid=rid)
    return res.get('result', {}).get('content', [{}])[0].get('text', '')


_, sid = rpc('initialize', {'protocolVersion': '2024-11-05', 'capabilities': {},
                            'clientInfo': {'name': 'fixer', 'version': '1'}}, rid=1)

# 1. read current structure
txt = call('n8n_get_workflow', {'id': WF_ID, 'mode': 'full'}, sid, 2)
wf = json.loads(txt)['data']
print('read:', wf.get('name'), '| nodes:', len(wf['nodes']))

# 2. fix numeric params
NUMERIC = {'width': 1024, 'height': 1024, 'steps': 4}
changed = []
for n in wf['nodes']:
    if n.get('type') != 'n8n-nodes-base.httpRequest':
        continue
    bps = n.get('parameters', {}).get('bodyParameters', {}).get('parameters', [])
    names = {b.get('name') for b in bps}
    if not {'width', 'height', 'steps'} <= names:
        continue
    for b in bps:
        if b.get('name') in NUMERIC:
            b['value'] = NUMERIC[b['name']]
            changed.append(f"{n['name']}.{b['name']}={NUMERIC[b['name']]}")

print('changed:', changed or 'nothing')

# 3. write back
args = {
    'id': WF_ID,
    'workflow': {'name': wf['name'], 'nodes': wf['nodes'], 'connections': wf['connections']},
    'type': 'full_replace',
}
out = call('n8n_update_full_workflow', args, sid, 3)
print(out[:500])
