from uuid import UUID

import httpx
from pydantic import SecretStr
from sqlalchemy import select

from app.models import AuditLog
from app.services.extraction import get_settings
from conftest import register


RAW = '  为客户准备周报。周五前提交，不要包含个人信息。  '


def configure(monkeypatch, items):
    monkeypatch.setattr(get_settings(), 'ai_model', 'test-model')
    monkeypatch.setattr(get_settings(), 'ai_api_key', SecretStr('fixture-only'))

    def respond(url, **kwargs):
        import json
        assert kwargs['json']['messages'][-1]['content'] == RAW
        return httpx.Response(200, request=httpx.Request('POST', url),
                              json={'choices': [{'message': {'content': json.dumps({'items': items})}}]})
    monkeypatch.setattr('app.services.extraction.httpx.post', respond)


def capture(client):
    result = client.post('/api/inbox', json={'raw_text': RAW})
    assert result.status_code == 201
    return '/api/inbox/' + result.json()['id']


def test_capture_extract_review_and_trace(client, db, monkeypatch):
    register(client)
    path = capture(client)
    assert client.post('/api/inbox', json={'raw_text': RAW}).json()['duplicate']
    assert client.get(path).json()['raw_text'] == RAW
    configure(monkeypatch, [
        {'kind': kind, 'text': text, 'quote': text}
        for kind, text in [('task', '准备周报'), ('date', '周五前'), ('constraint', '不要包含个人信息')]
    ])
    items = client.post(path + '/extract').json()['items']
    assert client.post(path + '/extract').json()['items'] == items
    assert client.get('/api/tasks').json()['total'] == 0
    for item in items:
        url = path + '/items/' + item['id'] + '/review'
        body = {'text': '准备客户周报' if item['kind'] == 'task' else item['suggestion'],
                'state': 'rejected' if item['kind'] == 'constraint' else 'accepted'}
        response = client.post(url, json=body)
        assert response.status_code == 200
        assert client.post(url, json=body).json() == response.json()
        assert client.post(url, json={**body, 'text': '其他修改'}).status_code == 409
    tasks = client.get('/api/tasks').json()
    assert tasks['total'] == 1
    task = client.get('/api/tasks/' + tasks['items'][0]['id']).json()
    assert task['title'] == '准备客户周报'
    assert task['source'] == {'id': path.split('/')[-1], 'quote': '准备周报'}
    actions = db.scalars(select(AuditLog.action).where(AuditLog.target_id == UUID(task['source']['id']))).all()
    assert sorted(actions) == sorted(['capture', 'extracted', 'review_accepted', 'review_accepted', 'review_rejected'])


def test_invalid_evidence_retry_and_reject_task(client, monkeypatch):
    register(client)
    path = capture(client)
    configure(monkeypatch, [{'kind': 'task', 'text': '周报', 'quote': '不存在的引文'}])
    assert client.post(path + '/extract').status_code == 502
    assert client.get(path).json() == {'id': path.split('/')[-1], 'raw_text': RAW, 'processing_status': 'failed', 'items': []}
    configure(monkeypatch, [{'kind': 'task', 'text': '周报', 'quote': '准备周报'}])
    item = client.post(path + '/extract').json()['items'][0]
    assert client.post(path + '/items/' + item['id'] + '/review', json={'state':'rejected', 'text':'周报'}).status_code == 200
    assert client.get('/api/tasks').json()['total'] == 0


def test_inbox_isolation_and_unconfigured_model(client, monkeypatch):
    assert client.get('/api/inbox').status_code == 401
    register(client)
    assert client.post('/api/inbox', json={'raw_text':'  '}).status_code == 422
    path = capture(client)
    monkeypatch.setattr(get_settings(), 'ai_api_key', None)
    assert client.post(path + '/extract').status_code == 503
    client.post('/api/auth/logout')
    register(client, 'second@example.test')
    assert client.get('/api/inbox').json() == []
    assert client.get(path).status_code == 404
    assert client.post(path + '/extract').status_code == 404
    assert client.post(path + '/items/' + path.split('/')[-1] + '/review',
                       json={'state':'accepted','text':'周报'}).status_code == 404
