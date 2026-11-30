"""Real local API graph acceptance: dependency edit→blocked→prerequisite done→ready.
No model/provider calls or fake graph rows.
"""
import json
from urllib.request import Request,urlopen

BASE='http://127.0.0.1:8100';TOKEN=''

def req(path,body=None,method=None):
    headers={'Content-Type':'application/json'}
    if TOKEN:headers['Authorization']='Bearer '+TOKEN
    with urlopen(Request(BASE+path,data=json.dumps(body).encode() if body is not None else None,headers=headers,method=method),timeout=15) as response:return json.load(response)


def main():
    global TOKEN
    session=req('/v1/sessions/demo',{});TOKEN=session['token'];project=session['project']['id']
    tasks=[]
    for title in ['Chốt spec dữ liệu thử nghiệm','Thực hiện kiểm thử sau khi có spec']:
        tasks.append(req('/v1/tasks',{'project_id':project,'title':title,'description':'Dữ liệu hư cấu cho kiểm tra graph thực.'}))
    prerequisite,dependent=tasks
    edge=req('/v1/tasks/'+dependent['id']+'/dependencies',{'expected_version':dependent['version'],'depends_on_task_id':prerequisite['id']})
    graph=req('/v1/projects/'+project+'/graph')
    assert dependent['id'] in graph['analysis']['blocked_task_ids']
    assert prerequisite['id'] in graph['analysis']['ready_task_ids']
    assert any(e['source']==dependent['id'] and e['target']==prerequisite['id'] and e['type']=='depends_on' for e in graph['edges'])
    req('/v1/tasks/'+prerequisite['id']+'/complete',{'expected_version':prerequisite['version']})
    after=req('/v1/projects/'+project+'/graph')
    assert dependent['id'] in after['analysis']['ready_task_ids']
    detail=req('/v1/tasks/'+dependent['id'])
    assert any(event['operation']=='ADD_DEPENDENCY' for event in detail['history'])
    print(json.dumps({'actual_api':True,'fixture_graph':False,'project_id':project,'prerequisite_id':prerequisite['id'],'dependent_id':dependent['id'],'blocked_before':True,'ready_after_prerequisite_done':True,'history_preserved':True},indent=2))


if __name__=='__main__':main()
