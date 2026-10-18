#!/usr/bin/env python3
"""Replace the three Together.ai image body params from '={{ N }}' strings to real
numeric JSON literals, in the n8n draft (workflow_entity.nodes).

n8n 2.x keeps a draft (workflow_entity) separate from published versions
(workflow_history); the public API serves the draft, which is why n8n-mcp's
full_replace reported success without changing the stored value. n8n must be
stopped while this runs to avoid a write race and stale cache.
"""
import json
import shutil
import sqlite3
import time

DB = '/var/lib/docker/volumes/n8n_data/_data/database.sqlite'
WF_ID = 'xhQXCPYXlvXWTUXs'
NUMERIC = {'width': 1024, 'height': 1024, 'steps': 4}

shutil.copy2(DB, DB + '.bak-' + time.strftime('%Y%m%d-%H%M%S'))
con = sqlite3.connect(DB)
try:
    cur = con.cursor()
    row = cur.execute('SELECT nodes FROM workflow_entity WHERE id=?', (WF_ID,)).fetchone()
    if not row:
        raise SystemExit('workflow not found in draft')
    nodes = json.loads(row[0])

    changed = []
    for n in nodes:
        params = n.get('parameters') or {}
        bps = (params.get('bodyParameters') or {}).get('parameters')
        if not bps:
            continue
        names = {b.get('name') for b in bps}
        if not set(NUMERIC) <= names:
            continue
        for b in bps:
            if b.get('name') in NUMERIC and b.get('value') != NUMERIC[b['name']]:
                b['value'] = NUMERIC[b['name']]
                changed.append(f"{n['name']}.{b['name']}={NUMERIC[b['name']]}")

    print('changed:', changed or 'nothing to change')
    if changed:
        cur.execute('UPDATE workflow_entity SET nodes=? WHERE id=?',
                    (json.dumps(nodes, separators=(',', ':')), WF_ID))
        con.commit()
        print('draft updated')
finally:
    con.close()
