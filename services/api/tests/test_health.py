from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError
from app.main import app
from app.core.database import engine

client = TestClient(app)
def test_liveness():
    assert client.get('/health').json() == {'status':'ok','service':'api'}
def test_real_database():
    assert client.get('/health/db').status_code == 200
    assert {'profiles','workspaces','workspace_members','source_items'} <= set(inspect(engine).get_table_names())
def test_database_error_is_sanitized(monkeypatch):
    def fail():
        raise OperationalError('SELECT 1', {}, Exception('secret-should-not-leak'))
    monkeypatch.setattr(engine, 'connect', fail)
    response = client.get('/health/db')
    assert response.status_code == 503
    assert 'secret-should-not-leak' not in response.text
    assert response.json()['status'] == 'error'
def test_cors():
    response = client.get('/health', headers={'Origin':'http://localhost:3000'})
    assert response.headers['access-control-allow-origin'] == 'http://localhost:3000'
    response = client.get('/health', headers={'Origin':'https://untrusted.example'})
    assert 'access-control-allow-origin' not in response.headers

def test_schema_contract():
    schema = inspect(engine)
    assert {c['name'] for c in schema.get_columns('profiles')} == {'id','display_name','avatar_url','timezone','created_at','updated_at'}
    assert set(schema.get_pk_constraint('workspace_members')['constrained_columns']) == {'workspace_id','user_id'}
    source = {c['name']:c for c in schema.get_columns('source_items')}
    assert source['raw_text']['nullable']
    assert not source['workspace_id']['nullable']
    assert source['created_at']['type'].timezone
    assert len(schema.get_foreign_keys('source_items')) == 2
