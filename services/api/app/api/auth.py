from datetime import datetime, timedelta, timezone
from uuid import uuid4
import secrets
from fastapi import APIRouter, Depends, HTTPException, Response, Request
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError
from app.core.config import get_settings
from app.core.permissions import Db, Current
from app.core.security import COOKIE_NAME, SESSION_SECONDS, hash_password, verify_password, token_hash, limit_auth
from app.models.auth import Account, AuthSession
from app.models.identity import Profile, Workspace, WorkspaceMember
from app.schemas.auth import Credentials, Register

router = APIRouter(prefix='/api/auth', tags=['auth'])
# Equal-cost verification for an unknown email prevents a fast account-existence oracle.
_dummy_hash = hash_password(secrets.token_urlsafe(32))


def user_view(db, profile, workspace_id):
    workspace = db.get(Workspace, workspace_id)
    return {'id': profile.id, 'display_name': profile.display_name, 'timezone': profile.timezone,
            'email': db.get(Account, profile.id).email,
            'workspace': {'id': workspace.id, 'name': workspace.name}}


def issue_session(db, response, request, user_id, workspace_id):
    old = request.cookies.get(COOKIE_NAME)
    if old:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == token_hash(old)))
    now = datetime.now(timezone.utc)
    db.execute(delete(AuthSession).where(AuthSession.expires_at < now))
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(token_hash=token_hash(token), user_id=user_id, workspace_id=workspace_id,
                       expires_at=now + timedelta(seconds=SESSION_SECONDS)))
    response.set_cookie(COOKIE_NAME, token, httponly=True, secure=get_settings().cookie_secure,
                        samesite='lax', max_age=SESSION_SECONDS, path='/')


@router.post('/register', status_code=201, dependencies=[Depends(limit_auth)])
def register(body: Register, response: Response, request: Request, db: Db):
    now = datetime.now(timezone.utc)
    profile = Profile(id=uuid4(), display_name=body.display_name, timezone='Asia/Shanghai', created_at=now, updated_at=now)
    db.add(profile)
    db.flush()
    db.add(Account(user_id=profile.id, email=body.email, password_hash=hash_password(body.password)))
    workspace = Workspace(id=uuid4(), name=f'{body.display_name}的工作空间', owner_id=profile.id, created_at=now, updated_at=now)
    db.add(workspace)
    try:
        db.flush()
        db.add(WorkspaceMember(workspace_id=workspace.id, user_id=profile.id, role='owner', joined_at=now))
        issue_session(db, response, request, profile.id, workspace.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '该邮箱已注册，请登录')
    return user_view(db, profile, workspace.id)


@router.post('/login', dependencies=[Depends(limit_auth)])
def login(body: Credentials, response: Response, request: Request, db: Db):
    account = db.scalar(select(Account).where(Account.email == body.email))
    valid = verify_password(body.password, account.password_hash if account else _dummy_hash)
    if not account or not valid:
        raise HTTPException(401, '邮箱或密码不正确')
    workspace = db.scalar(select(Workspace).where(Workspace.owner_id == account.user_id).order_by(Workspace.created_at))
    if not workspace or not db.get(WorkspaceMember, (workspace.id, account.user_id)):
        raise HTTPException(403, '工作空间不可用')
    issue_session(db, response, request, account.user_id, workspace.id)
    db.commit()
    return user_view(db, db.get(Profile, account.user_id), workspace.id)


@router.get('/me')
def me(db: Db, current: Current):
    return user_view(db, current.profile, current.workspace_id)


@router.post('/logout', status_code=204)
def logout(response: Response, db: Db, current: Current):
    db.delete(current.session)
    db.commit()
    response.delete_cookie(COOKIE_NAME, path='/', httponly=True, secure=get_settings().cookie_secure, samesite='lax')
