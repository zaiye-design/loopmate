from hashlib import sha256
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.permissions import Current, Db
from app.models import ExtractionBatch, SourceItem, Task, Workspace
from app.core.config import get_settings
from app.models.inbox import InboxCandidate
from app.models.work import AuditLog, utcnow
from app.schemas.work import Input
from app.services import extraction
from app.services.work import record_change, view

router = APIRouter(prefix='/api/inbox', tags=['inbox'])


class Capture(BaseModel):
    raw_text: str = Field(min_length=1, max_length=16000)


class Decision(Input):
    state: Literal['accepted', 'rejected']
    text: str = Field(min_length=1, max_length=200)


def sources(current):
    return select(SourceItem).where(SourceItem.workspace_id == current.workspace_id, SourceItem.source_type == 'text')


def source(db, current, sid, lock=False, *, for_review=False):
    query = sources(current).where(SourceItem.id == sid)
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise HTTPException(404, '原文不存在或无权访问')
    if for_review and (row.source_protocol == 2 or db.scalar(select(ExtractionBatch.id).where(ExtractionBatch.source_id == sid).limit(1))):
        raise HTTPException(409, 'protocol_mismatch')
    return row


def log(db, current, sid, action, details=None):
    db.add(AuditLog(workspace_id=current.workspace_id, actor_id=current.profile.id, target_type='source_items',
                    target_id=sid, action=action, after_json=details))


@router.get('')
def list_sources(db: Db, current: Current, offset: int = Query(0, ge=0)):
    rows = db.scalars(sources(current).order_by(SourceItem.created_at.desc(), SourceItem.id).offset(offset).limit(25))
    return [{'id': row.id, 'title': row.title, 'processing_status': row.processing_status} for row in rows]


@router.post('', status_code=201)
def capture(body: Capture, db: Db, current: Current):
    raw = body.raw_text
    if not raw.strip():
        raise HTTPException(422, '请输入工作原文')
    if '\x00' in raw:
        raise HTTPException(422, '原文包含无效字符')
    digest = sha256(raw.encode()).hexdigest()
    # Serialize duplicate detection within this workspace, including the first import.
    db.execute(select(Workspace.id).where(Workspace.id == current.workspace_id).with_for_update())
    existing = db.scalar(sources(current).where(SourceItem.content_hash == digest).limit(1))
    if existing:
        return {'id': existing.id, 'duplicate': True}
    row = SourceItem(id=uuid4(), workspace_id=current.workspace_id, created_by=current.profile.id,
                     title=raw.strip().splitlines()[0][:80], source_type='text', processing_status='pending',
                     content_hash=digest, raw_text=raw, created_at=utcnow())
    db.add(row)
    log(db, current, row.id, 'capture')
    db.commit()
    return {'id': row.id, 'duplicate': False}


@router.get('/{sid}')
def detail(sid: UUID, db: Db, current: Current):
    row = source(db, current, sid)
    candidates = db.scalars(select(InboxCandidate).where(InboxCandidate.source_id == sid).order_by(InboxCandidate.position))
    return {'id': sid, 'raw_text': row.raw_text, 'processing_status': row.processing_status,
            'items': [view(item) for item in candidates]}


@router.post('/{sid}/extract')
def run_extraction(sid: UUID, db: Db, current: Current):
    row = source(db, current, sid, lock=True, for_review=True)
    if row.processing_status == 'completed':
        return detail(sid, db, current)
    try:
        suggestions = extraction.extract(row.raw_text)
    except HTTPException as exc:
        row.processing_status = 'failed'
        log(db, current, sid, 'extraction_failed', {'status': exc.status_code})
        db.commit()
        raise
    for index, suggestion in enumerate(suggestions):
        db.add(InboxCandidate(source_id=sid, position=index, kind=suggestion.kind, suggestion=suggestion.text,
                              quote=suggestion.quote))
    row.processing_status = 'completed'
    log(db, current, sid, 'extracted', {'count': len(suggestions), 'model': get_settings().ai_model})
    db.commit()
    return detail(sid, db, current)


@router.post('/{sid}/items/{cid}/review')
def review(sid: UUID, cid: UUID, body: Decision, db: Db, current: Current):
    source(db, current, sid, for_review=True)
    row = db.scalar(select(InboxCandidate).where(InboxCandidate.source_id == sid, InboxCandidate.id == cid).with_for_update())
    if row is None:
        raise HTTPException(404, '建议不存在')
    if row.state != 'pending':
        if row.state == body.state and row.reviewed_text == body.text:
            return view(row)
        raise HTTPException(409, '此建议已经审核')
    row.state = body.state
    row.reviewed_text = body.text
    if row.kind == 'task' and body.state == 'accepted':
        task = Task(workspace_id=current.workspace_id, created_by=current.profile.id, title=body.text)
        db.add(task)
        db.flush()
        record_change(db, current, task, 'create')
        row.task_id = task.id
    log(db, current, sid, 'review_' + body.state, {'candidate_id': str(cid), 'text': body.text,
                                                  'task_id': str(row.task_id) if row.task_id else None})
    db.commit()
    return view(row)
