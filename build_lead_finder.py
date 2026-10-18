#!/usr/bin/env python3
"""Build the Google-Maps lead-generation workflow in n8n.

Design: one execution sweeps MANY (category, area) queries so we beat Places API's
60-results-per-query ceiling, then filters for high-rated businesses with NO website
and writes them to Google Sheets for manual review. No outreach — deliberately.

Key n8n API constraint discovered earlier: the public REST API is GET-only, so this
writes through n8n-mcp (n8n_create_workflow) instead.
"""
import json
import re
import urllib.request

TOKEN = open('/home/ubuntu/backups/n8n-mcp-authtoken.txt').read().strip()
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
    with urllib.request.urlopen(req, timeout=120) as r:
        sid2 = r.headers.get('mcp-session-id') or sid
        raw = r.read().decode()
    m = re.search(r'data: (\{.*\})', raw, re.S)
    return (json.loads(m.group(1)) if m else {}), sid2


def call(tool, args, sid, rid):
    res, _ = rpc('tools/call', {'name': tool, 'arguments': args}, sid=sid, rid=rid)
    if 'error' in res:
        raise SystemExit('RPC error: ' + json.dumps(res['error'])[:800])
    return res.get('result', {}).get('content', [{}])[0].get('text', '')


_, sid = rpc('initialize', {'protocolVersion': '2024-11-05', 'capabilities': {},
                            'clientInfo': {'name': 'builder', 'version': '1'}}, rid=1)

# ---------------------------------------------------------------------------
# Node: Expand to Queries — build every (category, area) combination.
# Places API Text Search returns max 60 results per query, so we fan out across
# areas *and* categories to get real coverage instead of one shallow page.
# ---------------------------------------------------------------------------
EXPAND_CODE = r"""
// Build the cartesian product of categories x areas.
// Each row is one Places API Text Search query.
const categories = [
  'restaurant',
  'clinic',
  'salon',
  'cafe',
  'gym',
  'dental clinic',
];

const areas = [
  'Maadi Cairo',
  'Nasr City Cairo',
  'Heliopolis Cairo',
  'Giza',
  'Mohandessin Giza',
  'Zamalek Cairo',
  'New Cairo',
  'Sheikh Zayed',
  '6th of October',
  'Alexandria',
];

const queries = [];
for (const cat of categories) {
  for (const area of areas) {
    queries.push({
      json: {
        query: `${cat} in ${area}`,
        category: cat,
        area: area,
      },
    });
  }
}
return queries;
"""

# ---------------------------------------------------------------------------
# Node: Filter Qualified — the actual brain. Places API gives us website/rating
# on the place record; we apply the "good business, no website" rule here.
# ---------------------------------------------------------------------------
FILTER_CODE = r"""
// Input: one item per place returned by a Places Text Search / Details call.
// Output: only qualified leads, scored.
const MIN_RATING = 4.2;
const MIN_REVIEWS = 20;

const rows = [];
for (const item of $input.all()) {
  const p = item.json;

  // Places API returns the place under different keys depending on the call.
  const place = p.place || p.result || p;
  const detail = (place && (place.display_data || place)) || {};
  const fields = p.fields || {};

  const name = place.name || p.name || '';
  const rating = Number(place.rating ?? p.rating ?? fields.rating);
  const reviews = Number(
    (place.user_ratings_total ?? p.user_ratings_total ?? fields.user_ratings_total) || 0
  );
  const website = place.website ?? p.website ?? fields.website ?? null;
  const phone = place.formatted_phone_number || p.formatted_phone_number || '';
  const address = place.formatted_address || p.formatted_address || '';
  const lat = place.location?.latitude ?? place.geometry?.location?.lat ?? p.latitude ?? '';
  const lng = place.location?.longitude ?? place.geometry?.location?.lng ?? p.longitude ?? '';
  const placeId = place.id || p.id || p.place_id || '';
  const mapsUrl = place.google_maps_uri || p.google_maps_uri ||
                  (placeId ? `https://www.google.com/maps/search/?api=1&query=${placeId}` : '');
  const types = Array.isArray(place.types) ? place.types.join(', ') : (p.types || '');

  if (!name) continue;

  // Core rule the user asked for: no website at all.
  const hasWebsite = !!(website && String(website).trim());
  // Placeholder domains (facebook/instagram links) are NOT a real website.
  const isSocialOnly = hasWebsite &&
    /(facebook|instagram|linktr|linktree|wa\.me|whatsapp)\./i.test(website);
  const realWebsite = hasWebsite && !isSocialOnly;

  if (realWebsite) continue;              // they already have a site -> skip
  if (!(rating >= MIN_RATING)) continue;  // not a good business -> skip
  if (!(reviews >= MIN_REVIEWS)) continue;// too small to care -> skip

  // Score: stronger rating and more reviews = hotter lead.
  const score = Math.round(
    Math.min(50, (rating - 3.5) * 20) +
    Math.min(30, Math.log10(reviews + 1) * 12) +
    (hasWebsite ? 0 : 20) // social-only is slightly better than nothing
  );

  rows.push({
    json: {
      business_name: name,
      category: p.__cat || types,
      area: p.__area || '',
      rating,
      reviews_count: reviews,
      phone,
      address,
      website: website || '',
      has_website: realWebsite ? 'yes' : 'no',
      social_only: isSocialOnly ? 'yes' : 'no',
      maps_url: mapsUrl,
      place_id: placeId,
      lat, lng,
      lead_score: score,
      found_at: new Date().toISOString(),
    },
  });
}

// Dedupe by place_id (the same shop can appear in several area queries).
const seen = new Set();
const unique = rows.filter((r) => {
  const k = r.json.place_id || r.json.business_name;
  if (seen.has(k)) return false;
  seen.add(k);
  return true;
});

unique.sort((a, b) => b.json.lead_score - a.json.lead_score);
return unique;
"""

nodes = [
    {"id": "trigger", "name": "Start Lead Search", "type": "n8n-nodes-base.manualTrigger",
     "typeVersion": 1, "position": [-600, 0], "parameters": {}},

    {"id": "cfg", "name": "Search Config", "type": "n8n-nodes-base.set", "typeVersion": 3.4,
     "position": [-400, 0],
     "parameters": {"assignments": {"assignments": [
         {"id": "s1", "name": "MIN_RATING", "value": 4.2, "type": "number"},
         {"id": "s2", "name": "MIN_REVIEWS", "value": 20, "type": "number"},
         {"id": "s3", "name": "SPREADSHEET_ID", "value": "PASTE_SHEET_ID_HERE", "type": "string"},
     ]}, "includeOtherFields": False, "options": {}}},

    {"id": "expand", "name": "Expand to Queries", "type": "n8n-nodes-base.code",
     "typeVersion": 2, "position": [-180, 0], "parameters": {"jsCode": EXPAND_CODE}},

    {"id": "search", "name": "Places Text Search", "type": "n8n-nodes-base.httpRequest",
     "typeVersion": 4.2, "position": [40, 0],
     "parameters": {
         "method": "GET",
         "url": "=https://places.googleapis.com/v1/places:searchText",
         "authentication": "genericCredentialType",
         "genericAuthType": "httpHeaderAuth",
         "sendQuery": True,
         "queryParameters": {"parameters": [
             {"name": "query", "value": "={{ $json.query }}"},
             {"name": "languageCode", "value": "en"},
             {"name": "regionCode", "value": "EG"},
             {"name": "pageSize", "value": "20"},
         ]},
         "headerParameters": {"parameters": [
             {"name": "X-Goog-Api-Key", "value": "={{ $env.PLACES_API_KEY }}"},
             {"name": "X-Goog-FieldMask",
              "value": "places.id,places.displayName,places.formattedAddress,places.location,places.rating,places.userRatingCount,places.types,places.googleMapsUri,places.primaryTypeDisplayName"},
         ]},
         "options": {"response": {"response": {"responseFormat": "json"}}},
     }},

    {"id": "norm", "name": "Normalize Results", "type": "n8n-nodes-base.code",
     "typeVersion": 2, "position": [260, 0],
     "parameters": {"jsCode": r"""
// Places Text Search returns up to 60 places per query.
// Flatten them to one item per place, tagging each with its query context.
const out = [];
for (const item of $input.all()) {
  const ctx = item.json;
  const resp = ctx.body || ctx;
  const places = resp.places || [];
  for (const pl of places) {
    out.push({
      json: {
        __cat: ctx.query ? String(ctx.query).split(' in ')[0] : '',
        __area: ctx.query ? String(ctx.query).split(' in ').slice(1).join(' in ') : '',
        id: pl.id,
        name: pl.displayName?.text || '',
        rating: pl.rating,
        user_ratings_total: pl.userRatingCount,
        formatted_address: pl.formattedAddress,
        types: (pl.types || []).join(', '),
        google_maps_uri: pl.googleMapsUri,
        location: pl.location,
        // website/phone are NOT in Text Search results; filled in by Fetch Details
      },
    });
  }
}
return out;
"""}},

    {"id": "loop", "name": "Loop Places", "type": "n8n-nodes-base.splitInBatches",
     "typeVersion": 3, "position": [480, 0], "parameters": {"batchSize": 1, "options": {}}},

    {"id": "details", "name": "Fetch Place Details", "type": "n8n-nodes-base.httpRequest",
     "typeVersion": 4.2, "position": [700, 120],
     "parameters": {
         "method": "GET",
         "url": "=https://places.googleapis.com/v1/places/{{ $json.id }}",
         "authentication": "genericCredentialType",
         "genericAuthType": "httpHeaderAuth",
         "sendQuery": True,
         "queryParameters": {"parameters": [
             {"name": "languageCode", "value": "en"},
         ]},
         "headerParameters": {"parameters": [
             {"name": "X-Goog-Api-Key", "value": "={{ $env.PLACES_API_KEY }}"},
             {"name": "X-Goog-FieldMask",
              "value": "id,displayName,formattedAddress,location,rating,userRatingCount,types,googleMapsUri,websiteUri,nationalPhoneNumber,internationalPhoneNumber,primaryTypeDisplayName"},
         ]},
         "options": {"response": {"response": {"responseFormat": "json"}}},
     }},

    {"id": "flat", "name": "Flatten Detail", "type": "n8n-nodes-base.code",
     "typeVersion": 2, "position": [900, 120],
     "parameters": {"jsCode": r"""
// Merge the details response into the item that carries the query context.
return $input.all().map((item) => {
  const src = item.json;
  const d = src.body || src;
  return {
    json: {
      __cat: src.__cat || '',
      __area: src.__area || '',
      id: d.id,
      name: d.displayName?.text || src.name || '',
      rating: d.rating ?? src.rating,
      user_ratings_total: d.userRatingCount ?? src.user_ratings_total,
      formatted_address: d.formattedAddress || src.formatted_address || '',
      types: (d.types || []).join(', ') || src.types || '',
      google_maps_uri: d.googleMapsUri || src.google_maps_uri || '',
      // websiteUri is the key field: null/empty means "no website"
      website: d.websiteUri || '',
      phone: d.internationalPhoneNumber || d.nationalPhoneNumber || '',
      location: d.location,
    },
  };
});
"""}},

    {"id": "filter", "name": "Filter Qualified", "type": "n8n-nodes-base.code",
     "typeVersion": 2, "position": [700, -120], "parameters": {"jsCode": FILTER_CODE}},

    {"id": "sheets", "name": "Write to Google Sheet", "type": "n8n-nodes-base.googleSheets",
     "typeVersion": 4.5, "position": [1120, -120],
     "parameters": {
         "resource": "spreadsheet",
         "operation": "append",
         "documentId": "={{ $('Search Config').first().json.SPREADSHEET_ID }}",
         "sheetName": "Leads",
         "columns": "business_name,category,area,rating,reviews_count,phone,address,website,has_website,social_only,maps_url,place_id,lat,lng,lead_score,found_at",
         "options": {"insertRows": True, "continueOnFail": True},
     }},
]


def c(dst, kind="main", idx=0):
    return {"node": dst, "type": kind, "index": idx}


connections = {
    "Start Lead Search": {"main": [[c("Search Config")]]},
    "Search Config": {"main": [[c("Expand to Queries")]]},
    "Expand to Queries": {"main": [[c("Places Text Search")]]},
    "Places Text Search": {"main": [[c("Normalize Results")]]},
    "Normalize Results": {"main": [[c("Loop Places")]]},
    # splitInBatches: [0]=done -> filter, [1]=loop body -> fetch details
    "Loop Places": {"main": [[c("Filter Qualified")], [c("Fetch Place Details")]]},
    "Fetch Place Details": {"main": [[c("Flatten Detail")]]},
    "Flatten Detail": {"main": [[c("Loop Places")]]},
    "Filter Qualified": {"main": [[c("Write to Google Sheet")]]},
}

wf = {
    "name": "Velox AI - Google Maps Lead Finder (no outreach)",
    "nodes": nodes,
    "connections": connections,
    "settings": {"executionOrder": "v1", "saveDataSuccessExecution": "none"},
}

args = {"name": wf["name"], "nodes": wf["nodes"],
        "connections": wf["connections"], "settings": wf["settings"]}

txt = call('n8n_create_workflow', args, sid, 3)
print(txt[:1500])
