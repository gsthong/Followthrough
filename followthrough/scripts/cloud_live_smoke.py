"""Actual HTTPS cloud custom input→live model→durable worker→canonical task.
Synthetic content only. No fixture and no secrets emitted. One live capture job.
"""
import http.cookiejar
import json
import time
from urllib.request import Request,build_opener,HTTPCookieProcessor
from pathlib import Path

BASE='https://followthrough.3-107-40-202.sslip.io'
OPENER=build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))


def request(path,body=None):
    headers={'Content-Type':'application/json','Origin':BASE}
    with OPENER.open(Request(BASE+'/api'+path,data=json.dumps(body).encode() if body is not None else None,headers=headers),timeout=30) as response:return json.load(response)


def main():
    session=request('/v1/sessions/demo',{})
    assert 'token' not in session
    people=request('/v1/people')['items'];actor=next(p['id'] for p in people if p['display_name']=='Bảo')
    start=time.monotonic()
    queued=request('/v1/ingest/transcript',{'project_id':session['project']['id'],'text':'Bảo: An làm tài liệu bàn giao kiểm thử cloud trước 02/12/2026 nhé.\nAn: Mình nhận làm tài liệu bàn giao kiểm thử cloud, hạn 02/12/2026.','actor_id':actor,'occurred_at':'2026-11-29T12:00:00Z','timezone':'Asia/Ho_Chi_Minh','source_type':'meeting','consent_to_process':True,'fixture_mode':False})
    until=time.monotonic()+220
    while time.monotonic()<until:
        job=request('/v1/jobs/'+queued['job_id'])
        if job['state'] in ['succeeded','failed']:break
        time.sleep(1)
    assert job['state']=='succeeded',job
    assert job['result']['model_status']=='LIVE_AI'
    proposals=[p for p in request('/v1/proposals')['items'] if p['id'] in job['result']['proposal_ids']]
    tasks=[]
    for proposal in proposals:
        if proposal['status']=='pending':
            result=request('/v1/proposals/'+proposal['id']+'/accept',{})
            if result['task']:tasks.append(result['task'])
    if not tasks:tasks=[request('/v1/tasks/'+task_id) for task_id in job['result']['task_ids']]
    assert len(tasks)==1,tasks
    task=tasks[0];assert task['due_date']=='2026-12-02',task
    minutes=request('/v1/sources/'+queued['source_event_id']+'/minutes')
    assert minutes['tasks'] and minutes['evidence']
    result={'url':BASE,'model_status':'LIVE_AI','fixture_mode':False,'synthetic':True,'task_id':task['id'],'title':task['title'],'owner_name':task['owner_name'],'due_date':task['due_date'],'evidence_count':len(minutes['evidence']),'elapsed_seconds':round(time.monotonic()-start,2),'limitations':'Provider reached via private SSH reverse tunnel to developer machine; not cloud-independent24/7AI or live Slack/Trello proof.'}
    print(json.dumps(result,ensure_ascii=False,indent=2))
    (Path(__file__).resolve().parents[1]/'evaluation/cloud_live.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
