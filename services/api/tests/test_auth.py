from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func
from app.models.auth import Account, AuthSession
from app.models.identity import Workspace, WorkspaceMember, Profile
from uuid import UUID
from app.core.security import token_hash
from conftest import register


def test_registration_private_workspace_and_hash(client, db):
    user = register(client)
    account = db.get(Account, UUID(user['id']))
    assert account.password_hash.startswith('scrypt$')
    assert 'Test-password' not in account.password_hash
    assert db.scalar(select(func.count()).select_from(Workspace).where(Workspace.owner_id == UUID(user['id']))) == 1
    assert db.get(WorkspaceMember, (UUID(user['workspace']['id']), UUID(user['id']))).role == 'owner'
    assert client.get('/api/auth/me').json()['id'] == user['id']
    response = client.post('/api/auth/register', json={'email': 'PERSON@example.test', 'password': 'Test-password-2026!', 'display_name': '重复'})
    assert response.status_code == 409
    assert db.scalar(select(func.count()).select_from(Account).where(Account.email == 'person@example.test')) == 1


def test_login_logout_revokes_cookie(client, db):
    register(client)
    token = client.cookies.get('loopmate_session')
    assert db.get(AuthSession, token_hash(token)).token_hash != token
    assert client.post('/api/auth/logout').status_code == 204
    assert client.get('/api/auth/me').status_code == 401
    client.cookies.set('loopmate_session', token)
    assert client.get('/api/auth/me').status_code == 401
    client.cookies.clear()
    body = {'email': 'person@example.test', 'password': 'wrong-password'}
    assert client.post('/api/auth/login', json=body).status_code == 401
    body['password'] = 'Test-password-2026!'
    response = client.post('/api/auth/login', json=body)
    assert response.status_code == 200
    cookie = response.headers['set-cookie'].lower()
    assert 'httponly' in cookie and 'samesite=lax' in cookie and 'max-age=604800' in cookie
    assert client.get('/api/auth/me').status_code == 200


def test_csrf_and_expiration(client, db):
    register(client)
    assert client.post('/api/auth/logout', headers={'Origin': 'https://evil.example'}).status_code == 403
    assert client.post('/api/auth/logout', headers={'X-LoopMate-Request': ''}).status_code == 403
    session = db.get(AuthSession, token_hash(client.cookies.get('loopmate_session')))
    session.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    assert client.get('/api/auth/me').status_code == 401


def test_registration_validation(client):
    assert client.post('/api/auth/register', json={'email': 'bad', 'password': 'tiny', 'display_name': ''}).status_code == 422
