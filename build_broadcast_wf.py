#!/usr/bin/env python3
"""Create 'Velox AI - Multi-Group WhatsApp Broadcast' via n8n-mcp."""
import json, re, urllib.request

TOKEN = open('/home/ubuntu/backups/n8n-mcp-authtoken.txt').read().strip()
URL = 'http://localhost:3000/mcp'

def rpc(method, params=None, sid=None, rid=1):
    body = {'jsonrpc':'2.0','id':rid,'method':method}
    if params is not None: body['params'] = params
    data = json.dumps(body).encode()
    req = urllib.request.Request(URL, data=data, method='POST')
    req.add_header('Authorization', f'Bearer {TOKEN}')
    req.add_header('Content-Type','application/json')
    req.add_header('Accept','application/json, text/event-stream')
    if sid: req.add_header('mcp-session-id', sid)
    with urllib.request.urlopen(req, timeout=60) as r:
        sid2 = r.headers.get('mcp-session-id') or sid
        raw = r.read().decode()
    m = re.search(r'data: (\{.*\})', raw, re.S)
    return (json.loads(m.group(1)) if m else {}), sid2

# init
_, sid = rpc('initialize', {'protocolVersion':'2024-11-05','capabilities':{},
    'clientInfo':{'name':'builder','version':'1'}}, rid=1)
rpc('notifications/initialized', {}, sid=sid, rid=2)

GROUPS = [
    ("Velox AI", "120363424503834595@g.us"),
    ("Velox AI | Business Inquiries", "120363423536208513@g.us"),
    ("Velox AI | Official Announcements", "120363423039426324@g.us"),
    ("Velox AI | Innovation Lab", "120363422066673340@g.us"),
    ("Velox AI | Automation Hub", "120363424112914427@g.us"),
    ("Velox AI | Automation Hub 2", "120363423594382389@g.us"),
    ("Velox AI | Automation Lounge", "120363407206791080@g.us"),
]

PARSE_CODE = r"""
// Expand the single generated post into one item per WhatsApp group,
// then loop through them sending with a delay.
const aiOutput = $input.item.json.output;
let clean = aiOutput.replace(/```json/g,'').replace(/```/g,'').trim();
clean = clean.replace(/\n/g,' ').replace(/\r/g,' ').replace(/\t/g,' ');
clean = clean.replace(/,\s*([\]}])/g,'$1');

let post;
try { post = JSON.parse(clean); }
catch (e) { return [{json:{error:'JSON parse failed: '+e.message, raw: aiOutput.slice(0,300)}}]; }

const groups = __GROUPS__;
return groups.map(g => ({
  json: {
    group_name: g[0],
    remote_jid: g[1],
    post_text: post.post_text || post.Final_Content || '',
    image_prompt: post.image_prompt || post.Image_Prompt
      || 'Professional marketing image for Velox AI about ' + ($input.item.json.Topic || 'AI automation')
  }
}));
""".replace('__GROUPS__', json.dumps(GROUPS))

nodes = [
 {"id":"manual","name":"When clicking 'Execute workflow'","type":"n8n-nodes-base.manualTrigger","typeVersion":1,
  "position":[-560,0],"parameters":{}},
 {"id":"set","name":"Set Topic","type":"n8n-nodes-base.set","typeVersion":3.4,
  "position":[-340,0],"parameters":{"assignments":{"assignments":[
      {"id":"a1","name":"Topic","value":"AI Agents for SMEs in Egypt and the Gulf","type":"string"}]},
    "options":{}}},
 {"id":"agent","name":"AI Post Writer","type":"@n8n/n8n-nodes-langchain.agent","typeVersion":1.7,
  "position":[-100,0],"parameters":{
    "promptType":"define","text":"={{ $json.Topic }}","options":{"systemMessage":
      "You are an expert social media marketer for Velox AI, a multi-tenant AI WhatsApp/Telegram SaaS "
      "for SMEs in Egypt and the Gulf. Write one WhatsApp post about the Topic.\n"
      "provide:\nWhatsApp post text (concise, engaging, with a clear call to action)\n"
      "image prompt (English, descriptive, professional)\n\n"
      "output in RAW JSON only\n{\npost_text: \"\",\nimage_prompt: \"\"\n}"}},
  "credentials":{}},
 {"id":"groq","name":"Groq Chat Model","type":"@n8n/n8n-nodes-langchain.lmChatGroq","typeVersion":1,
  "position":[-100,180],"parameters":{"model":"openai/gpt-oss-20b","options":{}}},
 {"id":"expand","name":"Expand to Groups","type":"n8n-nodes-base.code","typeVersion":2,
  "position":[140,0],"parameters":{"jsCode":PARSE_CODE}},
 {"id":"loop","name":"Loop Over Groups","type":"n8n-nodes-base.splitInBatches","typeVersion":3,
  "position":[380,0],"parameters":{"batchSize":1,"options":{}}},
 {"id":"img","name":"Generate Image","type":"n8n-nodes-base.httpRequest","typeVersion":4.2,
  "position":[620,120],"parameters":{
    "method":"POST","url":"https://api.together.ai/v1/images/generations",
    "authentication":"genericCredentialType","genericAuthType":"httpBearerAuth",
    "sendBody":True,
    "bodyParameters":{"parameters":[
      {"name":"model","value":"Rundiffusion/Juggernaut-Lightning-Flux"},
      {"name":"prompt","value":"=Create a professional corporate image based on this description: {{ $json.image_prompt }}"},
      {"name":"width","value":"=1024"},{"name":"height","value":"=1024"},{"name":"steps","value":"=4"}]},
    "options":{}},
  "credentials":{"httpBearerAuth":{"id":"TWmQd63bQ0xIdbt0","name":"Together.ai Bearer Auth account"}}},
 {"id":"fetch","name":"Get Image Binary","type":"n8n-nodes-base.httpRequest","typeVersion":4.2,
  "position":[620,-80],"parameters":{
    "url":"={{ $json.data[0].url }}",
    "options":{"response":{"response":{"responseFormat":"file"}}}}},
 {"id":"send","name":"Send to Group","type":"n8n-nodes-evolution-api-english.evolutionApi","typeVersion":1.1,
  "position":[880,-80],"parameters":{
    "resource":"messages-api","operation":"send-image","instanceName":"velox",
    "remoteJid":"={{ $json.remote_jid }}",
    "media":"={{ $binary.data }}","caption":"={{ $json.post_text }}","options_message":{}},
  "credentials":{"evolutionApi":{"id":"8qWna4VGM2B5ndz7","name":"Evolution API (local)"}}},
 {"id":"wait","name":"Wait 4s","type":"n8n-nodes-base.wait","typeVersion":1.1,
  "position":[880,120],"parameters":{"amount":4,"unit":"seconds"}},
]

def c(src, dst, kind="main", idx=0):
    return {"node":dst,"type":kind,"index":idx}

connections = {
 "When clicking 'Execute workflow'": {"main":[[c("","Set Topic")]]},
 "Set Topic": {"main":[[c("","AI Post Writer")]]},
 "AI Post Writer": {"main":[[c("","Expand to Groups")]]},
 "Groq Chat Model": {"ai_languageModel":[[c("","AI Post Writer","ai_languageModel",0)]]},
 "Expand to Groups": {"main":[[c("","Loop Over Groups")]]},
 # splitInBatches: output 0 = done (ignore), output 1 = loop body
 "Loop Over Groups": {"main":[[],[c("","Generate Image")]]},
 "Generate Image": {"main":[[c("","Get Image Binary")]]},
 "Get Image Binary": {"main":[[c("","Send to Group")]]},
 "Send to Group": {"main":[[c("","Wait 4s")]]},
 "Wait 4s": {"main":[[c("","Loop Over Groups")]]},
}
# fix source names
for k,v in connections.items():
    for branch in v.values():
        for arr in branch:
            for item in arr:
                pass

wf = {"name":"Velox AI - Multi-Group WhatsApp Broadcast","nodes":nodes,"connections":connections,
      "settings":{"executionOrder":"v1"}}

args = {"name":wf["name"],"nodes":wf["nodes"],"connections":wf["connections"],"settings":wf["settings"]}
res, _ = rpc('tools/call', {"name":"n8n_create_workflow","arguments":args}, sid=sid, rid=3)
txt = res.get('result',{}).get('content',[{}])[0].get('text','')
print(txt[:2000])
