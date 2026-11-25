import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select

from app.models import ExtractionBatch, Task
from app.services import extraction
from conftest import register


CASES = {r['id']: r for r in json.loads((Path(__file__).parent / 'fixtures/inbox_v2_cases.json').read_text('utf8'))}
ROOT = '/api/v2/inbox'


def capture(client, case):
    return ROOT + '/' + client.post(ROOT, json={'raw_text': case['raw']}).json()['id']


def prepare(client, monkeypatch, case_id):
    register(client)
    case = CASES[case_id]
    path = capture(client, case)
    monkeypatch.setattr(extraction, 'extract_v2', lambda raw: json.dumps(case['proposal']))
    request = {'request_id': str(uuid4())}
    run = client.post(path+'/extractions', json=request)
    assert run.status_code == 200, run.text
    assert client.post(path+'/extractions', json=request).json()['id'] == run.json()['id']
    graph = path+'/extractions/'+run.json()['batch_id']
    result = client.get(graph).json()
    return path, graph, {i['local_id']: i for i in result['items']}, result['links']


def decide(client, graph, item, **kwargs):
    return client.post(graph+'/items/review', json={'decision': {'item_id':item['id'],'state':'accepted'}, **kwargs})


def adopt(client, graph, edge):
    return client.post(graph+'/links/review', json={'link_id':edge['id'], 'state':'accepted'})


def test_question_answers_are_independent_traceable_and_idempotent(client, monkeypatch):
    case = CASES['H']
    quote = '匿名格式由负责人确认'
    question = {'id': 'q', 'kind': 'ambiguity', 'text': quote, 'evidence': [quote]}
    edges = [{'from': 'q', 'to': target, 'relation': 'questions', 'evidence': [quote]}
             for target in ('t1', 't2')]
    proposal = case['proposal']
    monkeypatch.setitem(CASES, 'questions', {'raw': case['raw'] + quote, 'proposal': {
        'items': [*proposal['items'], question], 'links': [*proposal['links'], *edges]}})
    _, graph, items, links = prepare(client, monkeypatch, 'questions')
    answer = graph + '/links/' + links[2]['id'] + '/answer'
    body = {'reason': '负责人已确认，简报使用连续编号。'}
    assert client.post(answer, json=body).status_code == 409
    for key in ('c1', 'q'):
        assert decide(client, graph, items[key]).status_code == 200
    for edge in links:
        assert adopt(client, graph, edge).status_code == 200
    assert decide(client, graph, items['t1']).status_code == 409
    assert client.post(answer, json=body).status_code == 200
    assert client.post(answer, json=body).status_code == 200
    assert client.post(answer, json={'reason': '另一个答案'}).status_code == 409
    assert decide(client, graph, items['t2']).status_code == 409
    task = decide(client, graph, items['t1']).json()['task_id']
    trace = client.get(f'{graph}/tasks/{task}/source').json()
    saved, = trace['confirmation']['answers']
    assert saved['reason'] == body['reason'] and saved['evidence'][0]['quote'] == quote
    assert len([a for a in trace['history'] if a['action'] == 'answer_question']) == 1
    register(client, 'elsewhere@example.test')
    assert client.post(answer, json=body).status_code == 404


def test_answer_cannot_waive_mandatory_delivery_window(client, monkeypatch):
    _, graph, items, links = prepare(client, monkeypatch, 'N')
    for item in items.values():
        if item['kind'] != 'task':
            assert decide(client, graph, item).status_code == 200
    for edge in links:
        assert adopt(client, graph, edge).status_code == 200
        if edge['relation'] == 'questions':
            assert client.post(graph + '/links/' + edge['id'] + '/answer',
                               json={'reason': '仍须遵守两条交付要求'}).status_code == 200
    assert decide(client, graph, items['t1']).status_code == 409


def test_http_review_trace_history_and_scope(client, db, monkeypatch):
    path, graph, items, links = prepare(client, monkeypatch, 'H')
    task = items['t1']
    assert client.patch(graph+'/items/'+task['id'], json={'text':'核对市场简报'}).status_code == 200
    assert decide(client,graph,task).status_code == 409
    assert db.scalar(select(func.count()).select_from(Task)) == 0
    assert decide(client,graph,items['c1']).status_code == 200
    assert adopt(client,graph,links[0]).status_code == 200
    confirmed = decide(client,graph,task)
    assert confirmed.status_code == 200, confirmed.text
    tid = confirmed.json()['task_id']
    assert decide(client,graph,task).json()['task_id'] == tid
    result = client.get('/api/tasks/'+tid).json()
    assert result['source']['batch_id'] == graph.split('/')[-1] and result['title']=='核对市场简报'
    trace=graph+'/tasks/'+tid+'/source'
    assert client.get(trace).json()['raw_text']==CASES['H']['raw']
    assert any(a['action']=='edit_text' for a in client.get(trace).json()['history'])
    assert client.get(graph).json()['history']
    assert client.get(graph).json()['links'][1]['state']=='pending'
    retry=client.post(path+'/extractions',json={'base_batch_id':graph.split('/')[-1],'request_id':str(uuid4())})
    assert retry.status_code == 200 and len(client.get(path).json()['batches']) == 2
    assert adopt(client,graph,links[1]).status_code == 409
    register(client,'outsider@example.test')
    for url in (path,graph,trace,'/api/tasks/'+tid):
        assert client.get(url).status_code == 404
    assert decide(client,graph,task).status_code == 404
    assert adopt(client,graph,links[1]).status_code == 404


@pytest.mark.parametrize('fault,code', [('timeout',504),('json',502),('evidence',502)])
def test_failed_attempt_is_durable_without_partial_batch(client,db,monkeypatch,fault,code):
    register(client)
    path=capture(client,CASES['F'])
    from app.core.config import get_settings
    from pydantic import SecretStr
    monkeypatch.setattr(get_settings(),'ai_model','offline')
    monkeypatch.setattr(get_settings(),'ai_api_key',SecretStr('offline'))
    def respond(url,**kwargs):
        if fault=='timeout':
            raise httpx.ReadTimeout('offline')
        content='{' if fault=='json' else json.dumps({'items':[{'id':'t','kind':'task','text':'x','evidence':['absent']}],'links':[]})
        return httpx.Response(200,request=httpx.Request('POST',url),json={'choices':[{'message':{'content':content}}]})
    monkeypatch.setattr(extraction.httpx,'post',respond)
    body={'request_id':str(uuid4())}
    assert client.post(path+'/extractions',json=body).status_code == code
    detail=client.get(path).json()
    assert detail['raw_text']==CASES['F']['raw'] and detail['attempts'][0]['status']=='failed'
    assert client.post(path+'/extractions',json=body).json()['status']=='failed'
    assert db.scalar(select(func.count()).select_from(ExtractionBatch)) == 0


@pytest.mark.parametrize('case_id,severity',[('M','hard'),('N','potential')])
def test_local_conflict_and_no_deferral(client,monkeypatch,case_id,severity):
    _,graph,items,links=prepare(client,monkeypatch,case_id)
    for name in ('d1','d2'):
        assert decide(client,graph,items[name]).status_code==200
    for edge in links[:2]:
        assert adopt(client,graph,edge).status_code==200
    task=next(i for i in client.get(graph).json()['items'] if i['local_id']=='t1')
    assert task['clarification']['severity']==severity
    assert client.post(graph+'/items/'+task['id']+'/defer-date', json={'link_id':links[0]['id'],'reason':'稍后'}).status_code==409
    assert decide(client,graph,task).status_code==409
    if case_id=='M':
        assert decide(client,graph,items['t2']).status_code==200
        body={'link_id':links[1]['id'],'reason':'负责人已确认该下限属于另一轮提交'}
        response=client.post(graph+'/items/'+task['id']+'/resolve-window',json=body)
        assert response.status_code==200 and response.json()['clarification']['state']=='resolved'
        fresh=client.get(graph).json()
        assert fresh['links'][1]['state']=='rejected'
        assert next(i for i in fresh['items'] if i['id']==items['d2']['id'])['state']=='accepted'
        assert any(h['action']=='resolve_window' and h['after_json']['reason']==body['reason'] for h in fresh['history'])


def test_defer_date_survives_refresh_and_confirmation(client,monkeypatch):
    _,graph,items,links=prepare(client,monkeypatch,'L')
    url=graph+'/items/'+items['t1']['id']+'/defer-date'
    body={'link_id':links[0]['id'],'reason':'已确认周五，稍后补充时刻'}
    assert client.post(url,json=body).status_code==409
    assert decide(client,graph,items['d1']).status_code==200
    assert adopt(client,graph,links[0]).status_code==200
    assert client.post(url,json=body).status_code==200
    assert client.get(graph).json()['items'][0]['clarification']['state']=='deferred'
    result=decide(client,graph,items['t1']).json()
    task=client.get('/api/tasks/'+result['task_id']).json()
    assert task['due_at'] is None and task['source']['deadline_status']=='deferred'
    assert task['source']['clarification']['evidence']


def test_capture_protocol_and_source_scope(client, monkeypatch):
    assert client.get(ROOT).status_code == 401
    assert client.post(ROOT, json={'raw_text':'工作要求'}).status_code == 401
    path, graph, items, _ = prepare(client, monkeypatch, 'F')
    other = capture(client, CASES['J'])
    wrong_graph = other + '/extractions/' + graph.split('/')[-1]
    assert client.get(wrong_graph).status_code == 404
    assert decide(client, wrong_graph, items['t1']).status_code == 404
    raw = CASES['B']['raw']
    legacy = client.post('/api/inbox', json={'raw_text':raw}).json()
    assert client.post(ROOT, json={'raw_text':raw}).json() == {
        'id':legacy['id'], 'source_protocol':1, 'duplicate':True}
    assert client.post(ROOT+'/'+legacy['id']+'/extractions',json={'request_id':str(uuid4())}).status_code == 409
    assert client.post('/api/inbox/'+other.split('/')[-1]+'/extract').status_code == 409


def test_unassigned_date_requires_independent_assignment(client, monkeypatch):
    _, graph, items, _ = prepare(client,monkeypatch,'J')
    assert items['t1']['clarification']['kind']=='unassigned'
    response=client.post(graph+'/items/'+items['d1']['id']+'/assign',json={'task_id':items['t1']['id']})
    assert response.status_code==200 and response.json()['state']=='pending'
    assert decide(client,graph,items['t1']).status_code==409
    fresh=client.get(graph).json()
    assert next(i for i in fresh['items'] if i['id']==items['d1']['id'])['state']=='pending'


def test_failed_reextraction_preserves_previous_decisions(client,monkeypatch):
    path,graph,items,_=prepare(client,monkeypatch,'F')
    tid=decide(client,graph,items['t1']).json()['task_id']
    monkeypatch.setattr(extraction,'extract_v2',lambda raw:'{}')
    assert client.post(path+'/extractions',json={'request_id':str(uuid4()),'base_batch_id':graph.split('/')[-1]}).status_code==502
    history=client.get(path).json()
    assert len(history['batches'])==1 and [r['status'] for r in history['attempts']]==['failed','completed']
    assert client.get(graph).json()['items'][0]['task_id']==tid


def test_late_response_cannot_publish_and_model_runs_outside_transaction(client,db,monkeypatch):
    from datetime import timedelta
    from app.models.inbox_v2 import ExtractionRequest
    register(client)
    path=capture(client,CASES['F'])
    def late_response(raw):
        assert not db.in_transaction()
        attempt=db.scalar(select(ExtractionRequest))
        attempt.created_at -= timedelta(minutes=4)
        db.commit()
        return json.dumps(CASES['F']['proposal'])
    monkeypatch.setattr(extraction,'extract_v2',late_response)
    assert client.post(path+'/extractions',json={'request_id':str(uuid4())}).status_code==409
    assert client.get(path).json()['attempts'][0]['status']=='failed'
    assert db.scalar(select(func.count()).select_from(ExtractionBatch))==0


def test_compatible_upper_bounds_require_explicit_time_inside_both(client,monkeypatch):
    register(client)
    times=['2026-12-01T17:00:00+08:00','2026-12-02T17:00:00+08:00']
    raw='提交报告。'+'。'.join(times)
    proposal={'items':[{'id':'t','kind':'task','text':'提交报告','evidence':['提交报告']}],'links':[]}
    for idx,stamp in enumerate(times):
        key='d'+str(idx)
        proposal['items'].append({'id':key,'kind':'date','text':stamp,'evidence':[stamp],
            'time':{'role':'deadline','raw':stamp,'strength':'mandatory','bound':'upper','tense':'current','form':'absolute'}})
        proposal['links'].append({'relation':'applies_to','from':key,'to':'t','evidence':[stamp]})
    path=capture(client,{'raw':raw})
    monkeypatch.setattr(extraction,'extract_v2',lambda _:json.dumps(proposal))
    bid=client.post(path+'/extractions',json={'request_id':str(uuid4())}).json()['batch_id']
    graph=path+'/extractions/'+bid
    data=client.get(graph).json()
    task,*dates=data['items']
    for date,edge in zip(dates,data['links']):
        assert decide(client,graph,date).status_code==200
        assert adopt(client,graph,edge).status_code==200
    clock={'decision':'confirm_time','candidate_task_id':task['id'],'date_id':dates[1]['id'],
           'link_id':data['links'][1]['id'],'timezone':'Asia/Shanghai','confirmed_time':times[1]}
    assert decide(client,graph,task,time_decision=clock).status_code==422
    clock['confirmed_time']='2026-12-01T16:00:00+08:00'
    assert decide(client,graph,task,time_decision=clock).status_code==200
