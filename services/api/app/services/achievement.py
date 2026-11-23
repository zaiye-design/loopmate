from sqlalchemy import select, delete
from sqlalchemy.dialects.postgresql import insert
from fastapi import HTTPException
from app.models.work import Achievement, Task, Project, utcnow
from app.models.evidence import AchievementTask, Skill, AchievementSkill, Artifact, AchievementEvidence
from app.services.work import owned, view

def achievement_view(db, row, detail=False):
    tasks=list(db.scalars(select(Task).join(AchievementTask, AchievementTask.task_id==Task.id).where(AchievementTask.achievement_id==row.id, AchievementTask.workspace_id==row.workspace_id)))
    tags=list(db.scalars(select(Skill.name).join(AchievementSkill, AchievementSkill.skill_id==Skill.id).where(AchievementSkill.achievement_id==row.id, AchievementSkill.workspace_id==row.workspace_id).order_by(Skill.name)))
    result={**view(row),'task_ids':[str(t.id) for t in tasks],'tags':tags}
    if detail:
        result['tasks']=[view(t) for t in tasks]
        result['project']=view(db.get(Project,row.project_id)) if row.project_id else None
        result['attachments']=attachments(db,row)
    return result

def attachments(db,row):
    rows=db.execute(select(AchievementEvidence,Artifact).join(Artifact,Artifact.id==AchievementEvidence.artifact_id).where(AchievementEvidence.achievement_id==row.id,AchievementEvidence.workspace_id==row.workspace_id)).all()
    return [{'id':str(e.id),'name':a.title,'size_bytes':a.size_bytes,'media_type':a.media_type,'created_at':a.created_at,'sha256':a.sha256} for e,a in rows]

def apply_input(db, current, row, fields):
    task_ids = fields.pop('task_ids', None)
    tags = fields.pop('tags', None)
    workspace_id = current.workspace_id
    if fields.get('project_id') is not None:
        owned(db, Project, fields['project_id'], workspace_id)
    if task_ids is not None:
        for tid in task_ids:
            owned(db, Task, tid, workspace_id)
        row.task_id = task_ids[0] if task_ids else None
    if fields.get('status') == 'confirmed' and row.status != 'confirmed':
        row.confirmed_by = current.profile.id
        row.confirmed_at = utcnow()
    for key, value in fields.items():
        setattr(row, key, value)
    row.updated_at = utcnow()
    db.flush()

    if task_ids is not None:
        db.execute(delete(AchievementTask).where(
            AchievementTask.achievement_id == row.id, AchievementTask.workspace_id == workspace_id))
        for tid in task_ids:
            db.add(AchievementTask(achievement_id=row.id, task_id=tid, workspace_id=workspace_id))
    if tags is not None:
        db.execute(delete(AchievementSkill).where(
            AchievementSkill.achievement_id == row.id, AchievementSkill.workspace_id == workspace_id))
        for name in tags:
            db.execute(insert(Skill).values(workspace_id=workspace_id, name=name)
                       .on_conflict_do_nothing(index_elements=['workspace_id', 'name']))
            skill_id = db.scalar(select(Skill.id).where(Skill.workspace_id == workspace_id, Skill.name == name))
            db.add(AchievementSkill(achievement_id=row.id, skill_id=skill_id, workspace_id=workspace_id))
    db.flush()
