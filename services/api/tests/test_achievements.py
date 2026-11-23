import io
import zipfile
from uuid import UUID
import pytest
from PIL import Image
from app.core.config import get_settings
from app.models.evidence import Artifact
from app.models.work import AuditLog
from app.core.permissions import get_db
from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from conftest import register
from test_work import create_task, create_project

@pytest.fixture(autouse=True)
def private_files(tmp_path,monkeypatch):
    monkeypatch.setattr(get_settings(),'upload_root',tmp_path)

def create(client,**kwargs):
    r=client.post('/api/achievements',json={'title':'真实交付','description':'我的实际工作',**kwargs})
    assert r.status_code==201,r.text
    return r.json()

def test_crud_links_confirmation_dashboard(client):
    register(client)
    p=create_project(client)
    t1=create_task(client,project_id=p['id'],status='done')
    t2=create_task(client,project_id=p['id'])
    a=create(client,project_id=p['id'],task_ids=[t1['id'],t2['id']],tags=['沟通','分析'])
    url='/api/achievements/'+a['id']
    assert len(a['tasks'])==2 and a['project']['id']==p['id']
    assert client.get('/api/dashboard').json()['counts']['achievements']==0
    body={'title':'修订成果','project_id':p['id'],'task_ids':[t1['id'],t2['id']],'tags':['沟通'],'status':'confirmed'}
    r=client.patch(url,json=body)
    assert r.status_code==200,r.text
    assert r.json()['confirmed_at'] and r.json()['confirmed_by']
    assert client.get('/api/dashboard').json()['achievements'][0]['id']==a['id']
    assert client.get('/api/achievements',params={'q':'修订','tag':'沟通','project_id':p['id'],'task_id':t2['id']}).json()['total']==1
    body['status']='archived'
    assert client.patch(url,json=body).json()['status']=='archived'
    assert client.get('/api/dashboard').json()['counts']['achievements']==0
    assert client.get('/api/achievements',params={'status':'archived'}).json()['total']==1
    assert client.delete(url).status_code==204
    assert client.get(url).status_code==404
    assert client.get('/api/tasks/'+t1['id']).status_code==200

def test_patch_preserves_omitted_fields_and_audits_relations(client, db):
    user = register(client)
    tasks = [create_task(client)['id'] for _ in range(2)]
    original = create(client, project_id=create_project(client)['id'], task_ids=tasks,
                      tags=['分析'], situation='背景', responsibility='职责', action='行动',
                      result='结果', impact_summary='影响', achievement_type='研究', status='confirmed')
    url = '/api/achievements/' + original['id']
    current = original
    for change in [
        {'title': '新标题'}, {'situation': '新背景'}, {'action': None},
        {'project_id': create_project(client)['id']}, {'project_id': None},
        {'task_ids': tasks[1:]}, {'tags': []}, {'task_ids': []},
    ]:
        response = client.patch(url, json=change)
        assert response.status_code == 200, response.text
        updated = response.json()
        assert all(updated[k] == v for k, v in change.items())
        expected_changes = set(change) | {'updated_at'}
        if 'project_id' in change:
            expected_changes.add('project')
        if 'task_ids' in change:
            expected_changes.update(('tasks', 'task_id'))
            assert updated['task_id'] == next(iter(change['task_ids']), None)
        assert all(updated[k] == v for k, v in current.items() if k not in expected_changes)
        log = db.scalar(select(AuditLog).where(AuditLog.target_id == UUID(original['id']))
                        .order_by(AuditLog.created_at.desc()).limit(1))
        assert log.action == 'update' and str(log.actor_id) == user['id'] and log.created_at
        for k in ('project_id', 'task_id', 'task_ids', 'tags', 'status', 'title', 'action', 'situation',
                  'confirmed_by', 'confirmed_at'):
            assert log.before_json[k] == current[k] and log.after_json[k] == updated[k]
        current = updated
    for key in ('tags', 'task_ids', 'title', 'status', 'achievement_type'):
        assert client.patch(url, json={key: None}).status_code == 422
    assert client.patch(url, json={}).json() == current


def test_confirmation_history_survives_status_transitions(client, db):
    user = register(client)
    original = create(client)
    url = '/api/achievements/' + original['id']
    def patch(**fields):
        response = client.patch(url, json=fields)
        assert response.status_code == 200
        return response.json()
    first = patch(status='confirmed')
    last = first
    for change in ({'title':'编辑'}, {'status':'confirmed'}, {'status':'archived'}, {'status':'draft'}):
        last = patch(**change)
        assert last['confirmed_at'] == first['confirmed_at']
        assert last['confirmed_by'] == first['confirmed_by'] == user['id']
        assert client.get('/api/dashboard').json()['counts']['achievements'] == int(last['status'] == 'confirmed')
    second = patch(status='confirmed')
    assert second['confirmed_at'] > first['confirmed_at'] and second['confirmed_by'] == user['id']
    assert client.get('/api/dashboard').json()['counts']['achievements'] == 1
    logs = db.scalars(select(AuditLog).where(AuditLog.target_id == UUID(original['id']),
                      AuditLog.action == 'update').order_by(AuditLog.created_at)).all()
    transitions = [(l.before_json['status'], l.after_json['status']) for l in logs
                   if l.before_json['status'] != l.after_json['status']]
    assert transitions == [('draft','confirmed'), ('confirmed','archived'), ('archived','draft'), ('draft','confirmed')]
    assert logs[-1].before_json['confirmed_at'] == first['confirmed_at']
    assert logs[-1].after_json['confirmed_at'] == second['confirmed_at']


def test_partial_patch_rejects_foreign_links(client):
    register(client)
    foreign_project = create_project(client)['id']
    foreign_task = create_task(client)['id']
    client.post('/api/auth/logout')
    register(client, 'second@example.test')
    original = create(client, tags=['保留'])
    url = '/api/achievements/' + original['id']
    for change in ({'project_id': foreign_project}, {'task_ids': [foreign_task]}):
        assert client.patch(url, json={**change, 'tags': [], 'title': '不应写入'}).status_code == 404
        assert client.get(url).json() == original


def test_failed_audit_rolls_back_entire_patch(client, db, monkeypatch):
    register(client)
    original = create(client, task_ids=[create_task(client)['id']], tags=['原标签'])
    url = '/api/achievements/' + original['id']
    connection = db.connection()
    # A request-scoped session rolls back on close, inside the fixture's outer transaction.
    def request_session():
        with Session(bind=connection, join_transaction_mode='create_savepoint') as session:
            yield session
    monkeypatch.setitem(client.app.dependency_overrides, get_db, request_session)
    def fail_audit(mapper, conn, target):
        raise IntegrityError('test audit insert', {}, ValueError('injected failure'))
    event.listen(AuditLog, 'before_insert', fail_audit)
    try:
        response = client.patch(url, json={'status':'confirmed', 'task_ids':[], 'tags':['新标签']})
    finally:
        event.remove(AuditLog, 'before_insert', fail_audit)
    assert response.status_code == 503
    assert client.get(url).json() == original
    assert not db.scalar(select(AuditLog.id).where(
        AuditLog.target_id == UUID(original['id']), AuditLog.action == 'update'))


def content(kind):
    if kind=='png':
        f=io.BytesIO();Image.new('RGB',(10,10),'green').save(f,'PNG');return f.getvalue()
    if kind=='pdf':return b'%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF'
    f=io.BytesIO()
    with zipfile.ZipFile(f,'w') as z:
        z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr('word/document.xml' if kind=='docx' else 'xl/workbook.xml','<document/>' if kind=='docx' else '<workbook/>')
    return f.getvalue()

@pytest.mark.parametrize('kind',['png','pdf','docx','xlsx'])
def test_real_upload_download_delete(client,db,kind):
    register(client)
    a=create(client)
    url='/api/achievements/'+a['id']+'/attachments'
    data=content(kind)
    r=client.post(url,params={'filename':'交付物.'+kind},content=data,headers={'Content-Type':'application/octet-stream'})
    assert r.status_code==201,r.text
    eid=r.json()['id']
    artifact=db.scalar(select(Artifact).where(Artifact.workspace_id==UUID(a['workspace_id'])))
    assert (get_settings().upload_root/artifact.storage_path).read_bytes()==data
    result=client.get(url+'/'+eid)
    assert result.content==data and 'attachment' in result.headers['content-disposition']
    assert client.get(url+'/'+eid+'?preview=true').status_code==200
    assert client.delete(url+'/'+eid).status_code==204
    assert not (get_settings().upload_root/artifact.storage_path).exists()
    assert client.get(url+'/'+eid).status_code==404

def test_isolation_and_rejected_files(client):
    register(client)
    p=create_project(client);t=create_task(client)
    a=create(client)
    url='/api/achievements/'+a['id']
    r=client.post(url+'/attachments',params={'filename':'proof.png'},content=content('png'))
    eid=r.json()['id']
    for name,data,status in [('../bad.pdf',content('pdf'),400),('bad.exe',b'xx',415),('fake.png',b'hello',415),('big.pdf',b'x'*(10*1024*1024+1),413),('x.pdf',b'',413)]:
        assert client.post(url+'/attachments',params={'filename':name},content=data).status_code==status
    client.post('/api/auth/logout')
    register(client,'other-evidence@example.test')
    assert client.get('/api/achievements').json()['total']==0
    assert client.get(url).status_code==404
    assert client.patch(url,json={'title':'越权'}).status_code==404
    assert client.delete(url).status_code==404
    assert client.post('/api/achievements',json={'title':'越权','project_id':p['id']}).status_code==404
    assert client.post('/api/achievements',json={'title':'越权','task_ids':[t['id']]}).status_code==404
    assert client.get(url+'/attachments/'+eid).status_code==404
    assert client.delete(url+'/attachments/'+eid).status_code==404
    assert client.post(url+'/attachments',params={'filename':'proof.png'},content=content('png')).status_code==404
    client.post('/api/auth/logout')
    assert client.get(url+'/attachments/'+eid).status_code==401

def test_delete_achievement_removes_file(client):
    register(client);a=create(client)
    url='/api/achievements/'+a['id']
    assert client.post(url+'/attachments',params={'filename':'test.png'},content=content('png')).status_code==201
    assert client.delete(url).status_code==204
    assert list(get_settings().upload_root.rglob('*'))==[] or not any(p.is_file() for p in get_settings().upload_root.rglob('*'))
