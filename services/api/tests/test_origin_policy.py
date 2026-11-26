import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pydantic_settings import SettingsError

from app.core.config import Settings, get_settings
from app.main import create_app


@pytest.fixture
def start_app(monkeypatch):
    def start(origins):
        monkeypatch.setenv('CORS_ORIGINS', json.dumps(origins))
        get_settings.cache_clear()
        app = create_app()

        @app.api_route('/probe', methods=['HEAD', 'POST', 'PUT', 'PATCH', 'DELETE'])
        def probe():
            return {'ok': True}

        return app

    yield start
    get_settings.cache_clear()


@pytest.fixture
def allowed_origins(monkeypatch):
    monkeypatch.delenv('CORS_ORIGINS', raising=False)
    defaults = Settings(_env_file=None, postgres_db='test', postgres_user='test',
                        postgres_password='unused').cors_origins
    return [*defaults, 'http://localhost:3001', 'http://[::1]:3000', 'http://192.168.1.20:3000']


def test_allowed_origins_and_preflight(start_app, allowed_origins):
    app = start_app(allowed_origins)
    for origin in allowed_origins:
        with TestClient(app, base_url=origin) as client:
            headers = {'Origin': str(client.base_url).rstrip('/')}
            assert client.get('/health').status_code == client.head('/probe').status_code == 200
            preflight = client.options('/probe', headers={
                **headers, 'Access-Control-Request-Method': 'PUT',
                'Access-Control-Request-Headers': 'Content-Type, X-LoopMate-Request',
            })
            assert preflight.status_code == 200
            assert 'PUT' in preflight.headers['access-control-allow-methods'].split(', ')
            assert 'x-loopmate-request' in preflight.headers['access-control-allow-headers'].lower()
            for method in ('POST', 'PUT', 'PATCH', 'DELETE'):
                response = client.request(method, '/probe', headers={**headers, 'X-LoopMate-Request': '1'})
                assert response.status_code == 200
                assert response.headers['access-control-allow-origin'] == origin
                assert response.headers['access-control-allow-credentials'] == 'true'
            assert preflight.headers['access-control-allow-origin'] == origin


def test_rejected_writes_and_preflight(start_app, allowed_origins):
    with TestClient(start_app(allowed_origins), base_url=allowed_origins[0]) as client:
        origin = str(client.base_url).rstrip('/')
        marker = ('X-LoopMate-Request', '1')
        for headers in (
            [marker], [('Origin', 'null'), marker], [('Origin', 'https://unlisted.example'), marker],
            [('Origin', origin)], [('Origin', origin), ('X-LoopMate-Request', '0')],
            [('Origin', origin), ('Origin', origin), marker], [('Origin', origin), marker, marker],
        ):
            for method in ('POST', 'PUT', 'PATCH', 'DELETE'):
                assert client.request(method, '/probe', headers=headers).status_code == 403
        headers = {'Origin': 'https://unlisted.example', 'Access-Control-Request-Method': 'POST'}
        response = client.options('/probe', headers=headers)
        assert response.status_code == 400
        assert 'access-control-allow-origin' not in response.headers


def test_changed_allowlist_controls_both_checks(start_app, allowed_origins):
    first, second = allowed_origins[:2]
    for allowed, excluded in ((first, second), (second, first)):
        with TestClient(start_app([allowed]), base_url=allowed) as client:
            for origin in (allowed, excluded):
                response = client.post('/probe', headers={'Origin': origin, 'X-LoopMate-Request': '1'})
                assert response.status_code == (200 if origin == allowed else 403)
                assert response.headers.get('access-control-allow-origin') == (allowed if origin == allowed else None)


@pytest.mark.parametrize('value', ['not JSON', '"https://example.com"', '["*"]', '["null"]',
                                   '["https://*.example.com"]', '["https://example.com/path"]'])
def test_invalid_allowlist_fails_at_startup(monkeypatch, value):
    monkeypatch.setenv('CORS_ORIGINS', value)
    with pytest.raises((ValidationError, SettingsError), match='(?i)cors_origins'):
        Settings()
