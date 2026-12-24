#!/usr/bin/env python3
"""Generuje workflow-skargi.json (import w n8n): Gmail (etykieta) -> Code -> bramka -> Claude -> Code -> szkic Gmail."""
import json, re
from pathlib import Path
D = Path(__file__).parent
lib = re.sub(r"module\.exports.*\n?", "", (D / "lib.js").read_text(encoding="utf-8"))
prompt = (D / "prompt-systemowy.md").read_text(encoding="utf-8").strip()
SIGNATURE = "Z poważaniem\\nDział Obsługi Klienta"
prep = lib + f"""
const PROMPT = {json.dumps(prompt, ensure_ascii=False)};
const out = [];
for (const item of $input.all()) {{
  const j = item.json;
  const from = (j.from && j.from.value && j.from.value[0]) ? j.from.value[0].address : '';
  const mailbox = (j.to && j.to.value && j.to.value[0]) ? j.to.value[0].address : '';
  out.push({{ json: {{ id: j.id, threadId: j.threadId, subject: j.subject || '', from, mailbox,
    body: cleanBody(j.text || j.snippet || ''), attachments: hasAttachments(item), system: PROMPT }} }});
}}
return out;
"""
draft = lib + f"""
const src = $('Przygotuj').item.json;
const parsed = parseModel($json.choices[0].message.content);
const pg = $json.privacy_gateway || {{}};
return [{{ json: {{ to: src.from, subject: 'Re: ' + src.subject, threadId: src.threadId,
  message: composeDraft(parsed, src.attachments, "{SIGNATURE}", pg.residue),
  controlTo: src.mailbox, controlSubject: '[KONTROLA] ' + src.subject,
  controlMessage: composeControl(parsed, pg, src.attachments) }} }}];
"""
held = lib + """
const src = $('Przygotuj').item.json;
const reason = ($json.error && ($json.error.message || $json.error)) || '';
return [{ json: { to: src.mailbox, subject: '[WSTRZYMANO] ' + src.subject,
  message: composeHeld(src, typeof reason === 'string' ? reason : JSON.stringify(reason)) } }];
"""
body = ("={{ JSON.stringify({ model: 'claude-haiku-5-5', max_tokens: 800, messages: ["
        "{ role: 'system', content: $json.system }, "
        "{ role: 'user', content: 'Temat: ' + $json.subject + '\\n\\n' + $json.body } ] }) }}")
wf = {"name": "Skargi — szkic odpowiedzi (test, Privacy Gateway)", "nodes": [
  {"id": "n1", "name": "Nowa skarga (etykieta)", "type": "n8n-nodes-base.gmailTrigger", "typeVersion": 1.2, "position": [0, 0],
   "parameters": {"pollTimes": {"item": [{"mode": "everyMinute"}]}, "simple": False,
                  "filters": {"labelIds": []}, "options": {"downloadAttachments": False}}},
  {"id": "n2", "name": "Przygotuj", "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [260, 0],
   "parameters": {"jsCode": prep}},
  {"id": "n3", "name": "Claude przez Privacy Gateway", "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2, "position": [520, 0],
   "parameters": {"method": "POST", "url": "http://privacy-gateway:8088/v1/chat/completions",
                  "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
                  "sendHeaders": True, "headerParameters": {"parameters": [{"name": "X-PG-Debug", "value": "1"}]},
                  "sendBody": True, "specifyBody": "json", "jsonBody": body, "options": {"timeout": 90000}},
   "onError": "continueErrorOutput"},
  {"id": "n4", "name": "Złóż szkic", "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [780, 0],
   "parameters": {"jsCode": draft}},
  {"id": "n5", "name": "Zapisz szkic w Gmailu", "type": "n8n-nodes-base.gmail", "typeVersion": 2.1, "position": [1040, 0],
   "parameters": {"resource": "draft", "operation": "create", "subject": "={{ $json.subject }}", "emailType": "text",
                  "message": "={{ $json.message }}", "options": {"threadId": "={{ $json.threadId }}", "sendTo": "={{ $json.to }}"}}},
  {"id": "n6", "name": "Zapisz szkic kontrolny", "type": "n8n-nodes-base.gmail", "typeVersion": 2.1, "position": [1300, 0],
   "parameters": {"resource": "draft", "operation": "create", "subject": "={{ $('Złóż szkic').item.json.controlSubject }}",
                  "emailType": "text", "message": "={{ $('Złóż szkic').item.json.controlMessage }}",
                  "options": {"sendTo": "={{ $('Złóż szkic').item.json.controlTo }}"}}},
  {"id": "n7", "name": "Złóż szkic wstrzymania", "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [780, 260],
   "parameters": {"jsCode": held}},
  {"id": "n8", "name": "Zapisz szkic wstrzymania", "type": "n8n-nodes-base.gmail", "typeVersion": 2.1, "position": [1040, 260],
   "parameters": {"resource": "draft", "operation": "create", "subject": "={{ $json.subject }}", "emailType": "text",
                  "message": "={{ $json.message }}", "options": {"sendTo": "={{ $json.to }}"}}}],
  "connections": {"Nowa skarga (etykieta)": {"main": [[{"node": "Przygotuj", "type": "main", "index": 0}]]},
                  "Przygotuj": {"main": [[{"node": "Claude przez Privacy Gateway", "type": "main", "index": 0}]]},
                  "Claude przez Privacy Gateway": {"main": [[{"node": "Złóż szkic", "type": "main", "index": 0}],
                                                            [{"node": "Złóż szkic wstrzymania", "type": "main", "index": 0}]]},
                  "Złóż szkic wstrzymania": {"main": [[{"node": "Zapisz szkic wstrzymania", "type": "main", "index": 0}]]},
                  "Złóż szkic": {"main": [[{"node": "Zapisz szkic w Gmailu", "type": "main", "index": 0}]]},
                  "Zapisz szkic w Gmailu": {"main": [[{"node": "Zapisz szkic kontrolny", "type": "main", "index": 0}]]}},
  "settings": {"executionOrder": "v1", "saveDataSuccessExecution": "none", "saveDataErrorExecution": "none",
               "saveManualExecutions": False}}
(D / "workflow-skargi.json").write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")
print("ok", len(json.dumps(wf)), "B")
