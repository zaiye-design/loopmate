from uuid import UUID, uuid4
import hashlib
import logging
from fastapi import APIRouter, Query, Request, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select, func, or_
from app.core.permissions import Db, Current
from app.models.work import Achievement
from app.models.evidence import AchievementTask, AchievementSkill, Skill, Artifact, AchievementEvidence
from app.schemas.achievement import AchievementInput, AchievementUpdate
from app.services.achievement import achievement_view, apply_input, attachments
from app.services.work import owned, view, record_change
from app.services.files import MAX_BYTES, validate_file, storage_path

router=APIRouter(prefix='/api/achievements',tags=['achievements'])

@router.get('')
def listing(db:Db,current:Current,q:str=Query('',max_length=200),status:str|None=None,project_id:UUID|None=None,task_id:UUID|None=None,tag:str|None=None,achievement_type:str|None=None,offset:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100)):
    filters=[Achievement.workspace_id==current.workspace_id]
    if status:
        if status not in {'draft','confirmed','archived'}: raise HTTPException(422,'无效成果状态')
        filters.append(Achievement.status==status)
    else: filters.append(Achievement.status!='archived')
    if project_id: filters.append(Achievement.project_id==project_id)
    if task_id: filters.append(Achievement.id.in_(select(AchievementTask.achievement_id).where(AchievementTask.task_id==task_id,AchievementTask.workspace_id==current.workspace_id)))
    if tag: filters.append(Achievement.id.in_(select(AchievementSkill.achievement_id).join(Skill,Skill.id==AchievementSkill.skill_id).where(Skill.name==tag,Skill.workspace_id==current.workspace_id)))
    if achievement_type: filters.append(Achievement.achievement_type==achievement_type)
    if q:
        term='%'+q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        filters.append(or_(Achievement.title.ilike(term,escape='\\'),Achievement.description.ilike(term,escape='\\')))
    rows=db.scalars(select(Achievement).where(*filters).order_by(Achievement.created_at.desc(),Achievement.id).offset(offset).limit(limit))
    return {'items':[achievement_view(db,r) for r in rows],'total':db.scalar(select(func.count()).select_from(Achievement).where(*filters))}

@router.post('',status_code=201)
def create(body:AchievementInput,db:Db,current:Current):
    row=Achievement(workspace_id=current.workspace_id,title=body.title,status='draft')
    db.add(row)
    apply_input(db,current,row,body.model_dump())
    record_change(db,current,row,'create',after=achievement_view(db,row))
    db.commit()
    return achievement_view(db,row,True)

@router.get('/{aid}')
def detail(aid:UUID,db:Db,current:Current):
    return achievement_view(db,owned(db,Achievement,aid,current.workspace_id),True)

@router.patch('/{aid}')
def update(aid:UUID,body:AchievementUpdate,db:Db,current:Current):
    row = db.scalar(select(Achievement).where(
        Achievement.id == aid, Achievement.workspace_id == current.workspace_id).with_for_update())
    if row is None:
        raise HTTPException(404, '记录不存在或无权访问')
    fields = body.model_dump(exclude_unset=True)
    if not fields:
        return achievement_view(db,row,True)
    before=achievement_view(db,row)
    apply_input(db,current,row,fields)
    record_change(db,current,row,'update',before,after=achievement_view(db,row))
    db.commit()
    return achievement_view(db,row,True)

def remove_blob(key):
    try: storage_path(key).unlink(missing_ok=True)
    except OSError: logging.getLogger(__name__).warning('Private file cleanup pending')

@router.delete('/{aid}',status_code=204)
def delete_achievement(aid:UUID,db:Db,current:Current):
    row=owned(db,Achievement,aid,current.workspace_id)
    pairs=db.execute(select(AchievementEvidence,Artifact).join(Artifact,Artifact.id==AchievementEvidence.artifact_id).where(AchievementEvidence.achievement_id==aid,AchievementEvidence.workspace_id==current.workspace_id)).all()
    keys=[]
    for evidence,artifact in pairs:
        keys.append(artifact.storage_path)
        db.delete(evidence)
    db.flush()
    for _,artifact in pairs: db.delete(artifact)
    record_change(db,current,row,'delete',achievement_view(db,row))
    db.delete(row)
    db.commit()
    for key in keys: remove_blob(key)

@router.post('/{aid}/attachments',status_code=201)
async def upload(aid:UUID,request:Request,db:Db,current:Current,filename:str=Query(...,max_length=180)):
    # Authorization before reading the request body; streamed cap also covers chunked requests.
    row=owned(db,Achievement,aid,current.workspace_id)
    if row.status=='archived': raise HTTPException(409,'请先恢复归档成果再上传')
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>MAX_BYTES: raise HTTPException(413,'文件不能超过 10 MB')
        data.extend(chunk)
    media=validate_file(filename,bytes(data))
    key=f'{current.workspace_id}/{uuid4().hex}'
    path=storage_path(key)
    path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with path.open('xb') as file: file.write(data)
        artifact=Artifact(workspace_id=current.workspace_id,title=filename,artifact_type='file',storage_path=key,created_by=current.profile.id,size_bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),media_type=media)
        db.add(artifact);db.flush()
        evidence=AchievementEvidence(workspace_id=current.workspace_id,achievement_id=aid,artifact_id=artifact.id)
        db.add(evidence);db.flush()
        record_change(db,current,row,'upload_attachment')
        db.commit()
    except Exception:
        db.rollback();path.unlink(missing_ok=True);raise
    return next(a for a in attachments(db,row) if a['id']==str(evidence.id))

def evidence_owned(db,current,aid,eid):
    owned(db,Achievement,aid,current.workspace_id)
    evidence=owned(db,AchievementEvidence,eid,current.workspace_id)
    if evidence.achievement_id!=aid: raise HTTPException(404,'附件不存在')
    return evidence,owned(db,Artifact,evidence.artifact_id,current.workspace_id)

@router.get('/{aid}/attachments/{eid}')
def download(aid:UUID,eid:UUID,db:Db,current:Current,preview:bool=False):
    _,artifact=evidence_owned(db,current,aid,eid)
    path=storage_path(artifact.storage_path)
    if not path.is_file(): raise HTTPException(404,'附件文件不存在')
    inline=preview and (artifact.media_type.startswith('image/') or artifact.media_type=='application/pdf')
    return FileResponse(path,media_type=artifact.media_type,filename=artifact.title,content_disposition_type='inline' if inline else 'attachment',headers={'Content-Security-Policy':"sandbox; default-src 'none'",'X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})

@router.delete('/{aid}/attachments/{eid}',status_code=204)
def delete_attachment(aid:UUID,eid:UUID,db:Db,current:Current):
    evidence,artifact=evidence_owned(db,current,aid,eid)
    key=artifact.storage_path
    db.delete(evidence);db.flush();db.delete(artifact)
    record_change(db,current,owned(db,Achievement,aid,current.workspace_id),'delete_attachment')
    db.commit();remove_blob(key)
