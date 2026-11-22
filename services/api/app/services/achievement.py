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

def apply_input(db,current,row,body):
    if body.project_id:
        owned(db,Project,body.project_id,current.workspace_id)
    for tid in body.task_ids:
        owned(db,Task,tid,current.workspace_id)
    data=body.model_dump(exclude={'task_ids','tags'})
    previous=row.status
    for key,value in data.items():
        setattr(row,key,value)
    row.task_id=body.task_ids[0] if body.task_ids else None
    if body.status=='confirmed':
        if previous!='confirmed':
            row.confirmed_by=current.profile.id
            row.confirmed_at=utcnow()
    else:
        row.confirmed_by=None
        row.confirmed_at=None
    row.updated_at=utcnow()
    db.flush()
    db.execute(delete(AchievementTask).where(AchievementTask.achievement_id==row.id,AchievementTask.workspace_id==current.workspace_id))
    db.execute(delete(AchievementSkill).where(AchievementSkill.achievement_id==row.id,AchievementSkill.workspace_id==current.workspace_id))
    for tid in body.task_ids:
        db.add(AchievementTask(achievement_id=row.id,task_id=tid,workspace_id=current.workspace_id))
    for name in body.tags:
        db.execute(insert(Skill).values(workspace_id=current.workspace_id,name=name).on_conflict_do_nothing(index_elements=['workspace_id','name']))
        skill=db.scalar(select(Skill).where(Skill.workspace_id==current.workspace_id,Skill.name==name))
        db.add(AchievementSkill(achievement_id=row.id,skill_id=skill.id,workspace_id=current.workspace_id))
    db.flush()
