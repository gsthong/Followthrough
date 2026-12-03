"""Owner-authorized test channel enrollment. Secrets never printed; no history fetched."""
import json
import os
from pathlib import Path
from urllib.request import Request,urlopen
ROOT=Path(__file__).resolve().parents[1]
values={}
for line in (ROOT/'.env').read_text().splitlines():
    if '=' in line and not line.lstrip().startswith('#'):
        key,value=line.split('=',1);values[key]=value.strip()
private=ROOT/'.cache/slack-test-session.json'
def call(path,body,token=None):
    headers={'Content-Type':'application/json','X-Operator-Token':values['APP_SECRET']}
    if token:headers['Authorization']='Bearer '+token
    with urlopen(Request('http://127.0.0.1:8100'+path,data=json.dumps(body).encode(),headers=headers),timeout=30) as r:return json.load(r)
if private.exists():session=json.loads(private.read_text())
else:
    session=call('/v1/workspaces',{'name':'FOLLOWTHROUGH Slack test','project_name':'Slack #test verification','admin_name':'đ','timezone':'Asia/Ho_Chi_Minh'})
    private.parent.mkdir(parents=True,exist_ok=True);private.write_text(json.dumps(session));os.chmod(private,0o600)
result=call('/v1/integrations/slack/connect',{'team_id':'T0CM7G146CX','channel_id':'C0CMSBBR23H','user_id':'U0CMGLVLYHH','project_id':session['project']['id'],'notify_results':True,'consent_to_process':True},session['token'])
print(json.dumps({'provider':result['provider'],'status':result['status'],'channel_id':result['channel_id'],'workspace_id':session['workspace']['id'],'project_id':session['project']['id'],'session_saved_privately':True}))
