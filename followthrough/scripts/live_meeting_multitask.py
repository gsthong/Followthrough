"""Owner-authorized real meeting→multiple canonical tasks. No fixture or external writes."""
import json
import time
from pathlib import Path
from urllib.request import Request,urlopen
BASE='http://127.0.0.1:8100';TOKEN=''
def request(path,body=None):
    headers={'Content-Type':'application/json'}
    if TOKEN:headers['Authorization']='Bearer '+TOKEN
    with urlopen(Request(BASE+path,data=json.dumps(body).encode() if body is not None else None,headers=headers),timeout=30) as r:return json.load(r)
def main():
    global TOKEN
    s=request('/v1/sessions/demo',{});TOKEN=s['token'];project=s['project']['id']
    text='''Bảo: An viết tài liệu API thanh toán, hạn ngày 05/12/2026 nhé.
An: Mình nhận viết tài liệu API thanh toán, hạn ngày 05/12/2026.
Bảo: Tuấn chuẩn bị slide báo cáo, hạn ngày 06/12/2026 nhé.
Tuấn: Mình nhận chuẩn bị slide báo cáo, hạn ngày 06/12/2026.
Bảo: Việc kiểm thử tích hợp chưa chốt ai làm, cần trưởng nhóm phân công; chưa được giao cho An hay Tuấn.
Bảo: Chưa quyết định chuyển backend sang MongoDB, đây mới là ý tưởng.'''
    people=request('/v1/people')['items'];actor=next(p['id'] for p in people if p['display_name']=='Bảo')
    start=time.monotonic();q=request('/v1/ingest/transcript',{'project_id':project,'text':text,'actor_id':actor,'source_type':'meeting','occurred_at':'2026-12-03T06:00:00Z','timezone':'Asia/Ho_Chi_Minh','consent_to_process':True,'fixture_mode':False})
    while time.monotonic()-start<230:
        job=request('/v1/jobs/'+q['job_id'])
        if job['state'] in {'failed','succeeded'}:break
        time.sleep(1)
    assert job['state']=='succeeded',job
    assert job['result']['model_status']=='LIVE_AI'
    ids=set(job['result']['proposal_ids']);proposals=[p for p in request('/v1/proposals')['items'] if p['id'] in ids];tasks=[]
    for p in proposals:
        if p['operation']=='CREATE' and not p['uncertainties'] and p['patch'].get('owner_id') and p['patch'].get('due_date'):
            if p['status']=='pending':task=request('/v1/proposals/'+p['id']+'/accept',{})['task']
            elif p.get('target_id'):task=request('/v1/tasks/'+p['target_id'])
            else:continue
            tasks.append(task)
    actual={t['owner_name']:t['due_date'] for t in tasks}
    assert actual=={'An':'2026-12-05','Tuấn':'2026-12-06'},actual
    assert len({t['id'] for t in tasks})==2,tasks
    minutes=request('/v1/sources/'+q['source_event_id']+'/minutes')
    assert len(minutes['tasks'])==2,minutes
    decisions=request('/v1/decisions')['items'];assert not any('MongoDB' in d['statement'] for d in decisions),decisions
    result={'mode':'LIVE_AI','fixture_mode':False,'synthetic':True,'source_id':q['source_event_id'],'tasks':[{'id':t['id'],'title':t['title'],'owner_name':t['owner_name'],'due_date':t['due_date']} for t in tasks],'pending':[{'operation':p['operation'],'title':p['title'],'uncertainties':p['uncertainties']} for p in request('/v1/proposals')['items'] if p['id'] in ids and p['status']=='pending'],'minutes_confirmed_tasks':len(minutes['tasks']),'elapsed_seconds':round(time.monotonic()-start,2),'limitations':'One authored live meeting acceptance; not independent benchmark or live messenger/destination proof.'}
    print(json.dumps(result,ensure_ascii=False,indent=2));(Path(__file__).resolve().parents[1]/'evaluation/live_meeting_multitask.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
