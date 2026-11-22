from fastapi import APIRouter
from sqlalchemy import text
from app.core.database import engine
from app.schemas.health import HealthResponse
router = APIRouter()
@router.get('/health', response_model=HealthResponse)
def health():
    return HealthResponse(status='ok', service='api')
@router.get('/health/db', response_model=HealthResponse)
def database_health():
    with engine.connect() as connection:
        if connection.scalar(text('SELECT 1')) != 1:
            raise RuntimeError('Unexpected database response')
    return HealthResponse(status='ok', service='database')
