#!/usr/bin/env python3
"""Fix: WhatsApp node instanceName 'Velox' -> 'velox' (Evolution instance names are
case-sensitive), and remoteJid should come from the looped group item, not be
hardcoded to one group.

Edits workflow_entity.nodes in the n8n SQLite draft directly (n8n must be stopped).
"""
import json
import shutil
import sqlite3
import time

DB = '/var/lib/docker/volumes/n8n_data/_data/database.sqlite'
WF_ID = 'xhQXCPYXlvXWTUXs'

shutil.copy2(DB, DB + '.bak-' + time.strftime('%Y%m%d-%H%M%S'))
con = sqlite3.connect(DB)
try:
    cur = con.cursor()
    nodes = json.loads(
        cur.execute('SELECT nodes FROM workflow_entity WHERE id=?', (WF_ID,)).fetchone()[0])

    changed = []
    for n in nodes:
        if not n.get('type', '').endswith('evolutionApi'):
            continue
        p = n['parameters']
        if p.get('instanceName') == 'Velox':
            p['instanceName'] = 'velox'
            changed.append(f"{n['name']}.instanceName: Velox -> velox")
        # target the group from the current loop item instead of a fixed JID
        if p.get('remoteJid') != '={{ $json.remote_jid }}':
            old = p.get('remoteJid')
            p['remoteJid'] = '={{ $json.remote_jid }}'
            changed.append(f"{n['name']}.remoteJid: {old} -> {{{{ $json.remote_jid }}}}")
        # correct mimetype/filename for the PNG that Together.ai returns
        if p.get('mimetype') != 'image/png':
            p['mimetype'] = 'image/png'
            changed.append(f"{n['name']}.mimetype: {p.get('mimetype')} -> image/png")
        if not p.get('fileName'):
            p['fileName'] = 'velox-post.png'
            changed.append(f"{n['name']}.fileName -> velox-post.png")

    print('changed:')
    for c in changed:
        print('  -', c)
    if changed:
        cur.execute('UPDATE workflow_entity SET nodes=? WHERE id=?',
                    (json.dumps(nodes, separators=(',', ':')), WF_ID))
        con.commit()
        print('draft updated')
finally:
    con.close()
