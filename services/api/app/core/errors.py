import logging
from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
logger = logging.getLogger(__name__)
async def database_error(request: Request, exc: SQLAlchemyError):
    logger.warning('Database unavailable (%s)', type(exc).__name__)
    return JSONResponse(status_code=503, content={'status':'error','service':'database','message':'Database unavailable'})
async def internal_error(request: Request, exc: Exception):
    logger.error('Unhandled error (%s)', type(exc).__name__)
    return JSONResponse(status_code=500, content={'status':'error','message':'Internal server error'})
