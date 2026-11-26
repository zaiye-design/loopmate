import json

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from uuid import UUID, uuid4

from app.api import growth as api
from app.core.permissions import get_db
from app.models import AchievementSkill, AuditLog, Finding, GapReport, Task, TaskEvent
from app.services import extraction
from conftest import register

ROOT = '/api/growth'
QUOTE = '你梳理了访谈主题'
RAW = '  导师反馈：你梳理了访谈主题。下次补齐验证步骤。  '
OBS = {'kind': 'strength', 'skill': '用户研究', 'category': '研究', 'conclusion': '能归纳主题',
       'quote': QUOTE, 'suggestion': '下次将访谈发现与录音时间点逐一对应。'}
REQ = {'requirement': '能主持访谈', 'skill': '用户研究', 'matched_skill': '用户研究',
       'evidence_keys': ['F1'],
       'action': '完成一份访谈提纲并邀请同事试访。'}


def post(c, path, body):
    r = c.post(ROOT+path, json=body)
    assert r.is_success, r.text
    return r.json()


def seed(c, mock):
    register(c)
    fb = post(c, '/feedback', {'title': '访谈复盘', 'kind': '导师评价', 'raw': RAW})
    mock.setattr(extraction, 'chat_json', lambda *_: json.dumps({'findings': [OBS]}))
    analyzed = post(c, '/feedback/'+fb['id']+'/analyze', {})
    return fb['id'], analyzed['findings'][0]['id']


def accept(c, oid):
    return post(c, '/findings/'+oid+'/review', {'state': 'accepted'})['skill_id']


def gap(c, mock, keys=('F1',)):
    mock.setattr(extraction, 'chat_json', lambda *_: json.dumps({'requirements': [{**REQ,'evidence_keys':list(keys)}]}))
    return post(c, '/reports', {'role': '研究员', 'mode': 'manual', 'source': REQ['requirement']})


def test_feedback_preserves_source_and_review(client, monkeypatch):
    fid, oid = seed(client, monkeypatch)
    assert client.get(ROOT+'/skills').json() == []
    assert client.get(ROOT+'/feedback').json()[0]['id'] == fid
    assert client.get(ROOT+'/feedback/'+fid).json()['raw'] == RAW
    assert post(client, '/feedback/'+fid+'/analyze', {})['findings'][0]['id'] == oid
    path = '/findings/'+oid+'/review'
    assert client.post(ROOT+path,json={'state':'accepted','edit':{**OBS,'quote':'非原文'}}).status_code == 422
    sid = accept(client, oid)
    assert accept(client, oid) == sid
    evidence = client.get(ROOT+'/skills/'+sid).json()
    assert evidence['feedback'][0]['quote'] == QUOTE
    assert evidence['feedback'][0]['id'] == fid and evidence['history']
    assert client.post(ROOT+path,json={'state':'rejected'}).status_code == 409


def test_reject_and_manual_crud(client, monkeypatch):
    _, oid = seed(client,monkeypatch)
    post(client, '/findings/'+oid+'/review', {'state':'rejected'})
    assert client.get(ROOT+'/skills').json() == []
    skill = post(client, '/skills', {'name':'演示','description':'清楚表达'})
    path = ROOT+'/skills/'+skill['id']
    assert client.put(path,json={'name':'表达','category':'沟通'}).json()['name'] == '表达'
    assert client.get(path).json()['status'] == 'insufficient'
    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404


@pytest.mark.parametrize('failure,status', [('json',502),('quote',502),('extra',502),('timeout',504)])
def test_failed_feedback_is_retryable(client, db, monkeypatch, failure,status):
    register(client)
    fid = post(client,'/feedback',{'title':'记录','kind':'工作总结','raw':RAW})['id']
    def fail(*args):
        if failure == 'timeout':
            raise HTTPException(504,'模型请求超时，可重试。')
        if failure == 'json':
            return '{'
        invalid = {**OBS, **({'quote':'不存在'} if failure=='quote' else {'score':90})}
        return json.dumps({'findings':[OBS,invalid]})
    monkeypatch.setattr(extraction,'chat_json',fail)
    assert client.post(ROOT+'/feedback/'+fid+'/analyze').status_code == status
    assert db.scalar(select(func.count()).select_from(Finding)) == 0
    assert client.get(ROOT+'/feedback/'+fid).json()['raw'] == RAW


@pytest.mark.parametrize('status', ['draft', 'archived', 'confirmed'])
def test_only_confirmed_achievements_can_be_linked(client, db, status):
    register(client)
    sid = post(client, '/skills', {'name': '验证'})['id']
    aid = client.post('/api/achievements', json={'title': '试验记录', 'status': status}).json()['id']
    options = client.get(ROOT+'/options').json()['achievements']
    response = client.put(f'{ROOT}/skills/{sid}/achievements/{aid}')
    count = db.scalar(select(func.count()).select_from(AchievementSkill))
    if status == 'confirmed':
        assert options == [{'id': aid, 'title': '试验记录'}]
        assert response.status_code == 200 and response.json()['achievements'][0]['id'] == aid
        assert count == 1
    else:
        assert options == []
        assert response.status_code == 409
        assert response.json()['detail'] == '只有已确认的成果可以关联为能力证据'
        assert count == 0


def test_archiving_existing_evidence_preserves_tags_and_historical_report(client, monkeypatch):
    _, oid = seed(client, monkeypatch)
    sid = accept(client, oid)
    aid = client.post('/api/achievements', json={'title': '试验记录', 'status': 'confirmed',
                      'tags': ['用户研究']}).json()['id']
    report = gap(client, monkeypatch, ('A1',))
    archived = client.patch('/api/achievements/'+aid, json={'status': 'archived'})
    assert archived.json()['tags'] == ['用户研究']
    assert client.get(ROOT+'/skills/'+sid).json()['achievements'] == []
    path = ROOT+'/reports/'+report['id']
    assert client.get(path).json()['results'][0]['profile']['achievements'][0]['id'] == aid
    assert client.post(path+'/requirements/0/review', json={'skill_id': sid, 'action': '核对资料',
                       'evidence_ids': [aid]}).status_code == 422


def test_achievement_evidence_and_role_snapshot(client,monkeypatch):
    _, oid = seed(client,monkeypatch)
    sid = accept(client,oid)
    pid = client.post('/api/projects',json={'name':'访谈项目'}).json()['id']
    tid = client.post('/api/tasks',json={'title':'试访','project_id':pid}).json()['id']
    aid = client.post('/api/achievements',json={'title':'问题清单','status':'confirmed',
                      'task_ids':[tid],'project_id':pid}).json()['id']
    r = client.put(f'{ROOT}/skills/{sid}/achievements/{aid}')
    assert r.status_code == 200, r.text
    evidence = r.json()['achievements'][0]
    assert evidence['project_id']==pid and evidence['tasks'][0]['id']==tid
    report = gap(client,monkeypatch,('A1','F1'))
    item = report['results'][0]
    assert item['status']=='supported' and item['profile']['achievements'][0]['id']==aid
    client.patch('/api/achievements/'+aid,json={'title':'新版清单'})
    path = ROOT+'/reports/'+report['id']
    assert client.get(path).json()['results'][0]['profile']['achievements'][0]['title']=='问题清单'
    assert client.get(ROOT+'/reports').json()[0]['id']==report['id']
    assert client.delete(ROOT+'/skills/'+sid).status_code==409


@pytest.mark.parametrize('known,confirm,expected', [(False,False,'uncovered'),(True,False,'improving'),
                                                    (True,True,'confirmed_gap')])
def test_lack_of_evidence_is_not_lack_of_ability(client,monkeypatch,known,confirm,expected):
    _, oid = seed(client,monkeypatch)
    if known:
        post(client,'/findings/'+oid+'/review',{'state':'accepted','confirmed_gap':confirm,
             'edit':{**OBS,'kind':'improvement','quote':'下次补齐验证步骤'}})
    monkeypatch.setattr(extraction,'chat_json',lambda *_:json.dumps({'requirements':[
        {**REQ, 'matched_skill':'用户研究' if known else None, 'evidence_keys':['F1'] if known else []}]}))
    r = post(client,'/reports',{'role':'分析师','mode':'jd','source':'要求：能主持访谈'})
    assert r['results'][0]['status']==expected


def test_scope(client,monkeypatch):
    fid,oid=seed(client,monkeypatch)
    sid=accept(client,oid)
    report=gap(client,monkeypatch)
    aid=client.post('/api/achievements',json={'title':'私有'}).json()['id']
    tid=client.post('/api/tasks',json={'title':'私有'}).json()['id']
    register(client,'other@example.test')
    for path in ('/feedback/'+fid,'/skills/'+sid,'/reports/'+report['id']):
        assert client.get(ROOT+path).status_code==404
    mine=post(client,'/skills',{'name':'本人'})['id']
    assert client.put(f'{ROOT}/skills/{mine}/achievements/{aid}').status_code==404
    assert client.post(ROOT+'/feedback',json={'title':'记录','kind':'其他','raw':RAW,'task_id':tid}).status_code==404
    assert client.post(ROOT+'/findings/'+oid+'/review',json={'state':'accepted'}).status_code==404
    assert client.post(ROOT+'/reports/'+report['id']+'/requirements/0/task',json={'title':'任务'}).status_code==404


def test_task_creation_requires_review_of_that_requirement(client, db, monkeypatch):
    register(client)
    requirements = ['主持访谈', '验证需求']
    proposals = [{**REQ, 'requirement': text, 'matched_skill': None, 'evidence_keys': []}
                 for text in requirements]
    monkeypatch.setattr(extraction, 'chat_json', lambda *_: json.dumps({'requirements': proposals}))
    report = post(client, '/reports', {'role': '研究员', 'source': '\n'.join(requirements), 'mode': 'manual'})
    path = '/reports/'+report['id']+'/requirements/'
    post(client, path+'0/review', {'action': '完成试访', 'skill_id': None, 'evidence_ids': []})
    body = {'title': '验证一个需求'}
    audit_count = select(func.count()).select_from(AuditLog)
    before = db.scalar(audit_count)
    denied = client.post(ROOT+path+'1/task', json=body)
    assert denied.status_code == 409 and denied.json()['detail'] == '请先完成能力匹配与建议审核'
    assert db.scalar(audit_count) == before
    assert db.scalar(select(func.count()).select_from(Task)) == 0
    assert db.scalar(select(func.count()).select_from(TaskEvent)) == 0
    assert client.get(ROOT+'/reports/'+report['id']).json()['results'][1]['task_id'] is None
    post(client, path+'1/review', {'action': '记录验证结论', 'skill_id': None, 'evidence_ids': []})
    reviewed = db.scalar(audit_count)
    task = post(client, path+'1/task', body)
    assert '记录验证结论' in task['description']
    assert post(client, path+'1/task', body)['id'] == task['id']
    assert db.scalar(audit_count) == reviewed + 2
    assert db.scalar(select(func.count()).select_from(Task)) == 1
    assert db.scalar(select(func.count()).select_from(TaskEvent)) == 1
    assert client.get(ROOT+'/reports/'+report['id']).json()['results'][1]['task_id'] == task['id']


def test_action_review_idempotence_and_rollback(client,db,monkeypatch):
    _,oid=seed(client,monkeypatch)
    sid=accept(client,oid)
    report=gap(client,monkeypatch)
    path='/reports/'+report['id']+'/requirements/0'
    result=post(client,path+'/review',{'action':'试访并记录问题','skill_id':sid,'evidence_ids':[oid]})
    assert result['results'][0]['original_match']['action']==REQ['action']
    original=api.record_change
    def fail(db,current,row,action,**kwargs):
        if action=='confirm_action':
            raise HTTPException(409,'模拟事务失败')
        return original(db,current,row,action,**kwargs)
    monkeypatch.setattr(api,'record_change',fail)
    connection = db.connection()
    def request_session():
        with Session(bind=connection, join_transaction_mode='create_savepoint') as session:
            yield session
    monkeypatch.setitem(client.app.dependency_overrides, get_db, request_session)
    assert client.post(ROOT+path+'/task',json={'title':'试访'}).status_code==409
    assert db.scalar(select(func.count()).select_from(Task))==0
    assert client.get(ROOT+'/reports/'+report['id']).json()['results'][0]['task_id'] is None
    monkeypatch.setattr(api,'record_change',original)
    one=post(client,path+'/task',{'title':'试访'})
    assert post(client,path+'/task',{'title':'试访'})['id']==one['id']
    assert db.scalar(select(func.count()).select_from(TaskEvent))==1


def test_invented_or_incomplete_requirements_rejected(client,monkeypatch):
    register(client)
    monkeypatch.setattr(extraction,'chat_json',lambda *_:json.dumps({'requirements':[{**REQ,'matched_skill':None,'evidence_keys':[]}]}))
    for source in ('无关的原文','能主持访谈\n会撰写报告'):
        assert client.post(ROOT+'/reports',json={'role':'研究员','mode':'manual','source':source}).status_code==502
    assert not client.get(ROOT+'/reports').json()


def test_each_requirement_needs_its_own_evidence(client, monkeypatch):
    _, oid = seed(client, monkeypatch)
    sid = accept(client, oid)
    source = '能主持访谈\n能验证研究假设'
    def model(data, instructions):
        catalog = json.loads(data)['能力与已审核证据']
        assert len(catalog) == 1
        evidence, = catalog[0]['evidence']
        assert evidence['quote'] == QUOTE and RAW not in data
        return json.dumps({'requirements': [REQ, {**REQ, 'requirement': '能验证研究假设', 'evidence_keys': []}]})
    monkeypatch.setattr(extraction,'chat_json',model)
    report = post(client, '/reports', {'role':'研究员','source':source,'mode':'manual'})
    assert [r['status'] for r in report['results']] == ['supported','insufficient']
    assert report['inventory'][0]['id'] == sid
    path = ROOT+'/reports/'+report['id']+'/requirements/1/review'
    assert client.post(path, json={'skill_id':sid,'action':'验证一个假设','evidence_ids':[str(uuid4())]}).status_code == 422
    assert client.get(ROOT+'/reports/'+report['id']).json()['results'][1]['status'] == 'insufficient'


def test_unknown_model_evidence_is_not_published(client, monkeypatch):
    _, oid = seed(client,monkeypatch)
    accept(client,oid)
    monkeypatch.setattr(extraction,'chat_json',lambda *_:json.dumps({'requirements':[{**REQ,'evidence_keys':['A99']}]}))
    assert client.post(ROOT+'/reports',json={'role':'分析师','mode':'jd','source':REQ['requirement']}).status_code==502
    assert client.get(ROOT+'/reports').json()==[]


def test_task_deletion_and_project_archive_preserve_original(client):
    register(client)
    pid = client.post('/api/projects',json={'name':'临时项目'}).json()['id']
    tid = client.post('/api/tasks',json={'title':'记录访谈','project_id':pid}).json()['id']
    row = post(client,'/feedback',{'kind':'项目复盘','title':'复盘','raw':RAW,'task_id':tid})
    assert row['project_id'] == pid
    assert client.delete('/api/tasks/'+tid).status_code == 204
    assert client.delete('/api/projects/'+pid).json()['status'] == 'archived'
    saved = client.get(ROOT+'/feedback/'+row['id']).json()
    assert saved['raw']==RAW and saved['project_id'] == pid and saved['task_id'] is None


@pytest.fixture
def reviewed_growth_requirement(client, monkeypatch):
    _, oid = seed(client, monkeypatch)
    sid = accept(client, oid)
    report = gap(client, monkeypatch)
    path = '/reports/'+report['id']+'/requirements/0'
    post(client, path+'/review', {'skill_id': sid, 'action': '完成试访', 'evidence_ids': [oid]})
    return report['id'], path+'/task'


@pytest.mark.parametrize('legacy', [False, True], ids=['current-report', 'legacy-array'])
def test_growth_task_delete_protects_reference(client, db, reviewed_growth_requirement, legacy):
    rid, confirm = reviewed_growth_requirement
    if legacy:
        row = db.get(GapReport, UUID(rid))
        row.results = row.results['requirements']
        db.commit()
    task = post(client, confirm, {'title': '完成试访'})
    url = '/api/tasks/'+task['id']
    report_url = ROOT+'/reports/'+rid
    before = client.get(report_url).json()
    assert before['results'][0]['task_id'] == task['id']
    audit_count = select(func.count()).select_from(AuditLog)
    before_count = db.scalar(audit_count)
    events = client.get(url+'/events').json()
    denied = client.delete(url)
    assert denied.status_code == 409
    assert denied.json()['detail'] == '该任务已关联成长报告，不能删除。可以将任务状态改为已取消，以保留历史记录。'
    assert client.get(url).json()['id'] == task['id']
    assert client.get(report_url).json() == before
    assert db.scalar(audit_count) == before_count
    assert client.get(url+'/events').json() == events

    ordinary = client.post('/api/tasks', json={'title': task['title']}).json()
    ordinary_url = '/api/tasks/'+ordinary['id']
    assert client.delete(ordinary_url).status_code == 204
    assert client.get(ordinary_url).status_code == 404


def test_cancelled_growth_task_keeps_reference_and_replays(client, reviewed_growth_requirement):
    rid, confirm = reviewed_growth_requirement
    body = {'title': '完成试访'}
    task = post(client, confirm, body)
    url = '/api/tasks/'+task['id']
    assert client.patch(url, json={'status': 'cancelled'}).status_code == 200
    requirement = client.get(ROOT+'/reports/'+rid).json()['results'][0]
    assert (requirement['task_id'], requirement['task_title']) == (task['id'], task['title'])
    assert client.get('/api/tasks/'+requirement['task_id']).json()['status'] == 'cancelled'
    replay = post(client, confirm, body)
    assert (replay['id'], replay['status']) == (task['id'], 'cancelled')
    assert client.get('/api/tasks').json()['total'] == 1
    assert client.delete(url).status_code == 409


def test_task_delete_ignores_foreign_reports_and_incidental_snapshot_ids(client, db):
    foreign = register(client)
    local = register(client, 'local@example.test')
    tid = client.post('/api/tasks', json={'title': '普通任务'}).json()['id']
    # Only requirements[*].task_id in the task's own workspace is a creation reference.
    for owner, results in [
        (foreign, {'requirements': [{'task_id': tid}]}),
        (local, {'inventory': [{'task_id': tid}], 'requirements': [{'task_id': None, 'profile': {'task_id': tid}}]}),
    ]:
        db.add(GapReport(workspace_id=UUID(owner['workspace']['id']), created_by=UUID(owner['id']),
                         role='研究员', source='主持访谈', mode='manual', results=results))
    db.commit()
    url = '/api/tasks/'+tid
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
