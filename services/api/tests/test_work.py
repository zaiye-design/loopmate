from datetime import datetime, timezone
from uuid import UUID, uuid4
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.models.work import Project, Task, AuditLog
from conftest import register


def create_project(client, **fields):
    response = client.post('/api/projects', json={'name': '入职计划', 'status': 'active', **fields})
    assert response.status_code == 201, response.text
    return response.json()


def create_task(client, **fields):
    response = client.post('/api/tasks', json={'title': '完成调研', **fields})
    assert response.status_code == 201, response.text
    return response.json()


def test_project_crud_and_dates(client):
    register(client)
    project = create_project(client, start_date='2026-11-01', due_date='2026-12-01', priority='high')
    url = '/api/projects/' + project['id']
    assert client.get('/api/projects').json()['total'] == 1
    assert client.get(url).json()['name'] == '入职计划'
    assert client.patch(url, json={'name': '试用期计划'}).json()['name'] == '试用期计划'
    assert client.patch(url, json={'due_date': '2026-10-01'}).status_code == 422
    assert client.patch(url, json={'name': None}).status_code == 422
    archived = client.delete(url).json()
    assert archived['status'] == 'archived' and archived['archived_at']
    assert client.get(url).status_code == 200
    assert client.post('/api/tasks', json={'title': '不能新增', 'project_id': project['id']}).status_code == 409
    assert client.patch(url, json={'status': 'active'}).json()['archived_at'] is None


def test_task_crud_progress_events_filters(client, db):
    register(client)
    project = create_project(client)
    task = create_task(client, project_id=project['id'], priority='urgent', due_at='2026-12-01T08:00:00+08:00')
    url = '/api/tasks/' + task['id']
    assert client.get(url).json()['project_id'] == project['id']
    assert client.patch(url, json={'status': 'done'}).json()['completed_at']
    assert client.get('/api/projects/' + project['id']).json()['progress'] == 100
    assert client.get('/api/tasks', params={'q': '调研', 'priority': 'urgent', 'status': 'done', 'project_id': project['id']}).json()['total'] == 1
    assert client.get('/api/tasks', params={'q': '%'}).json()['total'] == 0
    assert len(client.get(url + '/events').json()) == 2
    assert client.patch(url, json={'status': 'waiting'}).json()['completed_at'] is None
    assert client.get('/api/projects/' + project['id']).json()['progress'] == 0
    assert client.patch(url, json={'due_at': '2026-11-01T08:00:00'}).status_code == 422
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
    assert db.scalar(select(AuditLog).where(AuditLog.action == 'delete')) is not None


def test_cross_user_isolation_and_database_constraint(client, db):
    first = register(client)
    project = create_project(client)
    task = create_task(client, project_id=project['id'])
    client.post('/api/auth/logout')
    second = register(client, 'second@example.test')
    for kind, entity in [('projects', project), ('tasks', task)]:
        assert client.get('/api/' + kind).json()['total'] == 0
        url = '/api/' + kind + '/' + entity['id']
        assert client.get(url).status_code == 404
        assert client.patch(url, json={'status': 'active' if kind == 'projects' else 'done'}).status_code == 404
        assert client.delete(url).status_code == 404
    assert client.post('/api/tasks', json={'title': '越权关联', 'project_id': project['id']}).status_code == 404
    assert client.post('/api/projects', json={'name': '伪造空间', 'workspace_id': first['workspace']['id']}).status_code == 422
    # The database itself also rejects a cross-workspace foreign key.
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.add(Task(id=uuid4(), title='forbidden', project_id=UUID(project['id']), workspace_id=UUID(second['workspace']['id']), created_by=UUID(second['id'])))
            db.flush()


def test_unauthenticated_business_denied(client):
    for path in ['/api/projects', '/api/tasks']:
        assert client.get(path).status_code == 401
    assert client.post('/api/projects', json={'name': '未授权'}).status_code == 401
