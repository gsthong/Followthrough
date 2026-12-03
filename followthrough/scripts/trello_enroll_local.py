"""Owner-authorized Trello pilot: protected handshake + existing project sync only."""
import json
from pathlib import Path
from urllib.request import Request,urlopen
ROOT=Path(__file__).resolve().parents[1]
values=dict(line.split('=',1) for line in (ROOT/'.env').read_text().splitlines() if '=' in line and not line.startswith('#'))
session=json.loads((ROOT/'.cache/slack-test-session.json').read_text())
def call(path,body):
    request=Request('http://127.0.0.1:8100'+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+session['token'],'X-Operator-Token':values['APP_SECRET']})
    with urlopen(request,timeout=30) as response:return json.load(response)
result=call('/v1/integrations/trello/connect',{'project_id':session['project']['id'],'board_id':'6b0e2993614f9e7cde9659f2','list_id':'6b0e2993614f9e7cde965a11','done_list_id':'6b0e2993614f9e7cde965a13','write_authorized':True,'auto_pull':True,'pull_interval_seconds':60,'consent_to_process':True})
print(json.dumps(result,ensure_ascii=False))
print(json.dumps(call('/v1/integrations/trello/sync',{}),ensure_ascii=False))
