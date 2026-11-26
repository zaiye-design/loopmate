from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.core.permissions import Current, Db
from app.models import Achievement, AchievementSkill, Feedback, Finding, GapReport, Project, Skill, Task, WorkspaceMember
from app.models.work import utcnow
from app.schemas.growth import Action, FeedbackInput, Input, Review, Short, SkillInput, Target
from app.services import growth
from app.services.achievement import achievement_view
from app.services.work import owned, record_change, view

router = APIRouter(prefix='/api/growth', tags=['growth'])


def require_membership(db, actor, wid):
    member = db.scalar(select(WorkspaceMember.user_id).where(
        WorkspaceMember.workspace_id == wid, WorkspaceMember.user_id == actor).with_for_update(read=True))
    if member is None:
        raise HTTPException(403, '无权访问此工作空间')


def locked(db, model, key, wid):
    row = db.scalar(select(model).where(model.id == key, model.workspace_id == wid)
                    .with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise HTTPException(404, '记录不存在或无权访问')
    return row


@router.get('/options')
def options(db: Db, current: Current):
    def labels(model, column, *filters):
        return [{'id': key, 'title': label} for key, label in db.execute(
            select(model.id, column).where(model.workspace_id == current.workspace_id, *filters).order_by(column))]
    return {'projects': labels(Project, Project.name), 'tasks': labels(Task, Task.title),
            'achievements': labels(Achievement, Achievement.title, Achievement.status == 'confirmed')}


@router.post('/feedback', status_code=201)
def capture(body: FeedbackInput, db: Db, current: Current):
    fields = body.model_dump()
    if body.project_id:
        owned(db, Project, body.project_id, current.workspace_id)
    if body.task_id:
        task = owned(db, Task, body.task_id, current.workspace_id)
        if body.project_id and task.project_id and body.project_id != task.project_id:
            raise HTTPException(422, '反馈项目与所选任务不一致')
        fields['project_id'] = body.project_id or task.project_id
    row = Feedback(**fields, workspace_id=current.workspace_id, created_by=current.profile.id)
    db.add(row)
    db.flush()
    record_change(db, current, row, 'create')
    db.commit()
    return view(row)


@router.get('/feedback')
def feedback_list(db: Db, current: Current):
    return [{'id': r.id, 'title': r.title, 'kind': r.kind, 'created_at': r.created_at} for r in db.scalars(
        select(Feedback).where(Feedback.workspace_id == current.workspace_id).order_by(Feedback.created_at.desc()))]


@router.get('/feedback/{fid}')
def feedback_detail(fid: UUID, db: Db, current: Current):
    row = owned(db, Feedback, fid, current.workspace_id)
    findings = db.scalars(select(Finding).where(Finding.workspace_id == current.workspace_id,
                          Finding.feedback_id == fid).order_by(Finding.created_at, Finding.id))
    return {**view(row), 'findings': [view(f) for f in findings]}


@router.post('/feedback/{fid}/analyze')
def analyze_feedback(fid: UUID, db: Db, current: Current):
    wid, actor = current.workspace_id, current.profile.id
    row = owned(db, Feedback, fid, wid)
    if row.analyzed:
        return feedback_detail(fid, db, current)
    raw = row.raw
    db.commit()
    proposals = growth.feedback_analysis(raw)
    require_membership(db, actor, wid)
    row = locked(db, Feedback, fid, wid)
    if not row.analyzed:
        for proposal in proposals:
            db.add(Finding(workspace_id=wid, feedback_id=fid, proposal=proposal.model_dump()))
        row.analyzed = True
        record_change(db, current, row, 'analyze', after={'count': len(proposals)})
    db.commit()
    return feedback_detail(fid, db, current)


@router.post('/findings/{oid}/review')
def review_finding(oid: UUID, body: Review, db: Db, current: Current):
    wid = current.workspace_id
    row = locked(db, Finding, oid, wid)
    draft = body.edit.model_dump() if body.edit else row.proposal
    raw = owned(db, Feedback, row.feedback_id, wid).raw
    if draft['quote'] not in raw:
        raise HTTPException(422, '审核引文必须能够在原文中逐字找到')
    if body.confirmed_gap and (body.state != 'accepted' or draft['kind'] != 'improvement'):
        raise HTTPException(422, '仅可在采纳改进反馈时明确确认能力缺口')
    decision = {**draft, 'confirmed_gap': body.confirmed_gap}
    if row.state != 'pending':
        if row.state != body.state or row.review != decision:
            raise HTTPException(409, '此结论已有审核决定')
        return view(row)
    if body.state == 'accepted':
        db.execute(insert(Skill).values(workspace_id=wid, name=draft['skill'], category=draft['category'])
                   .on_conflict_do_nothing(index_elements=['workspace_id', 'name']))
        skill = db.scalar(select(Skill).where(Skill.workspace_id == wid, Skill.name == draft['skill']).with_for_update())
        row.skill_id = skill.id
        record_change(db, current, skill, 'accept_feedback', after={'feedback_id': str(row.feedback_id),
                      'finding_id': str(oid), 'quote': draft['quote']})
    row.state, row.review, row.reviewed_by, row.reviewed_at = body.state, decision, current.profile.id, utcnow()
    record_change(db, current, row, 'review')
    db.commit()
    return view(row)


@router.get('/skills')
def skills(db: Db, current: Current):
    return [{**s, 'status': growth.evidence_status(s)} for s in growth.profiles(db, current.workspace_id)]


@router.get('/skills/{sid}')
def skill_detail(sid: UUID, db: Db, current: Current):
    result = growth.profiles(db, current.workspace_id, sid)
    if not result:
        raise HTTPException(404, '能力不存在')
    return {**result[0], 'status': growth.evidence_status(result[0]),
            'history': growth.development_history(db, current.workspace_id, sid)}


def save_skill(db, current, skill, previous):
    try:
        db.flush()
        record_change(db, current, skill, 'edit_skill' if previous else 'create_skill', before=previous)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, '该工作空间内已有同名能力') from None
    return view(skill)


@router.post('/skills', status_code=201)
def create_skill(body: SkillInput, db: Db, current: Current):
    row = Skill(workspace_id=current.workspace_id, **body.model_dump())
    db.add(row)
    return save_skill(db, current, row, None)


@router.put('/skills/{sid}')
def update_skill(sid: UUID, body: SkillInput, db: Db, current: Current):
    row = locked(db, Skill, sid, current.workspace_id)
    before = view(row)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    return save_skill(db, current, row, before)


@router.delete('/skills/{sid}', status_code=204)
def delete_skill(sid: UUID, db: Db, current: Current):
    row = locked(db, Skill, sid, current.workspace_id)
    if db.scalar(select(Finding.id).where(Finding.skill_id == sid).limit(1)) or db.scalar(
            select(AchievementSkill.achievement_id).where(AchievementSkill.skill_id == sid).limit(1)):
        raise HTTPException(409, '该能力已有证据，保留记录以便追溯')
    record_change(db, current, row, 'delete', before=view(row))
    db.delete(row)
    db.commit()


@router.put('/skills/{sid}/achievements/{aid}')
def link_achievement(sid: UUID, aid: UUID, db: Db, current: Current):
    a = locked(db, Achievement, aid, current.workspace_id)
    skill = owned(db, Skill, sid, current.workspace_id)
    if a.status != 'confirmed':
        raise HTTPException(409, '只有已确认的成果可以关联为能力证据')
    before = achievement_view(db, a)
    if skill.name not in before['tags'] and len(before['tags']) >= 20:
        raise HTTPException(422, '每项成果最多关联 20 个能力标签')
    added = db.scalar(insert(AchievementSkill).values(workspace_id=current.workspace_id, skill_id=sid,
                    achievement_id=aid).on_conflict_do_nothing().returning(AchievementSkill.skill_id))
    if added:
        record_change(db, current, skill, 'link_achievement', after={'achievement_id': str(aid)})
        record_change(db, current, a, 'update', before=before, after=achievement_view(db, a))
    db.commit()
    return skill_detail(sid, db, current)


@router.post('/reports', status_code=201)
def create_report(body: Target, db: Db, current: Current):
    wid, actor = current.workspace_id, current.profile.id
    if body.mode == 'manual' and len([s for s in body.source.splitlines() if s.strip()]) > 40:
        raise HTTPException(422, '一次最多分析 40 条岗位要求')
    portfolio = growth.profiles(db, wid)
    db.commit()
    results = growth.gap_analysis(body, portfolio)
    require_membership(db, actor, wid)
    inventory = [{'id': p['id'], 'name': p['name'], 'status': growth.evidence_status(p)} for p in portfolio]
    row = GapReport(workspace_id=wid, created_by=actor, **body.model_dump(),
                    results={'inventory': inventory, 'requirements': results})
    db.add(row)
    db.flush()
    record_change(db, current, row, 'analyze_role', after={'requirements': len(results)})
    db.commit()
    return report_view(row)


def report_view(row):
    result = view(row)
    snapshot = result['results']
    if isinstance(snapshot, dict):
        result.update(inventory=snapshot['inventory'], results=snapshot['requirements'])
    else:
        result['inventory'] = None
    return result


@router.get('/reports')
def reports(db: Db, current: Current):
    return [{'id': key, 'role': role, 'created_at': at} for key, role, at in db.execute(
        select(GapReport.id, GapReport.role, GapReport.created_at).where(
            GapReport.workspace_id == current.workspace_id).order_by(GapReport.created_at.desc()))]


@router.get('/reports/{rid}')
def report(rid: UUID, db: Db, current: Current):
    return report_view(owned(db, GapReport, rid, current.workspace_id))


class MatchReview(Input):
    skill_id: UUID | None
    action: Short
    evidence_ids: list[UUID] = Field(max_length=100)


def report_row(db, current, rid, index):
    row = locked(db, GapReport, rid, current.workspace_id)
    rows = row.results['requirements'] if isinstance(row.results, dict) else row.results
    if not 0 <= index < len(rows):
        raise HTTPException(404, '岗位要求不存在')
    return row, dict(rows[index])


def replace_result(report, index, replacement):
    snapshot = report.results
    results = list(snapshot['requirements'] if isinstance(snapshot, dict) else snapshot)
    results[index] = replacement
    report.results = {**snapshot, 'requirements': results} if isinstance(snapshot, dict) else results


@router.post('/reports/{rid}/requirements/{index}/review')
def review_match(rid: UUID, index: int, body: MatchReview, db: Db, current: Current):
    row, result = report_row(db, current, rid, index)
    profiles = growth.profiles(db, current.workspace_id, body.skill_id) if body.skill_id else []
    if body.skill_id and not profiles:
        raise HTTPException(404, '能力不存在')
    profile = profiles[0] if profiles else None
    if result['task_id']:
        raise HTTPException(409, '该建议已经建单')
    if 'original_match' not in result:
        result['original_match'] = {k: result.get(k) for k in ('matched_skill','profile','action','status','evidence_keys')}
    chosen = {str(key) for key in body.evidence_ids}
    if profile:
        profile['feedback'] = [f for f in profile['feedback'] if f['finding_id'] in chosen]
        profile['achievements'] = [a for a in profile['achievements'] if a['id'] in chosen]
    if len(chosen) != (len(profile['feedback']) + len(profile['achievements']) if profile else 0):
        raise HTTPException(422, '请选择属于此能力的证据')
    result.update(profile=profile, matched_skill=profile['name'] if profile else None,
                  status=growth.evidence_status(profile), action=body.action, reviewed_by=str(current.profile.id),
                  evidence_keys=[], reviewed_evidence_ids=sorted(chosen))
    replace_result(row, index, result)
    record_change(db, current, row, 'review_match', after={'index': index, 'skill_id': str(body.skill_id) if profile else None,
                                                          'action': body.action})
    db.commit()
    return report_view(row)


@router.post('/reports/{rid}/requirements/{index}/task')
def confirm_action(rid: UUID, index: int, body: Action, db: Db, current: Current):
    row, result = report_row(db, current, rid, index)
    if result['task_id']:
        if body.title != result['task_title']:
            raise HTTPException(409, '该建议已经建单')
        return view(owned(db, Task, UUID(result['task_id']), current.workspace_id))
    if not result.get('reviewed_by'):
        raise HTTPException(409, '请先完成能力匹配与建议审核')
    task = Task(workspace_id=current.workspace_id, created_by=current.profile.id, title=body.title,
                description=f"目标岗位：{row.role}\n岗位要求：{result['requirement']}\n成长建议：{result['action']}")
    db.add(task)
    db.flush()
    result.update(task_id=str(task.id), task_title=task.title)
    replace_result(row, index, result)
    record_change(db, current, task, 'create', after={**view(task), 'growth_report_id': str(rid), 'requirement_index': index})
    record_change(db, current, row, 'confirm_action', after={'task_id': str(task.id), 'index': index})
    db.commit()
    return view(task)
