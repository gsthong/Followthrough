"""Owner-authorized live AI end-to-end smoke with new synthetic inputs, no fixture.
Prints only fictional task evidence/IDs and status; never credentials.
"""
import json
import time
from urllib.request import Request, urlopen

BASE='http://127.0.0.1:8100'
TOKEN=''

def req(path,body=None):
    headers={'Content-Type':'application/json'}
    if TOKEN:headers['Authorization']='Bearer '+TOKEN
    with urlopen(Request(BASE+path,data=json.dumps(body).encode() if body is not None else None,headers=headers),timeout=45) as r:return json.load(r)

def main():
    global TOKEN
    session=req('/v1/sessions/demo',{})
    TOKEN=session['token']
    people=req('/v1/people')['items']
    actor=next(p['id'] for p in people if p['display_name']=='An')
    project=session['project']['id']
    messages=[
      'An: Mình nhận làm báo cáo kiểm thử luồng đăng nhập trước ngày 30/11/2026.',
      'An: Báo cáo kiểm thử luồng đăng nhập mình đã nhận sẽ dời hạn sang 01/12/2026. Đây là thay đổi đã chốt, mình vẫn phụ trách.',
      'An: Nhắc lại báo cáo kiểm thử luồng đăng nhập đang do mình phụ trách, không giao thêm việc mới.'
    ]
    canonical=None;records=[]
    for i,message in enumerate(messages):
        start=time.monotonic()
        queued=req('/v1/ingest/text',{'project_id':project,'text':message,'occurred_at':f'2026-11-{27+i}T03:00:00Z','actor_id':actor,'source_type':'manual','timezone':'Asia/Ho_Chi_Minh','consent_to_process':True,'fixture_mode':False})
        deadline=time.monotonic()+200
        while True:
            job=req('/v1/jobs/'+queued['job_id'])
            if job['state']=='succeeded':break
            if job['state']=='failed' or time.monotonic()>deadline:raise AssertionError(job)
            time.sleep(1)
        assert job['result']['model_status']=='LIVE_AI',job
        proposals=req('/v1/proposals')['items']
        reviewed=[]
        for p in proposals:
            if p['id'] in job['result']['proposal_ids'] and p['status']=='pending':
                if p['operation']=='ASK_CLARIFICATION':raise AssertionError({'unexpected_clarification':p})
                req('/v1/proposals/'+p['id']+'/accept',{})
                reviewed.append(p['operation'])
        tasks=[t for t in req('/v1/tasks')['items'] if 'báo cáo kiểm thử' in t['title'].lower()]
        assert len(tasks)==1,{'tasks':tasks,'job':job}
        task=tasks[0];canonical=canonical or task['id'];assert task['id']==canonical
        detail=req('/v1/tasks/'+canonical)
        assert detail['evidence']
        records.append({'step':i+1,'model_status':'LIVE_AI','task_id':canonical,'title':task['title'],'version':task['version'],'due_date':task['due_date'],'evidence_count':len(detail['evidence']),'reviewed':reviewed,'elapsed_seconds':round(time.monotonic()-start,2)})
        print(json.dumps(records[-1],ensure_ascii=False),flush=True)
    assert records[0]['due_date']=='2026-11-30'
    assert records[1]['due_date']=='2026-12-01'
    from pathlib import Path
    path=Path(__file__).resolve().parents[1]/'evaluation/live_smoke.json'
    path.write_text(json.dumps({'mode':'LIVE_AI','synthetic':True,'independent_of_fixture':True,'records':records,'limitations':'Three authored live smoke messages, not independent150-event benchmark or generalization proof.'},ensure_ascii=False,indent=2)+'\n')
    print('PASS live custom input create/update/link one canonical task; actual AI, not fixture.')

if __name__=='__main__':main()
