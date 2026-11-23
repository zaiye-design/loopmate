from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError
from sqlalchemy import select, inspect, func
from app.models.work import Project, Task, AuditLog, TaskEvent


def view(record):
    return jsonable_encoder({c.key: getattr(record, c.key) for c in inspect(type(record)).columns})


def owned(db, model, record_id, workspace_id):
    row = db.scalar(select(model).where(model.id == record_id, model.workspace_id == workspace_id))
    if row is None:
        raise HTTPException(404, '记录不存在或无权访问')
    return row


def project_view(db, project):
    total, done = db.execute(select(func.count(), func.count().filter(Task.status == 'done')).where(Task.workspace_id == project.workspace_id, Task.project_id == project.id, Task.status != 'cancelled')).one()
    return {**view(project), 'task_count': total, 'completed_count': done, 'progress': round(done * 100 / total) if total else 0}


def validate_update(schema, row, updates):
    data = {name: getattr(row, name) for name in schema.model_fields}
    data.update(updates.model_dump(exclude_unset=True))
    try:
        return schema.model_validate(data)
    except ValidationError as exc:
        raise HTTPException(422, [{'loc': e['loc'], 'msg': e['msg']} for e in exc.errors()])


def validate_project(db, project_id, current, original_id=None):
    if project_id:
        project = owned(db, Project, project_id, current.workspace_id)
        if project.status == 'archived' and project_id != original_id:
            raise HTTPException(409, '已归档项目不能接收新任务')


def record_change(db, current, row, action, before=None, *, after=None):
    if after is None and action != 'delete':
        after = view(row)
    db.add(AuditLog(workspace_id=current.workspace_id, actor_id=current.profile.id, action=action,
                    target_type=row.__tablename__, target_id=row.id, before_json=before, after_json=after))
    if isinstance(row, Task) and action != 'delete':
        db.add(TaskEvent(workspace_id=current.workspace_id, task_id=row.id, actor_id=current.profile.id,
                         event_type=action, old_value=before, new_value=after))
