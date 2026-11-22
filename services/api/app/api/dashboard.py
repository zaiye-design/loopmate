from datetime import datetime, timedelta, time, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import APIRouter, Query
from sqlalchemy import select, func
from app.core.permissions import Db, Current
from app.models.work import Task, Project, Achievement
from app.services.work import view, project_view

router = APIRouter(prefix='/api', tags=['dashboard'])


@router.get('/dashboard')
def dashboard(db: Db, current: Current):
    try:
        zone = ZoneInfo(current.profile.timezone)
    except ZoneInfoNotFoundError:
        zone = timezone.utc
    now = datetime.now(timezone.utc)
    today = now.astimezone(zone).date()
    start = datetime.combine(today, time.min, zone)
    end = start + timedelta(days=1)
    open_task = Task.status.not_in(['done', 'cancelled'])
    categories = {
        'today': [open_task, Task.due_at >= start, Task.due_at < end],
        'in_progress': [Task.status == 'in_progress'],
        'overdue': [open_task, Task.due_at < now],
        'upcoming': [open_task, Task.due_at >= now, Task.due_at < now + timedelta(days=7)],
        'recently_completed': [Task.status == 'done'],
    }
    result = {'date': today.isoformat(), 'timezone': current.profile.timezone, 'counts': {}}
    for key, filters in categories.items():
        filters = [Task.workspace_id == current.workspace_id, *filters]
        result['counts'][key] = db.scalar(select(func.count()).select_from(Task).where(*filters))
        order = Task.completed_at.desc() if key == 'recently_completed' else Task.due_at.asc().nulls_last()
        result[key] = [view(row) for row in db.scalars(select(Task).where(*filters).order_by(order, Task.id).limit(6))]
    active = [Project.workspace_id == current.workspace_id, Project.status == 'active']
    result['counts']['active_projects'] = db.scalar(select(func.count()).select_from(Project).where(*active))
    result['active_projects'] = [project_view(db, row) for row in db.scalars(select(Project).where(*active).order_by(Project.updated_at.desc(), Project.id).limit(6))]
    achievements = [Achievement.workspace_id == current.workspace_id, Achievement.status == 'confirmed']
    result['counts']['achievements'] = db.scalar(select(func.count()).select_from(Achievement).where(*achievements))
    result['achievements'] = [view(row) for row in db.scalars(select(Achievement).where(*achievements).order_by(Achievement.confirmed_at.desc().nulls_last(), Achievement.created_at.desc()).limit(6))]
    return result
