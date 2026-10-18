#!/usr/bin/env python3
"""Fix the Lead Finder workflow:
1. Google Sheets append needs mappingMode=defineBelow with an explicit column map
   (a plain comma-separated `columns` string is rejected by n8n 2.x).
2. Rewire the loop: the 'done' output feeds the filter, and every detail lookup
   returns into the loop.
"""
import json
import shutil
import sqlite3
import time

DB = '/var/lib/docker/volumes/n8n_data/_data/database.sqlite'
WF_ID = 'cIga1pDmBCU3PgBn'

COLUMNS = {
    "business_name": "={{ $json.business_name }}",
    "category": "={{ $json.category }}",
    "area": "={{ $json.area }}",
    "rating": "={{ $json.rating }}",
    "reviews_count": "={{ $json.reviews_count }}",
    "phone": "={{ $json.phone }}",
    "address": "={{ $json.address }}",
    "website": "={{ $json.website }}",
    "has_website": "={{ $json.has_website }}",
    "social_only": "={{ $json.social_only }}",
    "maps_url": "={{ $json.maps_url }}",
    "place_id": "={{ $json.place_id }}",
    "lead_score": "={{ $json.lead_score }}",
    "status": "new",
    "found_at": "={{ $json.found_at }}",
}

shutil.copy2(DB, DB + '.bak-' + time.strftime('%Y%m%d-%H%M%S'))
con = sqlite3.connect(DB)
try:
    cur = con.cursor()
    row = cur.execute('SELECT nodes, connections FROM workflow_entity WHERE id=?',
                      (WF_ID,)).fetchone()
    nodes = json.loads(row[0])
    conns = json.loads(row[1])

    for n in nodes:
        if n.get('type') == 'n8n-nodes-base.googleSheets':
            n['parameters'] = {
                'resource': 'spreadsheet',
                'operation': 'append',
                'documentId': '={{ $("Search Config").first().json.SPREADSHEET_ID }}',
                'sheetName': 'Leads',
                'columns': {'mappingMode': 'defineBelow', 'value': COLUMNS},
                'options': {'insertRows': True},
            }
            # n8n 2.x rejects a node that sets BOTH onError and continueOnFail.
            n.pop('continueOnFail', None)
            n['onError'] = 'continueRegularOutput'
            print('fixed Sheets node')

    # loop: [0]=done -> Filter, [1]=loop body -> Fetch Details
    conns['Loop Places'] = {'main': [
        [{'node': 'Filter Qualified', 'type': 'main', 'index': 0}],
        [{'node': 'Fetch Place Details', 'type': 'main', 'index': 0}],
    ]}
    conns['Fetch Place Details'] = {'main': [
        [{'node': 'Flatten Detail', 'type': 'main', 'index': 0}],
    ]}
    conns['Flatten Detail'] = {'main': [
        [{'node': 'Loop Places', 'type': 'main', 'index': 0}],
    ]}
    conns['Filter Qualified'] = {'main': [
        [{'node': 'Write to Google Sheet', 'type': 'main', 'index': 0}],
    ]}
    print('rewired loop')

    cur.execute('UPDATE workflow_entity SET nodes=?, connections=? WHERE id=?',
                (json.dumps(nodes, separators=(',', ':')),
                 json.dumps(conns, separators=(',', ':')), WF_ID))
    con.commit()
    print('saved')
finally:
    con.close()
