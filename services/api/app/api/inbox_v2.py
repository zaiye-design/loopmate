from datetime import timedelta
import json
from typing import Literal
from hashlib import sha256
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import DataError
from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.core.permissions import Current, Db
from app.models import AuditLog, CandidateItem, CandidateLink, ExtractionBatch, SourceItem, Task, Workspace
from app.models.inbox_v2 import ExtractionRequest
from app.models.work import utcnow
from app.schemas.inbox_v2 import ConfirmTime, ItemDecision, LinkDecision
from app.services import extraction, inbox_v2 as service
from app.services.inbox_time import precision_only, window_issue
from app.services.work import view

router = APIRouter(prefix='/api/v2/inbox', tags=['inbox-v2'])


class Body(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Capture(Body):
    raw_text: str = Field(min_length=1, max_length=16000)


class Run(Body):
    request_id: UUID
    base_batch_id: UUID | None = None


class ItemReview(Body):
    decision: ItemDecision
    time_decision: ConfirmTime | None = None
    distinct_task: bool = False

    @field_validator('decision', 'time_decision', mode='before')
    @classmethod
    def wire_decision(cls, value, info):
        if value is None:
            return value
        schema = ItemDecision if info.field_name == 'decision' else ConfirmTime
        return schema.model_validate_json(json.dumps(value))


class LinkReview(Body):
    link_id: UUID
    state: Literal['accepted', 'rejected']


class Edit(Body):
    text: str = Field(min_length=1, max_length=200, pattern=r'\S')


class Defer(Body):
    link_id: UUID
    reason: str = Field(min_length=1, max_length=500, pattern=r'\S')


class Assign(Body):
    task_id: UUID


class Answer(Body):
    reason: str = Field(min_length=1, max_length=500, pattern=r'\S')


def source(db, current, sid, *, lock=False):
    q = select(SourceItem).where(SourceItem.id == sid, SourceItem.workspace_id == current.workspace_id,
                                 SourceItem.source_type == 'text')
    row = db.scalar(q.with_for_update() if lock else q)
    if row is None:
        raise HTTPException(404, '原文不存在')
    return row


def scoped_batch(db, current, sid, bid, write=False):
    row = service._scope(db, current, bid, write=write)
    if row.source_id != sid:
        raise HTTPException(404, '来源与批次不匹配')
    return row


def task_clarifications(db, batch, items, links):
    unresolved = service.unresolved_dates(items, links)
    qualifiers = service.accepted_qualifiers(items, links)
    decisions = {}
    for task in items.values():
        if task.kind != 'task' or task.state != 'pending':
            continue
        issue = window_issue(task.id, items, links)
        unassigned = unresolved[task.id]
        if not issue and unassigned:
            issue = {'kind': 'unassigned', 'fact_ids': unassigned}
        _, question_issue = service.reviewed_questions(db, batch, task, items, links, qualifiers)
        if question_issue and (not issue or question_issue['reason'] == 'question_cycle'):
            issue = question_issue
        old = task.clarification or {}
        if issue:
            decisions[task.id] = {'state': 'open', **issue}
        elif old.get('state') == 'open':
            decisions[task.id] = {**old, 'state': 'resolved'}
    return decisions


def task_issues(db, batch):
    items = {r.id: r for r in service._rows(db, CandidateItem, batch.id)}
    links = service._rows(db, CandidateLink, batch.id)
    for tid, decision in task_clarifications(db, batch, items, links).items():
        items[tid].clarification = decision
    db.flush()


@router.post('', status_code=201)
def capture(body: Capture, db: Db, current: Current):
    raw = body.raw_text
    if not raw.strip() or '\x00' in raw:
        raise HTTPException(422, '请输入有效工作原文')
    db.execute(select(Workspace.id).where(Workspace.id == current.workspace_id).with_for_update())
    digest = sha256(raw.encode()).hexdigest()
    row = db.scalar(select(SourceItem).where(SourceItem.workspace_id == current.workspace_id,
                    SourceItem.source_type == 'text', SourceItem.content_hash == digest))
    if row:
        return {'id': row.id, 'source_protocol': row.source_protocol, 'duplicate': True}
    row = SourceItem(id=uuid4(), workspace_id=current.workspace_id, source_protocol=2, source_type='text',
                     raw_text=raw, content_hash=digest, title=raw.strip().splitlines()[0][:80],
                     created_by=current.profile.id, created_at=utcnow(), processing_status='pending')
    db.add(row)
    db.commit()
    return {'id': row.id, 'source_protocol': 2, 'duplicate': False}


@router.get('')
def sources(db: Db, current: Current, offset: int = Query(0, ge=0)):
    rows = db.scalars(select(SourceItem).where(SourceItem.workspace_id == current.workspace_id,
        SourceItem.source_type == 'text').order_by(SourceItem.created_at.desc(), SourceItem.id).offset(offset).limit(25))
    return [{'id': r.id, 'title': r.title, 'processing_status': r.processing_status,
             'source_protocol': r.source_protocol} for r in rows]


@router.get('/{sid}')
def detail(sid: UUID, db: Db, current: Current):
    row = source(db, current, sid)
    batches = db.scalars(select(ExtractionBatch).where(ExtractionBatch.source_id == sid)
                         .order_by(ExtractionBatch.generation.desc()))
    runs = db.scalars(select(ExtractionRequest).where(ExtractionRequest.source_id == sid)
                      .order_by(ExtractionRequest.attempt.desc()))
    return {'id': sid, 'source_protocol': row.source_protocol, 'raw_text': row.raw_text,
            'batches': [{'id': b.id, 'generation': b.generation} for b in batches],
            'attempts': [{**view(r), 'expired': r.status == 'processing' and
                          r.created_at < utcnow() - timedelta(minutes=3)} for r in runs]}


@router.post('/{sid}/extractions')
def extract(sid: UUID, body: Run, db: Db, current: Current):
    row = source(db, current, sid, lock=True)
    if row.source_protocol != 2:
        raise HTTPException(409, 'protocol_mismatch')
    runs = select(ExtractionRequest).where(ExtractionRequest.source_id == sid)
    previous = db.scalar(runs.where(ExtractionRequest.request_id == body.request_id))
    if previous and (previous.base_batch_id != body.base_batch_id or previous.created_by != current.profile.id):
        raise HTTPException(409, 'request_id_mismatch')
    last = db.scalar(runs.order_by(ExtractionRequest.attempt.desc()).limit(1))
    if last and last.status == 'processing' and last.created_at < utcnow() - timedelta(minutes=3):
        last.status, last.error = 'failed', '提取请求已过期'
        row.processing_status = 'failed'
    if previous:
        result = view(previous)
        db.commit()
        return result
    if last and last.status == 'processing':
        raise HTTPException(409, '提取正在进行')
    latest = service._latest(db, sid)
    if (latest.id if latest else None) != body.base_batch_id:
        raise HTTPException(409, '提取版本已变化，请刷新')
    run = ExtractionRequest(source_id=sid, request_id=body.request_id, base_batch_id=body.base_batch_id,
                            attempt=last.attempt + 1 if last else 1, status='processing',
                            model=get_settings().ai_model, created_by=current.profile.id)
    db.add(run)
    row.processing_status = 'processing'
    db.flush()
    rid, raw, wid = run.id, row.raw_text, current.workspace_id
    db.commit()  # release all database locks before remote HTTP
    try:
        payload = extraction.extract_v2(raw)
        db.execute(select(Workspace.id).where(Workspace.id == wid).with_for_update())
        row = source(db, current, sid, lock=True)
        run = db.get(ExtractionRequest, rid, populate_existing=True)
        if run.status != 'processing' or run.created_at < utcnow() - timedelta(minutes=3):
            raise HTTPException(409, '提取请求已结束')
        batch = service.persist_extraction(db, current, raw, payload, base_batch_id=body.base_batch_id)
        task_issues(db, batch)
        run.batch_id, run.status = batch.id, 'completed'
        row.processing_status = 'completed'
        db.commit()
        return view(run)
    except (HTTPException, ValueError, DataError) as exc:
        db.rollback()
        row = source(db, current, sid, lock=True)
        run = db.get(ExtractionRequest, rid, populate_existing=True)
        if run.status == 'processing':
            run.status = row.processing_status = 'failed'
            run.error = exc.detail if isinstance(exc, HTTPException) else '模型输出未通过结构或原文证据校验'
            db.commit()
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(502, '模型输出未通过结构或原文证据校验') from exc


@router.get('/{sid}/extractions/{bid}')
def graph(sid: UUID, bid: UUID, db: Db, current: Current):
    batch = scoped_batch(db, current, sid, bid)
    items = {r.id: r for r in service._rows(db, CandidateItem, bid)}
    links = service._rows(db, CandidateLink, bid)
    # Recompute pending tasks on read so pre-fix batches need no data migration.
    decisions = task_clarifications(db, batch, items, links) if service._latest(db, sid).id == bid else {}
    result = {**view(batch), 'items': [], 'links': [view(e) for e in links]}
    for row in items.values():
        item = view(row)
        if row.id in decisions:
            item['clarification'] = decisions[row.id]
        if row.kind == 'date':
            item['precision_only'] = precision_only(row.proposal['time'])
        result['items'].append(item)
    result['history'] = [view(a) for a in db.scalars(select(AuditLog).where(
        AuditLog.workspace_id == current.workspace_id, AuditLog.after_json['batch_id'].astext == str(bid)
    ).order_by(AuditLog.created_at, AuditLog.id))]
    return result


@router.get('/{sid}/extractions/{bid}/tasks/{tid}/source')
def task_source(sid: UUID, bid: UUID, tid: UUID, db: Db, current: Current):
    batch = scoped_batch(db, current, sid, bid)
    item = db.scalar(select(CandidateItem).join(Task, Task.id == CandidateItem.task_id).where(
        Task.workspace_id == current.workspace_id, CandidateItem.batch_id == bid, Task.id == tid))
    if not item or not item.confirmation:
        raise HTTPException(404, '此任务不属于该来源和提取版本')
    snapshot = item.confirmation
    ids = {item.id}
    for answer in snapshot.get('answers', []):
        ids.update([UUID(answer['link_id']), UUID(answer['question_id'])])
    for pair in snapshot['adopted']:
        for adopted in [pair, *pair.get('qualifiers', [])]:
            ids.update((UUID(adopted['link']['id']), UUID(adopted['fact']['id'])))
    audit = db.scalars(select(AuditLog).where(AuditLog.workspace_id == current.workspace_id,
        AuditLog.target_id.in_(ids), AuditLog.after_json['batch_id'].astext == str(bid)
    ).order_by(AuditLog.created_at, AuditLog.id))
    return {'raw_text': batch.raw_text, 'confirmation': snapshot, 'history': [view(a) for a in audit]}


@router.post('/{sid}/extractions/{bid}/items/review')
def item_review(sid: UUID, bid: UUID, body: ItemReview, db: Db, current: Current):
    batch = scoped_batch(db, current, sid, bid, True)
    item = service.review_item(db, current, bid, body.decision, time_decision=body.time_decision,
                               distinct_task=body.distinct_task)
    task_issues(db, batch)
    db.commit()
    return view(item)


@router.post('/{sid}/extractions/{bid}/links/review')
def link_review(sid: UUID, bid: UUID, body: LinkReview, db: Db, current: Current):
    batch = scoped_batch(db, current, sid, bid, True)
    link = service.review_link(db, current, bid, LinkDecision(**body.model_dump()))
    task_issues(db, batch)
    db.commit()
    return view(link)


def pending_item(db, batch, cid):
    item = db.scalar(select(CandidateItem).where(CandidateItem.id == cid, CandidateItem.batch_id == batch.id))
    if not item:
        raise HTTPException(404, '候选不存在')
    if item.state != 'pending':
        raise HTTPException(409, '此候选已审核')
    return item


@router.post('/{sid}/extractions/{bid}/links/{lid}/answer')
def answer_question(sid: UUID, bid: UUID, lid: UUID, body: Answer, db: Db, current: Current):
    batch = scoped_batch(db, current, sid, bid, True)
    edge = db.scalar(select(CandidateLink).where(CandidateLink.batch_id == bid, CandidateLink.id == lid))
    if not edge:
        raise HTTPException(404, '关联不存在')
    fact = db.get(CandidateItem, edge.from_id)
    if edge.relation != 'questions' or edge.state != 'accepted' or fact.state != 'accepted':
        raise HTTPException(409, '请先分别接受疑问及其关联')
    answers = (fact.clarification or {}).get('answers', {})
    previous = answers.get(str(lid))
    if previous:
        if previous['reason'] != body.reason:
            raise HTTPException(409, '此关联已有澄清答复')
        return previous
    evidence = service.answer_evidence(db, batch, edge, fact)
    answer = {'reason': body.reason, 'link_id': str(lid), 'question_id': str(fact.id),
              'target_id': str(edge.to_id), 'actor': str(current.profile.id),
              **evidence}
    fact.clarification = {'state': 'reviewed', 'answers': {**answers, str(lid): answer}}
    service._audit(db, current, batch, 'answer_question', edge, answer)
    task_issues(db, batch)
    db.commit()
    return answer


@router.patch('/{sid}/extractions/{bid}/items/{cid}')
def edit_item(sid: UUID, bid: UUID, cid: UUID, body: Edit, db: Db, current: Current):
    batch = scoped_batch(db, current, sid, bid, True)
    item = pending_item(db, batch, cid)
    if item.reviewed_text != body.text:
        service._audit(db, current, batch, 'edit_text', item,
                       {'before': item.reviewed_text or item.proposal['text'], 'after': body.text})
        item.reviewed_text = body.text
    db.commit()
    return view(item)


@router.post('/{sid}/extractions/{bid}/items/{cid}/defer-date')
def defer_date(sid: UUID, bid: UUID, cid: UUID, body: Defer, db: Db, current: Current):
    batch = scoped_batch(db, current, sid, bid, True)
    task = pending_item(db, batch, cid)
    link = db.scalar(select(CandidateLink).where(CandidateLink.id == body.link_id, CandidateLink.batch_id == bid,
                     CandidateLink.to_id == cid, CandidateLink.relation == 'applies_to', CandidateLink.state == 'accepted'))
    fact = db.get(CandidateItem, link.from_id) if link else None
    if (task.kind != 'task' or not fact or fact.state != 'accepted' or fact.kind != 'date'
            or not precision_only(fact.proposal['time'])):
        raise HTTPException(409, '仅可暂缓已确认归属、仅缺具体时刻的日期')
    decision = {'state': 'deferred', 'reason': body.reason, 'link_id': str(link.id), 'fact_id': str(fact.id),
                'raw': fact.proposal['time']['raw'], 'evidence': fact.evidence, 'actor': str(current.profile.id)}
    with db.begin_nested():
        changed = task.clarification != decision
        task.clarification = decision
        # The same confirmation gate checks conflicts, unassigned dates and all other edges.
        service._task_basis(db, batch, task, None)
        if changed:
            service._audit(db, current, batch, 'defer_date', task, decision)
    db.commit()
    return view(task)


@router.post('/{sid}/extractions/{bid}/items/{cid}/resolve-window')
def resolve_window(sid: UUID, bid: UUID, cid: UUID, body: Defer, db: Db, current: Current):
    """An explicit human scope correction retains both facts and never changes another task's link."""
    batch = scoped_batch(db, current, sid, bid, True)
    task = pending_item(db, batch, cid)
    issue = task.clarification or {}
    edge = db.scalar(select(CandidateLink).where(CandidateLink.id == body.link_id,
                     CandidateLink.batch_id == bid, CandidateLink.to_id == cid))
    if not edge or issue.get('state') != 'open' or str(edge.id) not in issue.get('link_ids', []):
        raise HTTPException(409, '只能澄清该任务当前冲突中的关联')
    service._audit(db, current, batch, 'resolve_window', edge, {'before': edge.state, 'after': 'rejected',
                   'reason': body.reason, 'evidence': edge.evidence, 'issue': issue})
    edge.state, edge.reviewed_at, edge.reviewed_by = 'rejected', utcnow(), current.profile.id
    db.flush()
    task_issues(db, batch)
    db.commit()
    return view(task)


@router.post('/{sid}/extractions/{bid}/items/{cid}/assign')
def propose_assignment(sid: UUID, bid: UUID, cid: UUID, body: Assign, db: Db, current: Current):
    batch = scoped_batch(db, current, sid, bid, True)
    task = pending_item(db, batch, body.task_id)
    fact = db.scalar(select(CandidateItem).where(CandidateItem.id == cid, CandidateItem.batch_id == bid))
    if not fact:
        raise HTTPException(404, '事实不存在')
    if (task.kind != 'task' or fact.kind != 'date' or fact.state == 'rejected'
            or service.date_excluded(fact) or fact.proposal['time']['tense'] == 'historical'):
        raise HTTPException(422, '日期或目标任务不可关联')
    links = service._rows(db, CandidateLink, bid)
    existing = next((e for e in links if e.from_id == cid and e.to_id == task.id and e.relation == 'applies_to'), None)
    if existing:
        if existing.state == 'rejected':
            raise HTTPException(409, '该关联已经拒绝')
        return view(existing)
    edge = CandidateLink(from_id=cid, to_id=task.id, batch_id=bid, position=len(links),
                         relation='applies_to', evidence=service.extraction_evidence(fact.evidence + task.evidence))
    db.add(edge)
    db.flush()
    service._audit(db, current, batch, 'propose_assignment', edge, {'fact_id': str(cid), 'task_id': str(task.id)})
    task_issues(db, batch)
    db.commit()
    return view(edge)


@router.post('/{sid}/extractions/{bid}/items/{cid}/none-applicable')
def exclude_date(sid: UUID, bid: UUID, cid: UUID, body: Answer, db: Db, current: Current):
    batch = scoped_batch(db, current, sid, bid, True)
    fact = db.scalar(select(CandidateItem).where(CandidateItem.id == cid, CandidateItem.batch_id == bid))
    if fact is None:
        raise HTTPException(404, '日期不存在')
    if fact.kind != 'date' or fact.proposal['time']['tense'] == 'historical' or fact.state == 'rejected':
        raise HTTPException(409, '该事实不可确认日期归属')
    if service.date_excluded(fact):
        if fact.clarification['reason'] != body.reason:
            raise HTTPException(409, '日期归属决定已记录')
        return view(fact)
    if db.scalar(select(CandidateLink.id).where(CandidateLink.batch_id == bid,
                 CandidateLink.from_id == cid, CandidateLink.relation == 'applies_to',
                 CandidateLink.state == 'accepted').limit(1)):
        raise HTTPException(409, '该日期已有确认的任务关联')
    decision = {'state': 'none_applicable', 'reason': body.reason, 'actor': str(current.profile.id),
                'evidence': fact.evidence}
    fact.clarification = decision
    service._audit(db, current, batch, 'date_none_applicable', fact, decision)
    db.flush()
    task_issues(db, batch)
    db.commit()
    return view(fact)


class EvidenceChoice(Body):
    operation_id: UUID
    expected_version: int = Field(ge=0, strict=True)
    index: int = Field(ge=0, strict=True)
    start: int = Field(ge=0, strict=True)
    end: int = Field(gt=0, strict=True)


@router.post('/{sid}/extractions/{bid}/{owners}/{oid}/evidence')
def choose_evidence(sid: UUID, bid: UUID, owners: Literal['items', 'links'], oid: UUID,
                    body: EvidenceChoice, db: Db, current: Current):
    # Serialize the version check with all other reviews of this source.
    batch = db.scalar(select(ExtractionBatch).join(SourceItem).where(
        ExtractionBatch.id == bid, SourceItem.id == sid, SourceItem.workspace_id == current.workspace_id,
        SourceItem.source_type == 'text').with_for_update(of=SourceItem))
    if batch is None:
        raise HTTPException(404, '来源或批次不存在')
    model = CandidateItem if owners == 'items' else CandidateLink
    row = db.scalar(select(model).where(model.batch_id == bid, model.id == oid)
                    .execution_options(populate_existing=True))
    if row is None:
        raise HTTPException(404, '证据所属候选或关联不存在')
    request = body.model_dump(mode='json')
    existing = db.get(AuditLog, body.operation_id)
    if existing is not None:
        if (existing.action != 'choose_evidence' or existing.target_type != row.__tablename__
                or existing.target_id != oid or existing.actor_id != current.profile.id
                or existing.workspace_id != current.workspace_id
                or (existing.after_json or {}).get('request') != request):
            raise HTTPException(409, 'operation_id_mismatch')
        return view(row)
    if service._latest(db, sid).id != bid:
        raise HTTPException(409, 'historical_read_only')
    if body.index >= len(row.evidence):
        raise HTTPException(422, '引文序号无效')
    passage = row.evidence[body.index]
    span = [body.start, body.end]
    if (len(passage['spans']) < 2 or span not in passage['spans']
            or body.end > len(batch.raw_text) or batch.raw_text[body.start:body.end] != passage['quote']):
        raise HTTPException(422, '所选区间不是这段引文的匹配位置')
    if passage.get('version', 0) != body.expected_version:
        raise HTTPException(409, 'stale_evidence_version')
    if (row.state == 'rejected' or (row.state == 'accepted' and passage.get('selected_span'))
            or (owners == 'items' and row.kind == 'task' and row.state == 'accepted')):
        raise HTTPException(409, '此引文位置已锁定')
    version = body.expected_version + 1
    event = {'source_id': str(sid), 'batch_id': str(bid), 'index': body.index, 'quote': passage['quote'],
             'before': passage.get('selected_span'), 'selected_span': span, 'version': version, 'request': request}
    # audit_logs.id is the database-enforced unique operation key, including across source locks.
    recorded = db.scalar(insert(AuditLog).values(id=body.operation_id, workspace_id=current.workspace_id,
                         actor_id=current.profile.id, target_type=row.__tablename__, target_id=oid,
                         action='choose_evidence', after_json=event).on_conflict_do_nothing(
                         index_elements=[AuditLog.id]).returning(AuditLog.id))
    if recorded is None:
        raise HTTPException(409, 'operation_id_mismatch')
    passages = list(row.evidence)
    passages[body.index] = {**passage, 'selected_span': span, 'needs_clarification': False,
                            'version': version, 'selection_event_id': str(recorded)}
    row.evidence = passages
    db.commit()
    return view(row)
