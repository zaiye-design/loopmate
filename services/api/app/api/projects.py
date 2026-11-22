from uuid import UUID
from fastapi import APIRouter, Query
from sqlalchemy import select, func
from app.core.permissions import Db, Current
from app.models.work import Project, utcnow
from app.schemas.work import ProjectInput, ProjectUpdate, ProjectStatus, Priority
from app.services.work import owned, project_view, view, validate_update, record_change

router = APIRouter(prefix='/api/projects', tags=['projects'])


@router.get('')
def projects(db: Db, current: Current, status: ProjectStatus | None = None, priority: Priority | None = None,
             offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    filters = [Project.workspace_id == current.workspace_id]
    if status:
        filters.append(Project.status == status)
    if priority:
        filters.append(Project.priority == priority)
    total = db.scalar(select(func.count()).select_from(Project).where(*filters))
    rows = db.scalars(select(Project).where(*filters).order_by(Project.created_at.desc(), Project.id).offset(offset).limit(limit))
    return {'items': [project_view(db, row) for row in rows], 'total': total}


@router.post('', status_code=201)
def create_project(body: ProjectInput, db: Db, current: Current):
    row = Project(**body.model_dump(), workspace_id=current.workspace_id, created_by=current.profile.id,
                  archived_at=utcnow() if body.status == 'archived' else None)
    db.add(row)
    db.flush()
    record_change(db, current, row, 'create')
    db.commit()
    return project_view(db, row)


@router.get('/{project_id}')
def get_project(project_id: UUID, db: Db, current: Current):
    return project_view(db, owned(db, Project, project_id, current.workspace_id))


@router.patch('/{project_id}')
def edit_project(project_id: UUID, body: ProjectUpdate, db: Db, current: Current):
    row = owned(db, Project, project_id, current.workspace_id)
    before = view(row)
    data = validate_update(ProjectInput, row, body)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    row.archived_at = (row.archived_at or utcnow()) if row.status == 'archived' else None
    db.flush()
    record_change(db, current, row, 'update', before)
    db.commit()
    return project_view(db, row)


@router.delete('/{project_id}')
def archive_project(project_id: UUID, db: Db, current: Current):
    row = owned(db, Project, project_id, current.workspace_id)
    before = view(row)
    row.status, row.archived_at = 'archived', row.archived_at or utcnow()
    db.flush()
    record_change(db, current, row, 'archive', before)
    db.commit()
    return project_view(db, row)
