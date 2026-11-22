from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Annotated
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.core.security import COOKIE_NAME, token_hash
from app.models.auth import AuthSession
from app.models.identity import Profile, WorkspaceMember


def get_db():
    with SessionLocal() as db:
        yield db


Db = Annotated[Session, Depends(get_db)]


@dataclass
class Identity:
    profile: Profile
    session: AuthSession

    @property
    def workspace_id(self):
        return self.session.workspace_id


def get_identity(request: Request, db: Db):
    token = request.cookies.get(COOKIE_NAME)
    session = db.get(AuthSession, token_hash(token)) if token else None
    if not session or session.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(401, '请先登录')
    member = db.get(WorkspaceMember, (session.workspace_id, session.user_id))
    if not member:
        raise HTTPException(403, '无权访问此工作空间')
    return Identity(db.get(Profile, session.user_id), session)


Current = Annotated[Identity, Depends(get_identity)]
