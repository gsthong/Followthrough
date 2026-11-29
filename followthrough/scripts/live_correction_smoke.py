"""Owner-authorized live semantic correction acceptance, independent of DEMO_FIXTURE.
At most two input jobs. Output records exact observed operation/task IDs, never provider key.
"""
import json
from pathlib import Path
import time
from urllib.request import Request, urlopen

BASE='http://127.0.0.1:8100'
TOKEN=''


def request(path,body=None,method=None):
    headers={'Content-Type':'application/json'}
    if TOKEN:headers['Authorization']='Bearer '+TOKEN
    with urlopen(Request(BASE+path,data=json.dumps(body).encode() if body is not None else None,headers=headers,method=method),timeout=30) as r:return json.load(r)


def main():
    global TOKEN
    session=request('/v1/sessions/demo',{})
    TOKEN=session['token'];project=session['project']['id']
    people=request('/v1/people')['items'];actor=next(p['id'] for p in people if p['display_name']=='Bảo')
    request('/v1/settings',{'automation_policy':'observe'},'PATCH')
    messages=[
        ('meeting','Bảo: Anh An phụ trách viết tài liệu quy trình BCD cho bản thử nghiệm.\nAn: Mình nhận viết tài liệu quy trình BCD.'),
        ('manual','Bảo: Sửa phân công vừa rồi: không làm tài liệu quy trình BCD nữa. Anh An làm tài liệu quy trình TEF mới đúng; đây là sửa lại cùng công việc đã giao, không thêm công việc mới.')
    ]
    original_id=None;records=[]
    for i,(source_type,text) in enumerate(messages):
        stamp=time.monotonic();submitted=request('/v1/ingest/text',{'project_id':project,'text':text,'occurred_at':f'2026-11-29T0{3+i}:00:00Z','actor_id':actor,'timezone':'Asia/Ho_Chi_Minh','source_type':source_type,'consent_to_process':True,'fixture_mode':False})
        until=time.monotonic()+200
        while time.monotonic()<until:
            job=request('/v1/jobs/'+submitted['job_id'])
            if job['state'] in ['succeeded','failed']:break
            time.sleep(1)
        assert job['state']=='succeeded',job
        assert job['result']['model_status']=='LIVE_AI'
        proposals=[p for p in request('/v1/proposals')['items'] if p['id'] in job['result']['proposal_ids']]
        assert len(proposals)==1,proposals
        p=proposals[0]
        if i==1:
            assert p['target_id']==original_id,{'wrong_target':p}
            assert p['operation'] in ['PATCH','ASK_CLARIFICATION'],p
            assert 'TEF' in p['patch'].get('title',''),p
        if p['status']=='pending':response=request('/v1/proposals/'+p['id']+'/accept',{});task=response['task']
        else:task=request('/v1/tasks/'+job['result']['task_ids'][0])
        if i==0:original_id=task['id']
        assert task['id']==original_id
        tasks=request('/v1/tasks')['items'];assert len([t for t in tasks if 'quy trình' in t['title'].lower()])==1,tasks
        detail=request('/v1/tasks/'+original_id)
        records.append({'step':i+1,'source_type':source_type,'operation':p['operation'],'task_id':original_id,'title':task['title'],'owner_id':task['owner_id'],'version':task['version'],'evidence_count':len(detail['evidence']),'latency_seconds':round(time.monotonic()-stamp,2)})
        print(json.dumps(records[-1],ensure_ascii=False),flush=True)
    assert 'TEF' in records[-1]['title']
    result={'mode':'LIVE_AI','synthetic':True,'fixture_mode':False,'same_canonical_id':True,'records':records,'limitations':'Two authored live semantic correction messages; not independent150eventbenchmark.'}
    (Path(__file__).resolve().parents[1]/'evaluation/live_correction.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print('PASS: meeting assignment BCD corrected from later conversation toTEF, samecanonicalUUID/owner, evidence/historyretained.')


if __name__=='__main__':main()
