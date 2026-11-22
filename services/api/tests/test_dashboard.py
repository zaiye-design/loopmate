from datetime import datetime, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo
from app.models.work import Achievement
from conftest import register
from test_work import create_task, create_project


def test_dashboard_reads_real_rows_and_isolates(client, db):
    user = register(client)
    initial = client.get('/api/dashboard').json()
    assert all(value == 0 for value in initial['counts'].values())
    now = datetime.now(timezone.utc)
    today = now.astimezone(ZoneInfo('Asia/Shanghai')).replace(hour=23, minute=59, second=0)
    project = create_project(client)
    create_task(client, title='今日待办', due_at=today.isoformat(), project_id=project['id'])
    create_task(client, title='逾期', due_at=(now - timedelta(days=2)).isoformat())
    create_task(client, title='即将到期', due_at=(now + timedelta(days=2)).isoformat(), status='in_progress')
    create_task(client, title='已完成', status='done', project_id=project['id'])
    create_task(client, title='已取消不计入逾期', status='cancelled', due_at=(now - timedelta(days=3)).isoformat())
    db.add(Achievement(workspace_id=UUID(user['workspace']['id']), title='有记录的成果', status='confirmed', confirmed_by=UUID(user['id']), confirmed_at=now))
    db.add(Achievement(workspace_id=UUID(user['workspace']['id']), title='未确认草稿', status='draft'))
    db.commit()
    data = client.get('/api/dashboard').json()
    assert data['counts'] == {'today': 1, 'in_progress': 1, 'overdue': 1, 'upcoming': 2, 'recently_completed': 1, 'active_projects': 1, 'achievements': 1}
    assert data['active_projects'][0]['progress'] == 50
    assert data['achievements'][0]['title'] == '有记录的成果'
    assert client.get('/api/achievements').json()['total'] == 2
    client.post('/api/auth/logout')
    register(client, 'isolated@example.test')
    assert all(value == 0 for value in client.get('/api/dashboard').json()['counts'].values())
    assert client.get('/api/achievements').json()['total'] == 0


def test_dashboard_requires_identity(client):
    assert client.get('/api/dashboard').status_code == 401
    assert client.get('/api/achievements').status_code == 401
