import json
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import func, select

from app.models import AuditLog, CandidateItem, ExtractionBatch, Task, TaskEvent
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


@pytest.mark.parametrize('case', ['pending_b', 'accept_b', 'reject_both', 'reject_date',
                                  'none_applicable', 'missing_b', 'none_with_pending'])
def test_date_ownership_page_and_confirmation(client, db, monkeypatch, case):
    stamp = '2026-12-01T17:00:00+08:00'
    a, b = '编写简报', '编写总结'
    targets = ['a'] if case == 'missing_b' else ['a', 'b']
    date = {'id': 'd', 'kind': 'date', 'text': stamp, 'evidence': [stamp],
            'time': {'role': 'deadline', 'raw': stamp, 'bound': 'upper', 'tense': 'current', 'form': 'absolute'}}
    proposal = {'items': [{'id': k, 'kind': 'task', 'text': t, 'evidence': [t]} for k, t in [('a', a), ('b', b)]]
                         + [date],
                'links': [{'from': 'd', 'to': k, 'relation': 'applies_to', 'evidence': [stamp]} for k in targets]}
    monkeypatch.setitem(CASES, 'ownership', {'raw': '。'.join([a, b, stamp]), 'proposal': proposal})
    _, graph, items, links = prepare(client, monkeypatch, 'ownership')
    fact, task = items['d'], items['b']
    exclude = graph + '/items/' + fact['id'] + '/none-applicable'
    reason = {'reason': '负责人确认此日期仅用于其他来源'}
    def reject_link(edge):
        response = client.post(graph+'/links/review', json={'link_id': edge['id'], 'state': 'rejected'})
        assert response.status_code == 200
    if case == 'reject_date':
        assert client.post(graph+'/items/review', json={'decision': {
            'item_id': fact['id'], 'state': 'rejected'}}).status_code == 200
    else:
        assert decide(client, graph, fact).status_code == 200
    reject_link(links[0])
    if case in ('reject_both', 'none_applicable'):
        reject_link(links[1])
    if case == 'accept_b':
        assert adopt(client, graph, links[1]).status_code == 200
        assert client.post(exclude, json=reason).status_code == 409
    if case in ('none_applicable', 'none_with_pending'):
        for _ in range(2):
            assert client.post(exclude, json=reason).status_code == 200
        assert adopt(client, graph, links[1]).status_code == 409
    if case == 'missing_b':
        # Simulate a pre-fix cached result; a GET must correct the display without writing.
        from uuid import UUID
        old = db.get(CandidateItem, UUID(task['id']))
        old.clarification = None
        db.flush()
    data = client.get(graph).json()
    if case == 'missing_b':
        db.refresh(old)
        assert old.clarification is None
    nodes = {n['local_id']: n for n in data['items']}
    assert nodes['d']['state'] == ('rejected' if case == 'reject_date' else 'accepted')
    issue = nodes['b']['clarification'] or {}
    if case in ('pending_b', 'reject_both', 'missing_b'):
        assert issue == {'kind': 'unassigned', 'state': 'open', 'fact_ids': [fact['id']]}
        result = decide(client, graph, task)
        assert result.status_code == 409
        assert result.json()['detail'] == ('date_link_review_required' if case == 'pending_b' else 'unassigned_date')
        assert db.scalar(select(func.count()).select_from(Task)) == 0
        return
    assert issue.get('state') != 'open'
    kwargs = {}
    if case == 'accept_b':
        kwargs['time_decision'] = {'decision': 'confirm_time', 'candidate_task_id': task['id'],
                                   'date_id': fact['id'], 'link_id': links[1]['id'],
                                   'confirmed_time': stamp, 'timezone': 'Asia/Shanghai'}
    if case.startswith('none_'):
        assert nodes['d']['clarification']['state'] == 'none_applicable'
        assert nodes['d']['clarification']['evidence'] == fact['evidence']
        assert [e['state'] for e in data['links']] == ['rejected', 'pending' if case == 'none_with_pending' else 'rejected']
        assert sum(h['action'] == 'date_none_applicable' for h in data['history']) == 1
    result = decide(client, graph, task, **kwargs)
    assert result.status_code == 200, result.text
    snapshot = result.json()['confirmation']
    assert [p['link']['id'] for p in snapshot['adopted']] == ([links[1]['id']] if case == 'accept_b' else [])
    assert snapshot['deadline_status'] == ('specified' if case == 'accept_b' else 'unmentioned')


@pytest.mark.parametrize('scenario', ['unanswered', 'answered', 'rejected', 'hard', 'partial'])
def test_question_state_in_delivery_window(client, monkeypatch, scenario):
    start = '2026-12-01T09:00:00+08:00'
    end = '2026-11-30T17:00:00+08:00' if scenario == 'hard' else '2026-12-01T17:00:00+08:00'
    nodes = [{'kind': 'task', 'id': 't', 'text': '提交报告', 'evidence': ['提交报告']}]
    edges = []
    for key, raw, bound, role in [('lo', start, 'lower', 'deadline'), ('hi', end, 'upper', 'deadline')]:
        nodes.append({'kind': 'date', 'id': key, 'text': raw, 'evidence': [raw],
                      'time': {'raw': raw, 'strength': 'mandatory', 'role': role, 'tense': 'current',
                               'form': 'absolute', 'bound': bound}})
        edges.append({'from': key, 'to': 't', 'relation': 'applies_to', 'evidence': [raw]})
    for i in range(2 if scenario == 'partial' else 1):
        q = f'确认交付对象{i}'
        nodes.append({'kind': 'ambiguity', 'id': f'q{i}', 'text': q, 'evidence': [q]})
        edges.append({'from': f'q{i}', 'to': 't', 'relation': 'questions', 'evidence': [q]})
    monkeypatch.setitem(CASES, 'window', {'raw': '。'.join(n['text'] for n in nodes),
                        'proposal': {'items': nodes, 'links': edges}})
    _, graph, items, links = prepare(client, monkeypatch, 'window')
    for key, item in items.items():
        if key != 't':
            assert decide(client, graph, item).status_code == 200
    for i, edge in enumerate(links):
        state = 'rejected' if scenario == 'rejected' and i == 2 else 'accepted'
        assert client.post(graph+'/links/review', json={'link_id': edge['id'], 'state': state}).status_code == 200
    if scenario in ('answered', 'partial', 'hard'):
        assert client.post(graph+'/links/'+links[2]['id']+'/answer', json={'reason': '已核对交付对象'}).status_code == 200
    issue = client.get(graph).json()['items'][0]['clarification'] or {}
    clock = {'decision': 'confirm_time', 'candidate_task_id': items['t']['id'], 'date_id': items['hi']['id'],
             'link_id': links[1]['id'], 'confirmed_time': '2026-12-01T12:00:00+08:00', 'timezone': 'Asia/Shanghai'}
    result = decide(client, graph, items['t'], time_decision=clock)
    if scenario in ('answered', 'rejected'):
        assert issue.get('state') != 'open'
        assert result.status_code == 200, result.text
    else:
        assert issue['severity'] == ('hard' if scenario == 'hard' else 'potential')
        assert result.status_code == 409


def test_select_evidence_in_source_and_snapshot(client, monkeypatch):
    raw = '📝初稿：整理简报。复核：整理简报。范围：匿名。备注：匿名。定稿：匿名。'
    proposal = {'items': [{'id': 't', 'kind': 'task', 'text': '整理简报', 'evidence': ['整理简报']},
                          {'id': 'c', 'kind': 'constraint', 'text': '匿名', 'evidence': ['匿名']}],
                'links': [{'from': 'c', 'to': 't', 'relation': 'applies_to', 'evidence': ['匿名']}]}
    monkeypatch.setitem(CASES, 'repeat', {'raw': raw, 'proposal': proposal})
    _, graph, items, links = prepare(client, monkeypatch, 'repeat')
    task, fact = items['t'], items['c']
    edge, = links
    chosen = {}
    for kind, owner, count in [('items', task, 2), ('items', fact, 3), ('links', edge, 3)]:
        url = f"{graph}/{kind}/{owner['id']}/evidence"
        quote, spans = owner['evidence'][0]['quote'], owner['evidence'][0]['spans']
        assert len(spans) == count
        start, end = spans[1]
        assert raw[start:end] == quote
        for diff in [1, len(raw)]:
            assert client.post(url, json={'operation_id': str(uuid4()), 'expected_version': 0, 'index': 0, 'start': start+diff, 'end': end+diff}).status_code == 422
        body = {'operation_id': str(uuid4()), 'expected_version': 0, 'index': 0, 'start': start, 'end': end}
        for _ in range(2):
            assert client.post(url, json=body).status_code == 200
        chosen[owner['id']] = spans[1]
    assert client.patch(graph+'/items/'+task['id'], json={'text': '整理匿名简报'}).status_code == 200
    fresh = client.get(graph).json()
    for owner in fresh['items'] + fresh['links']:
        assert owner['evidence'][0]['selected_span'] == chosen[owner['id']]
        assert owner['evidence'][0]['needs_clarification'] is False
    assert decide(client, graph, fact).status_code == 200
    assert adopt(client, graph, edge).status_code == 200
    confirmed = decide(client, graph, task)
    assert confirmed.status_code == 200, confirmed.text
    trace = client.get(graph+'/tasks/'+confirmed.json()['task_id']+'/source').json()
    saved = trace['confirmation']
    assert saved['evidence'][0]['selected_span'] == chosen[task['id']]
    adopted, = saved['adopted']
    for key in ['fact', 'link']:
        assert adopted[key]['evidence'][0]['selected_span'] == chosen[adopted[key]['id']]
    assert sum(a['action'] == 'choose_evidence' for a in trace['history']) == 3
    register(client, 'other-reviewer@example.test')
    assert client.post(url, json=body).status_code == 404


def legacy_answer(db, question, edge):
    # Persist the pre-disambiguation answer format, including its original audit event.
    q = db.get(CandidateItem, UUID(question['id']))
    batch = db.get(ExtractionBatch, q.batch_id)
    original = {'reason': '发送给负责人', 'link_id': edge['id'], 'question_id': question['id'],
                'target_id': edge['to_id'], 'actor': str(q.reviewed_by),
                'evidence': edge['evidence'], 'question_evidence': question['evidence']}
    q.clarification = {'state': 'reviewed', 'answers': {edge['id']: original}}
    review = db.scalar(select(AuditLog).where(AuditLog.target_id == q.id))
    audit = AuditLog(workspace_id=review.workspace_id, actor_id=q.reviewed_by, action='answer_question',
                     target_type='inbox_candidate_links', target_id=UUID(edge['id']),
                     after_json={**original, 'batch_id': str(q.batch_id), 'source_id': str(batch.source_id)})
    db.add(audit)
    db.commit()
    return q, batch, original, audit


def add_qualifier_graph(proposal):
    proposal['items'].extend([
        {'id': 'c', 'kind': 'constraint', 'text': '按会议口径撰写', 'evidence': ['按会议口径撰写']},
        {'id': 'd', 'kind': 'date', 'text': '上周五', 'evidence': ['上周五'],
         'time': {'raw': '上周五', 'tense': 'historical', 'role': 'event', 'form': 'relative'}},
        {'id': 'other', 'kind': 'task', 'text': '归档附件', 'evidence': ['请归档附件']},
    ])
    proposal['links'].extend([
        {'from': 'c', 'to': 't', 'relation': 'applies_to', 'evidence': ['按会议口径撰写']},
        {'from': 'c', 'to': 'd', 'relation': 'qualified_by', 'evidence': ['会议在上周五']},
    ])
    return '按会议口径撰写。会议在上周五。请归档附件。'


@pytest.mark.parametrize(('qualified', 'occurrence'), [(False, 1), (True, 0), (True, 1)],
                         ids=['direct-second', 'qualifier-first', 'qualifier-second'])
@pytest.mark.parametrize('item_first', [True, False])
def test_legacy_answer_replay_and_snapshot(client, db, monkeypatch, item_first, qualified, occurrence):
    label = '核对收件人'
    raw = '请发送报告。初稿：核对收件人。定稿：核对收件人。'
    proposal = {'items': [{'id': 't', 'kind': 'task', 'text': '发送报告', 'evidence': ['请发送报告']},
                          {'id': 'q', 'kind': 'ambiguity', 'text': label, 'evidence': [label]}],
                'links': [{'from': 'q', 'to': 't', 'relation': 'questions', 'evidence': [label]}]}
    if qualified:
        proposal['links'][0]['to'] = 'd'
        raw += add_qualifier_graph(proposal)
    monkeypatch.setitem(CASES, 'legacy', {'raw': raw, 'proposal': proposal})
    _, graph, items, links = prepare(client, monkeypatch, 'legacy')
    task, question = items['t'], items['q']
    edge = links[0]
    if qualified:
        for key in ('c', 'd'):
            assert decide(client, graph, items[key]).status_code == 200
        for relation in links[1:]:
            assert adopt(client, graph, relation).status_code == 200
    assert decide(client, graph, question).status_code == 200
    assert adopt(client, graph, edge).status_code == 200
    if qualified:
        before_answer = client.get(graph).json()
        display = next(i['clarification'] for i in before_answer['items'] if i['id'] == task['id'])
        assert display['kind'] == 'ambiguity' and question['id'] in display['fact_ids']
        assert decide(client, graph, task).json()['detail'] == 'clarification_required'
    q, batch, original, audit = legacy_answer(db, question, edge)
    if qualified:
        other = decide(client, graph, items['other'])
        assert other.status_code == 200 and other.json()['confirmation']['answers'] == []

    def counts():
        return tuple(db.scalar(select(func.count()).select_from(model)) for model in (Task, TaskEvent, AuditLog))

    def blocked(reason='ambiguous_evidence'):
        before = counts()
        response = decide(client, graph, task)
        assert (response.status_code, response.json()['detail']) == (409, reason)
        assert counts() == before
    blocked()
    selections = {}
    order = [('items', question), ('links', edge)]
    for kind, owner in (order if item_first else reversed(order)):
        start, end = owner['evidence'][0]['spans'][occurrence]
        op = str(uuid4())
        choice = {'operation_id': op, 'expected_version': 0, 'index': 0, 'start': start, 'end': end}
        assert client.post(f"{graph}/{kind}/{owner['id']}/evidence", json=choice).status_code == 200
        if not selections:
            blocked()
        selections[owner['id']] = op
    replay = client.post(graph+'/links/'+edge['id']+'/answer', json={'reason': original['reason']})
    assert replay.status_code == 200 and replay.json() == original
    if qualified:
        # A stale version or another owner's event must never authenticate this selection.
        selected = q.evidence[0]
        for change in [{'version': 2}, {'selection_event_id': selections[edge['id']]}]:
            with db.begin_nested() as savepoint:
                q.evidence = [{**selected, **change}]
                db.flush()
                blocked('missing_evidence_audit')
                savepoint.rollback()
    result = decide(client, graph, task)
    assert result.status_code == 200, result.text
    trace = client.get(graph+'/tasks/'+result.json()['task_id']+'/source').json()
    saved, = trace['confirmation']['answers']
    assert saved['reason'] == original['reason'] and saved['target_id'] == edge['to_id']
    if qualified:
        assert db.get(Task, UUID(result.json()['task_id'])).due_at is None
        adopted, = trace['confirmation']['adopted']
        qualifier, = adopted['qualifiers']
        assert (adopted['fact']['id'], qualifier['fact']['id']) == (items['c']['id'], items['d']['id'])
        before = counts()
        again = decide(client, graph, task)
        assert again.status_code == 200 and again.json()['confirmation'] == trace['confirmation']
        assert counts() == before
    assert saved['snapshot_version'] == 2 and saved['generation'] == batch.generation
    assert (saved['source_id'], saved['batch_id']) == (str(batch.source_id), str(batch.id))
    assert saved['answer_event_id'] == str(audit.id)
    history = {e['id']: e for e in trace['history']}
    assert sum(e['action'] == 'answer_question' for e in history.values()) == 1
    for key, owner in [('evidence', edge), ('question_evidence', question)]:
        entry, = saved[key]
        assert entry['audit_id'] == selections[owner['id']]
        assert entry['evidence_id'].endswith('/'+owner['id']+'/0')
        assert entry['selected_span'] == owner['evidence'][0]['spans'][occurrence] and entry['version'] == 1
        assert raw[slice(*entry['selected_span'])] == entry['quote'] == label
        assert history[entry['audit_id']]['target_id'] == owner['id']
    db.refresh(q)
    assert q.clarification['answers'][edge['id']] == original


@pytest.mark.parametrize('unadopted', ['pending_link', 'rejected_link', 'rejected_date'])
def test_unadopted_qualifier_question_is_local(client, monkeypatch, unadopted):
    proposal = {'items': [
        {'id': 't', 'kind': 'task', 'text': '撰写报告', 'evidence': ['撰写报告']},
        {'id': 'q', 'kind': 'ambiguity', 'text': '是哪次会议', 'evidence': ['是哪次会议']},
    ], 'links': [{'from': 'q', 'to': 'd', 'relation': 'questions', 'evidence': ['是哪次会议']}]}
    raw = '撰写报告。是哪次会议？' + add_qualifier_graph(proposal)
    monkeypatch.setitem(CASES, 'unadopted', {'raw': raw, 'proposal': proposal})
    _, graph, items, (question, applies, qualifier) = prepare(client, monkeypatch, 'unadopted')
    assert decide(client, graph, items['c']).status_code == 200
    assert decide(client, graph, items['q']).status_code == 200
    assert adopt(client, graph, question).status_code == 200
    assert adopt(client, graph, applies).status_code == 200
    date_state = 'rejected' if unadopted == 'rejected_date' else 'accepted'
    assert client.post(graph+'/items/review', json={'decision': {
        'item_id': items['d']['id'], 'state': date_state}}).status_code == 200
    if unadopted != 'pending_link':
        state = 'rejected' if unadopted == 'rejected_link' else 'accepted'
        assert client.post(graph+'/links/review', json={'link_id': qualifier['id'], 'state': state}).status_code == 200
    shown = next(i for i in client.get(graph).json()['items'] if i['id'] == items['t']['id'])
    assert (shown['clarification'] or {}).get('state') != 'open'
    result = decide(client, graph, items['t'])
    assert result.status_code == 200, result.text
    snapshot = result.json()['confirmation']
    assert snapshot['adopted'][0]['qualifiers'] == [] and snapshot['answers'] == []


@pytest.mark.parametrize('scenario', ['chain_item_first', 'chain_link_first', 'shared', 'cycle', 'reject_secondary'])
def test_recursive_questions(client, db, monkeypatch, scenario):
    def node(key, kind, text):
        return {'id': key, 'kind': kind, 'text': text, 'evidence': [text]}

    def relation(src, dst, quote, kind='questions'):
        return {'from': src, 'to': dst, 'relation': kind, 'evidence': [quote]}

    nodes = [node('t', 'task', '提交报告'), node('q1', 'ambiguity', '收件人'), node('q2', 'ambiguity', '授权')]
    edges = [relation('q1', 't', '收件人'), relation('q2', 'q1', '授权')]
    if scenario == 'shared':
        nodes.append(node('c', 'constraint', '匿名'))
        edges.extend([relation('c', 't', '匿名', 'applies_to'), relation('q1', 'c', '收件人')])
    if scenario == 'cycle':
        edges.append(relation('q1', 'q2', '收件人'))
    raw = '提交报告；核对收件人；核对授权；检查授权；匿名。'
    monkeypatch.setitem(CASES, 'chain', {'raw': raw, 'proposal': {'items': nodes, 'links': edges}})
    _, graph, items, links = prepare(client, monkeypatch, 'chain')
    task, q1, q2 = items['t'], items['q1'], items['q2']
    first, second = links[:2]
    for item in items.values():
        if item['kind'] != 'task':
            assert decide(client, graph, item).status_code == 200
    for edge in links:
        if scenario == 'reject_secondary' and edge == second:
            assert client.post(graph+'/links/review', json={'link_id': edge['id'], 'state': 'rejected'}).status_code == 200
        else:
            assert adopt(client, graph, edge).status_code == 200

    def blocked(reason):
        def counts():
            return tuple(db.scalar(select(func.count()).select_from(m)) for m in (Task, TaskEvent, AuditLog))
        before = counts()
        issue = next(i['clarification'] for i in client.get(graph).json()['items'] if i['id'] == task['id'])
        assert (issue['state'], issue['reason']) == ('open', reason)
        response = decide(client, graph, task)
        assert (response.status_code, response.json()['detail']) == (409, reason)
        assert counts() == before

    def answer(edge):
        assert client.post(graph+'/links/'+edge['id']+'/answer', json={'reason': '已核实'}).status_code == 200

    blocked('question_cycle' if scenario == 'cycle' else 'clarification_required')
    answer(first)
    if scenario == 'reject_secondary':
        confirmed = decide(client, graph, task).json()['confirmation']
        assert [a['link_id'] for a in confirmed['answers']] == [first['id']]
        return
    if scenario in ('shared', 'cycle'):
        answer(links[-1])
    if scenario != 'cycle':
        blocked('clarification_required')
    row, _, original, audit = legacy_answer(db, q2, second)
    order = [('items', q2), ('links', second)]
    if scenario == 'chain_link_first':
        order.reverse()
    selections = {}
    for kind, owner in order:
        blocked('question_cycle' if scenario == 'cycle' else 'ambiguous_evidence')
        start, end = owner['evidence'][0]['spans'][1]
        op = str(uuid4())
        choice = {'operation_id': op, 'expected_version': 0, 'index': 0, 'start': start, 'end': end}
        assert client.post(f"{graph}/{kind}/{owner['id']}/evidence", json=choice).status_code == 200
        selections[owner['id']] = op
    if scenario == 'cycle':
        blocked('question_cycle')
        return
    result = decide(client, graph, task)
    assert result.status_code == 200, result.text
    trace = client.get(graph+'/tasks/'+result.json()['task_id']+'/source').json()
    saved = trace['confirmation']['answers']
    assert sorted(a['link_id'] for a in saved) == sorted(e['id'] for e in links if e['relation'] == 'questions')
    upstream = next(a for a in saved if a['link_id'] == second['id'])
    assert upstream['target_id'] == q1['id'] and upstream['answer_event_id'] == str(audit.id)
    history = {event['id']: event for event in trace['history']}
    for key, owner in [('question_evidence', q2), ('evidence', second)]:
        entry, = upstream[key]
        assert entry['selected_span'] == owner['evidence'][0]['spans'][1] and entry['version'] == 1
        assert history[selections[owner['id']]]['id'] == entry['audit_id']
    db.refresh(row)
    assert row.clarification['answers'][second['id']] == original


@pytest.mark.parametrize(('mandatory', 'day', 'status'), [
    (False, 3, 200), (True, 3, 200), (True, 4, 200), (True, 5, 422), (True, 1, 422),
], ids=['second-preference', 'inside-window', 'after-preference-at-hard-upper', 'above-hard-upper', 'below-hard-lower'])
def test_preference_deadlines(client, db, monkeypatch, mandatory, day, status):
    def stamp(day):
        return f'2026-12-{day:02d}T17:00:00+08:00'
    nodes = [{'kind': 'task', 'id': 't', 'text': '提交报告', 'evidence': ['提交报告']}]
    edges = []
    bounds = [('a', 1, 'upper', 'preference'), ('b', 3, 'upper', 'preference')]
    if mandatory:
        bounds.extend([('lo', 2, 'lower', 'mandatory'), ('hi', 4, 'upper', 'mandatory')])
    for key, limit, bound, strength in bounds:
        raw = stamp(limit)
        nodes.append({'id': key, 'kind': 'date', 'text': raw, 'evidence': [raw], 'time': {
            'raw': raw, 'role': 'deadline', 'tense': 'current', 'form': 'absolute', 'bound': bound,
            'inclusive': True, 'strength': strength}})
        edges.append({'from': key, 'to': 't', 'evidence': [raw], 'relation': 'applies_to'})
    monkeypatch.setitem(CASES, 'preferences', {'raw': '。'.join(n['text'] for n in nodes),
                        'proposal': {'items': nodes, 'links': edges}})
    _, graph, items, links = prepare(client, monkeypatch, 'preferences')
    for edge in links:
        assert adopt(client, graph, edge).status_code == 200
    for key, *_ in bounds:
        assert decide(client, graph, items[key]).status_code == 200
    task = items['t']
    shown = next(i for i in client.get(graph).json()['items'] if i['id'] == task['id'])
    assert (shown['clarification'] or {}).get('state') != 'open'
    assert decide(client, graph, task).json()['detail'] == 'confirmed_time_required'
    clock = {'decision': 'confirm_time', 'candidate_task_id': task['id'], 'date_id': items['b']['id'],
             'link_id': links[1]['id'], 'timezone': 'Asia/Shanghai', 'confirmed_time': stamp(day)}
    result = decide(client, graph, task, time_decision=clock)
    assert result.status_code == status, result.text
    if status == 200:
        from datetime import datetime
        assert db.get(Task, UUID(result.json()['task_id'])).due_at == datetime.fromisoformat(stamp(day))
        assert result.json()['confirmation']['time_decision']['link_id'] == links[1]['id']
    else:
        assert result.json()['detail'] == 'outside_delivery_window'
        assert db.scalar(select(func.count()).select_from(Task)) == 0
