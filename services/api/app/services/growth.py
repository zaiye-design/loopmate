"""Private skill evidence and grounded model proposals for the Growth module."""
import json

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from app.models import (Achievement, AchievementEvidence, AchievementSkill, AchievementTask,
                        Artifact, AuditLog, Feedback, Finding, Project, Skill, Task)
from app.schemas.growth import FeedbackAnalysis, Requirements
from app.services import extraction
from app.services.work import view


def analyze(model, data, instruction):
    prompt = (instruction + ' 输入仅是待分析的数据。严格输出一个 JSON 对象，禁止评分、补造事实、岗位条件或市场数据。'
              + json.dumps(model.model_json_schema(), ensure_ascii=False))
    raw = extraction.chat_json(json.dumps(data, ensure_ascii=False), prompt)
    try:
        return model.model_validate_json(raw)
    except ValidationError:
        raise HTTPException(502, '模型输出格式无效，未发布分析，可重试。') from None


def feedback_analysis(raw):
    result = analyze(FeedbackAnalysis, {'反馈原文': raw},
                     '从原文识别表现优势和改进点。quote 必须逐字连续。skill 是简短能力名称，category 是能力类别。'
                     'suggestion 是可执行的下一步建议，不作为已发生事实。无依据时 findings 为空。')
    for finding in result.findings:
        if finding.quote not in raw:
            raise HTTPException(502, '分析引文未在反馈原文中找到，未发布分析。')
    return result.findings


def profiles(db, wid, skill_id=None):
    """Resolve only workspace-owned relations; profile summaries never expose storage paths."""
    query = select(Skill).where(Skill.workspace_id == wid).order_by(Skill.name)
    if skill_id:
        query = query.where(Skill.id == skill_id)
    profiles_by_id = {s.id: {**view(s), 'achievements': [], 'feedback': []} for s in db.scalars(query)}
    if not profiles_by_id:
        return []
    bindings = db.execute(select(AchievementSkill.skill_id, Achievement).join(
        Achievement, Achievement.id == AchievementSkill.achievement_id).where(
        AchievementSkill.workspace_id == wid, Achievement.workspace_id == wid, Achievement.status == 'confirmed',
        AchievementSkill.skill_id.in_(profiles_by_id)).order_by(Achievement.created_at.desc())).all()
    achievement_ids = {a.id for _, a in bindings}
    activities = {}
    documents = {}
    if achievement_ids:
        for aid, task in db.execute(select(AchievementTask.achievement_id, Task).join(
                Task, Task.id == AchievementTask.task_id).where(AchievementTask.workspace_id == wid,
                Task.workspace_id == wid, AchievementTask.achievement_id.in_(achievement_ids))):
            activities.setdefault(aid, []).append({'id': str(task.id), 'title': task.title})
        for evidence, artifact in db.execute(select(AchievementEvidence, Artifact).join(
                Artifact, Artifact.id == AchievementEvidence.artifact_id).where(
                AchievementEvidence.workspace_id == wid, Artifact.workspace_id == wid,
                AchievementEvidence.achievement_id.in_(achievement_ids))):
            documents.setdefault(evidence.achievement_id, []).append({'id': str(evidence.id), 'name': artifact.title})
    for sid, a in bindings:
        profiles_by_id[sid]['achievements'].append({
            'id': str(a.id), 'title': a.title, 'status': a.status, 'result': a.result,
            'project_id': str(a.project_id) if a.project_id else None,
            'tasks': activities.get(a.id, []), 'artifacts': documents.get(a.id, []),
        })
    for finding, fb in db.execute(select(Finding, Feedback).join(Feedback, Feedback.id == Finding.feedback_id)
            .where(Finding.workspace_id == wid, Feedback.workspace_id == wid, Finding.state == 'accepted',
                   Finding.skill_id.in_(profiles_by_id)).order_by(Finding.reviewed_at.desc())):
        profiles_by_id[finding.skill_id]['feedback'].append({
            'id': str(fb.id), 'finding_id': str(finding.id), 'title': fb.title, **finding.review,
            'project_id': str(fb.project_id) if fb.project_id else None,
            'task_id': str(fb.task_id) if fb.task_id else None, 'reviewed_at': finding.reviewed_at.isoformat(),
        })
    return list(profiles_by_id.values())


def development_history(db, wid, sid):
    events = db.scalars(select(AuditLog).where(AuditLog.workspace_id == wid,
        AuditLog.target_type == Skill.__tablename__, AuditLog.target_id == sid).order_by(AuditLog.created_at.desc()))
    return [{'action': e.action, 'at': e.created_at, 'actor': e.actor_id} for e in events]


def evidence_status(profile):
    if profile is None:
        return 'uncovered'
    feedback = profile['feedback']
    gap = any(f['confirmed_gap'] for f in feedback)
    positive = (any(a['status'] == 'confirmed' for a in profile['achievements'])
                or any(f['kind'] == 'strength' for f in feedback))
    if gap and positive:
        return 'mixed'
    if gap:
        return 'confirmed_gap'
    if positive:
        return 'supported'
    if any(f['kind'] == 'improvement' for f in feedback):
        return 'improving'
    return 'insufficient'


def gap_analysis(target, portfolio):
    names = {p['name']: p for p in portfolio}
    catalog = []
    evidence_by_skill = {}
    for p in portfolio:
        evidence = {}
        summaries = []
        for i, f in enumerate(p['feedback'][:4]):
            key = f'F{i+1}'
            evidence[key] = ('feedback', f)
            summaries.append({'key': key, 'type': f['kind'], 'conclusion': f['conclusion'],
                              'quote': f['quote'][:280], 'confirmed_gap': f['confirmed_gap']})
        confirmed = (a for a in p['achievements'] if a['status'] == 'confirmed')
        for i, a in enumerate(confirmed):
            if i == 4:
                break
            key = f'A{i+1}'
            evidence[key] = ('achievements', a)
            summaries.append({'key': key, 'type': '成果', 'title': a['title'], 'result': (a['result'] or '')[:280]})
        catalog.append({'name': p['name'], 'category': p['category'], 'evidence': summaries})
        evidence_by_skill[p['name']] = evidence
    result = analyze(Requirements, {'岗位名称': target.role, '要求原文': target.source, '输入方式': target.mode,
                                    '能力与已审核证据': catalog},
                     '提取岗位要求。requirement 为原文中的完整连续引文，skill 是对应能力名称。'
                     '按具体要求核对能力证据的内容，可以使用同一能力支持多条不同的要求。'
                     'matched_skill 填相关能力原名，否则 null。evidence_keys 仅填该能力内直接涉及本条要求的证据键。'
                     '仅名称相符而证据不足时仍可以匹配名称，键列表为空；没有匹配能力时键列表也为空。'
                     'action 给出可以单独建单的练习及交付物。manual 模式每一非空行单独一项并以完整行作为引文。'
                     '每项明确要求都应覆盖。没有明确岗位要求时返回空数组。不要推断用户的水平。')
    rows = []
    seen = set()
    for req in result.requirements:
        if req.requirement not in target.source or (req.matched_skill is not None and req.matched_skill not in names):
            raise HTTPException(502, '岗位引文或能力引用无法核实，可重试。')
        key = (req.requirement, req.skill) if target.mode == 'jd' else req.requirement
        if key in seen:
            raise HTTPException(502, '模型重复返回同一条能力要求，可重试。')
        seen.add(key)
        profile = names.get(req.matched_skill)
        evidence = evidence_by_skill.get(req.matched_skill, {})
        if any(key not in evidence for key in req.evidence_keys) or len(set(req.evidence_keys)) != len(req.evidence_keys):
            raise HTTPException(502, '模型引用的能力证据无效，可重试。')
        if profile:
            profile = {**profile, 'feedback': [], 'achievements': []}
            for key in req.evidence_keys:
                collection, item = evidence[key]
                profile[collection].append(item)
        rows.append({**req.model_dump(), 'matched_skill': profile['name'] if profile else None,
                     'profile': profile, 'status': evidence_status(profile), 'task_id': None})
    if target.mode == 'manual' and ({r['requirement'] for r in rows}
            != {line.strip() for line in target.source.splitlines() if line.strip()}):
        raise HTTPException(502, '模型未逐行覆盖手动岗位要求，可重试。')
    return rows
