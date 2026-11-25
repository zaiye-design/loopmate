from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from app.api.health import router
from app.api.growth import router as growth_router
from app.core.config import get_settings
from app.core.database import engine
from app.core.errors import database_error, internal_error
from app.core.security import check_csrf
from app.api.auth import router as auth_router
from app.api.projects import router as projects_router
from app.api.tasks import router as tasks_router
from app.api.inbox import router as inbox_router
from app.api.inbox_v2 import router as inbox_v2_router
from app.api.dashboard import router as dashboard_router
from app.api.achievements import router as achievements_router
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    engine.dispose()

async def private_responses(request, call_next):
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response

async def validation_error(request, exc):
    return JSONResponse(status_code=422, content={'detail': [{'loc': list(e['loc']), 'msg': e['msg']} for e in exc.errors()]})


def create_app() -> FastAPI:
    app = FastAPI(title='LoopMate API', lifespan=lifespan, dependencies=[Depends(check_csrf)])
    origins = tuple(get_settings().cors_origins)
    app.state.cors_origins = origins
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True,
                       allow_methods=['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE'],
                       allow_headers=['Content-Type', 'X-LoopMate-Request'])
    app.middleware('http')(private_responses)
    app.add_exception_handler(SQLAlchemyError, database_error)
    app.add_exception_handler(Exception, internal_error)
    app.add_exception_handler(RequestValidationError, validation_error)
    for api_router in (router, auth_router, projects_router, tasks_router, inbox_router, inbox_v2_router,
                       dashboard_router, achievements_router, growth_router):
        app.include_router(api_router)
    return app


app = create_app()
