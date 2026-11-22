import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.main import app
from app.core.database import engine
from app.core.permissions import get_db
from app.core.security import _attempts


@pytest.fixture
def db():
    # Real PostgreSQL, outer transaction survives endpoint commits via savepoints.
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode='create_savepoint') as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(db):
    def override():
        yield db
    app.dependency_overrides[get_db] = override
    _attempts.clear()
    with TestClient(app, headers={'Origin': 'http://localhost:3000', 'X-LoopMate-Request': '1'}) as c:
        yield c
    app.dependency_overrides.clear()


def register(client, email='person@example.test'):
    response = client.post('/api/auth/register', json={'email': email, 'password': 'Test-password-2026!', 'display_name': '测试用户'})
    assert response.status_code == 201, response.text
    return response.json()
