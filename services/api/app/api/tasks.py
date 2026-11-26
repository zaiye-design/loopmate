from uuid import UUID
from fastapi import APIRouter, Query, HTTPException
from sqlalchemy import select, func, or_
from sqlalchemy.exc import IntegrityError
from app.core.permissions import Db, Current
from app.models.work import Task, TaskEvent, utcnow
from app.models import GapReport, InboxCandidate, SourceItem
from app.schemas.work import TaskInput, TaskUpdate, TaskStatus, Priority
from app.services.work import owned, view, validate_update, validate_project, record_change

router = APIRouter(prefix='/api/tasks', tags=['tasks'])


@router.get('')
def tasks(db: Db, current: Current, status: TaskStatus | None = None, priority: Priority | None = None,
          project_id: UUID | None = None, q: str = Query('', max_length=200),
          offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    filters = [Task.workspace_id == current.workspace_id]
    if status:
        filters.append(Task.status == status)
    if priority:
        filters.append(Task.priority == priority)
    if project_id:
        filters.append(Task.project_id == project_id)
    if q.strip():
        term = '%' + q.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        filters.append(or_(Task.title.ilike(term, escape='\\'), Task.description.ilike(term, escape='\\')))
    total = db.scalar(select(func.count()).select_from(Task).where(*filters))
    rows = db.scalars(select(Task).where(*filters).order_by(Task.created_at.desc(), Task.id).offset(offset).limit(limit))
    return {'items': [view(row) for row in rows], 'total': total}


@router.post('', status_code=201)
def create_task(body: TaskInput, db: Db, current: Current):
    validate_project(db, body.project_id, current)
    row = Task(**body.model_dump(), workspace_id=current.workspace_id, created_by=current.profile.id,
               completed_at=utcnow() if body.status == 'done' else None)
    db.add(row)
    db.flush()
    record_change(db, current, row, 'create')
    db.commit()
    return view(row)


@router.get('/{task_id}')
def get_task(task_id: UUID, db: Db, current: Current):
    result = view(owned(db, Task, task_id, current.workspace_id))
    candidate = db.scalar(select(InboxCandidate).join(SourceItem).where(
        InboxCandidate.task_id == task_id, SourceItem.workspace_id == current.workspace_id))
    result['source'] = {'id': candidate.source_id, 'quote': candidate.quote} if candidate else None
    if candidate is None:
        result['source'] = db.scalar(select(TaskEvent.new_value['inbox_source']).where(
            TaskEvent.task_id == task_id, TaskEvent.workspace_id == current.workspace_id,
            TaskEvent.event_type == 'create', TaskEvent.new_value.has_key('inbox_source')))
    return result


@router.get('/{task_id}/events')
def task_events(task_id: UUID, db: Db, current: Current):
    owned(db, Task, task_id, current.workspace_id)
    return [view(row) for row in db.scalars(select(TaskEvent).where(TaskEvent.task_id == task_id, TaskEvent.workspace_id == current.workspace_id).order_by(TaskEvent.created_at.desc()).limit(50))]


@router.patch('/{task_id}')
def edit_task(task_id: UUID, body: TaskUpdate, db: Db, current: Current):
    row = owned(db, Task, task_id, current.workspace_id)
    before = view(row)
    data = validate_update(TaskInput, row, body)
    validate_project(db, data.project_id, current, row.project_id)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    row.completed_at = (row.completed_at or utcnow()) if row.status == 'done' else None
    db.flush()
    record_change(db, current, row, 'update', before)
    db.commit()
    return view(row)


@router.delete('/{task_id}', status_code=204)
def delete_task(task_id: UUID, db: Db, current: Current):
    row = owned(db, Task, task_id, current.workspace_id)
    # Growth publishes a new task and its report reference in the same transaction.
    reference = [{'task_id': str(task_id)}]
    referenced = select(GapReport.id).where(
        GapReport.workspace_id == current.workspace_id,
        or_(GapReport.results.contains({'requirements': reference}), GapReport.results.contains(reference)),
    ).exists()
    if db.scalar(select(referenced)):
        raise HTTPException(409, '该任务已关联成长报告，不能删除。可以将任务状态改为已取消，以保留历史记录。')
    record_change(db, current, row, 'delete', view(row))
    db.delete(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '任务仍关联子任务或成果，请先处理关联记录')
