"""V2 backend operations. The caller commits its unit of work; each write owns
a savepoint so a rejected/failed operation cannot leave partial writes in it.
"""
from hashlib import sha256
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import Identity
from app.models import CandidateItem, CandidateLink, ExtractionBatch, SourceItem, Task, Workspace, WorkspaceMember
from app.models.work import AuditLog, utcnow
from app.schemas.inbox_v2 import ConfirmTime, ItemDecision, LinkDecision
from app.services.inbox_v2_validation import validate_extraction
from app.services.work import record_change, view
from app.services.inbox_time import boundary, window_issue, precision_only, permits_confirmation, date_excluded, question_answer


def _member(db, current):
    if current.session.user_id != current.profile.id or not db.scalar(
        select(WorkspaceMember.user_id).where(WorkspaceMember.workspace_id == current.workspace_id,
                                              WorkspaceMember.user_id == current.profile.id)
    ):
        raise HTTPException(403, '无权访问此工作空间')


def _latest(db, source_id):
    return db.scalar(select(ExtractionBatch).where(ExtractionBatch.source_id == source_id)
                     .order_by(ExtractionBatch.generation.desc()).limit(1))


def extraction_evidence(passages):
    # The model's publication carries all occurrences but no human choice.
    return [{'quote': q['quote'], 'spans': q['spans'], 'needs_clarification': len(q['spans']) > 1}
            for q in passages]


def _matches_publication(db, batch, graph):
    items = _rows(db, CandidateItem, batch.id)
    if [r.proposal for r in items] != [r.proposal.model_dump(mode='json') for r in graph.items]:
        return False
    ids = {r.id: r.local_id for r in items}
    persisted = [(ids[e.from_id], ids[e.to_id], e.relation,
                  extraction_evidence(e.evidence))
                 for e in _rows(db, CandidateLink, batch.id)]
    return persisted == [(e.proposal.source, e.proposal.target, e.proposal.relation,
                          [q.model_dump(mode='json') for q in e.evidence]) for e in graph.links]


def _audit(db, current, batch, action, target, details):
    db.add(AuditLog(workspace_id=current.workspace_id, actor_id=current.profile.id, action=action,
                    target_type=target.__tablename__, target_id=target.id,
                    after_json={'source_id': str(batch.source_id), 'batch_id': str(batch.id), **details}))


def persist_extraction(db: Session, current: Identity, raw: str, payload: str | bytes,
                       *, base_batch_id: UUID | None = None) -> ExtractionBatch:
    """Publish a complete wire response. Only an explicit current base creates another generation."""
    _member(db, current)
    graph = validate_extraction(raw, payload)
    digest = sha256(raw.encode()).hexdigest()
    with db.begin_nested():
        # Same lock order as V1 capture; the first insert also needs serialization.
        db.execute(select(Workspace.id).where(Workspace.id == current.workspace_id).with_for_update())
        source = db.scalar(select(SourceItem).where(SourceItem.workspace_id == current.workspace_id,
                           SourceItem.source_type == 'text', SourceItem.content_hash == digest).with_for_update())
        if source is None:
            if base_batch_id is not None:
                raise HTTPException(409, 'stale_extraction')
            source = SourceItem(id=uuid4(), workspace_id=current.workspace_id, source_type='text',
                                title=raw.strip().splitlines()[0][:80], raw_text=raw, content_hash=digest,
                                processing_status='completed', source_protocol=2, created_by=current.profile.id, created_at=utcnow())
            db.add(source)
            db.flush()
            generation = 1
        else:
            latest = _latest(db, source.id)
            if latest is None and source.source_protocol != 2:
                raise HTTPException(409, 'protocol_mismatch')
            if source.raw_text != raw:
                raise HTTPException(409, 'source_text_mismatch')
            if latest and base_batch_id is None:
                if not _matches_publication(db, latest, graph):
                    raise HTTPException(409, 'explicit_reextraction_required')
                return latest
            if (latest.id if latest else None) != base_batch_id:
                raise HTTPException(409, 'stale_extraction')
            generation = latest.generation + 1 if latest else 1

        batch = ExtractionBatch(source_id=source.id, generation=generation, raw_text=raw, created_by=current.profile.id)
        db.add(batch)
        db.flush()
        ids = {}
        for position, located in enumerate(graph.items):
            node = located.proposal
            ids[node.id] = uuid4()
            db.add(CandidateItem(id=ids[node.id], batch_id=batch.id, local_id=node.id, kind=node.kind,
                                 position=position, proposal=node.model_dump(mode='json'),
                                 evidence=[q.model_dump(mode='json') for q in located.evidence]))
        db.flush()
        for position, located in enumerate(graph.links):
            edge = located.proposal
            db.add(CandidateLink(batch_id=batch.id, position=position, from_id=ids[edge.source],
                                 to_id=ids[edge.target], relation=edge.relation,
                                 evidence=[q.model_dump(mode='json') for q in located.evidence]))
        _audit(db, current, batch, 'extracted_v2', batch, {'generation': generation})
    return batch


def _scope(db, current, batch_id, *, write):
    _member(db, current)
    query = select(SourceItem).join(ExtractionBatch).where(
        ExtractionBatch.id == batch_id, SourceItem.workspace_id == current.workspace_id)
    source = db.scalar(query.with_for_update(of=SourceItem, read=not write))
    if source is None:
        raise HTTPException(404, '提取批次不存在')
    if write and _latest(db, source.id).id != batch_id:
        raise HTTPException(409, 'historical_read_only')
    return db.get(ExtractionBatch, batch_id)


def _rows(db, model, batch_id):
    return db.scalars(select(model).where(model.batch_id == batch_id).order_by(model.position)
                      .execution_options(populate_existing=True)).all()


def read_extraction(db: Session, current: Identity, batch_id: UUID):
    batch = _scope(db, current, batch_id, write=False)
    return {**view(batch), 'items': [view(row) for row in _rows(db, CandidateItem, batch.id)],
            'links': [view(row) for row in _rows(db, CandidateLink, batch.id)]}


def unresolved_dates(items, links):
    """Return the dates whose ownership still needs a decision for each task."""
    tasks = {i.id for i in items.values() if i.kind == 'task' and i.state != 'rejected'}
    unresolved = {tid: [] for tid in tasks}
    for fact in items.values():
        if fact.kind != 'date' or fact.state == 'rejected' or date_excluded(fact):
            continue
        time = fact.proposal['time']
        if time['tense'] == 'historical' or time['role'] not in ('deadline', 'unknown'):
            continue
        states = {e.to_id: e.state for e in links if e.from_id == fact.id
                  and e.relation == 'applies_to' and e.to_id in tasks}
        pending = {tid for tid, state in states.items() if state == 'pending'}
        if 'accepted' not in states.values() and (not pending or 'rejected' in states.values()):
            # An exclusion is local. If every target was rejected the source-wide
            # decision still requires an explicit human confirmation.
            pending.update(tasks.difference(states))
            if not pending:
                pending = tasks
        for tid in pending:
            unresolved[tid].append(str(fact.id))
    return unresolved


def accepted_qualifiers(items, links):
    """Group reviewed qualifier edges by their constraint; task adoption is checked separately."""
    qualifiers = {}
    for edge in links:
        if edge.relation == 'qualified_by' and edge.state == 'accepted' and items[edge.to_id].state == 'accepted':
            qualifiers.setdefault(edge.from_id, []).append(edge)
    return qualifiers


def reviewed_questions(db, batch, task, items, links, qualifiers):
    """Walk incoming questions once per target. Each answer belongs to a specific edge."""
    roots = [task.id]
    incoming = {}
    for edge in links:
        fact = items[edge.from_id]
        if edge.state == 'rejected' or fact.state == 'rejected':
            continue
        if edge.relation == 'questions':
            incoming.setdefault(edge.to_id, []).append(edge)
        elif (edge.relation == 'applies_to' and edge.to_id == task.id and edge.state == fact.state == 'accepted'
              and not date_excluded(fact)):
            roots.append(fact.id)
            roots.extend(q.to_id for q in qualifiers.get(fact.id, []))

    active, visited = set(), set()
    answers, issues = [], {}

    def visit(target):
        if target in active:
            issues.setdefault('question_cycle', set()).add(str(target))
            return
        if target in visited:
            return
        active.add(target)
        for edge in incoming.get(target, ()):
            question = items[edge.from_id]
            answer = question_answer(edge, items)
            if not answer:
                issues.setdefault('clarification_required', set()).add(str(question.id))
            else:
                try:
                    evidence = answer_evidence(db, batch, edge, question, snapshot=True)
                except HTTPException as error:
                    if error.status_code != 409:
                        raise
                    issues.setdefault(error.detail, set()).add(str(question.id))
                else:
                    answers.append({**answer, **evidence})
            if edge.state == question.state == 'accepted':
                visit(question.id)
        active.remove(target)
        visited.add(target)

    for root in roots:
        visit(root)
    if issues:
        reason = 'question_cycle' if 'question_cycle' in issues else next(iter(issues))
        return [], {'kind': 'ambiguity', 'reason': reason, 'fact_ids': sorted(issues[reason])}
    return answers, None


def _task_basis(db, batch, task, time_decision):
    """Only direct, individually adopted facts enter the task snapshot."""
    items = {item.id: item for item in _rows(db, CandidateItem, batch.id)}
    links = _rows(db, CandidateLink, batch.id)
    qualifiers = accepted_qualifiers(items, links)
    unresolved = unresolved_dates(items, links).get(task.id, [])
    if unresolved:
        if any(e.to_id == task.id and e.relation == 'applies_to' and e.state == 'pending'
               and str(e.from_id) in unresolved for e in links):
            raise HTTPException(409, 'date_link_review_required')
        raise HTTPException(409, 'unassigned_date')

    adopted = []
    deadlines = []
    for link in links:
        if link.to_id != task.id or link.state == 'rejected':
            continue
        fact = items[link.from_id]
        if fact.state == 'rejected' or date_excluded(fact):
            continue
        if link.relation != 'applies_to':
            continue
        if link.state != 'accepted' or fact.state != 'accepted':
            raise HTTPException(409, 'review_required')
        adopted_qualifiers = [{'link': view(edge), 'fact': view(items[edge.to_id])}
                              for edge in qualifiers.get(fact.id, [])]
        qualifier_evidence = [q for pair in adopted_qualifiers
                              for owner in pair.values() for q in owner['evidence']]
        if unresolved_evidence(fact.evidence + link.evidence + qualifier_evidence):
            raise HTTPException(409, 'ambiguous_evidence')
        # Qualifiers preserve the reviewed context of a constraint, never a task time.
        adopted.append({'link': view(link), 'fact': view(fact), 'qualifiers': adopted_qualifiers})
        if fact.kind == 'date':
            time = fact.proposal['time']
            if time['tense'] == 'historical':
                raise HTTPException(409, 'historical_date')
            if time['role'] in ('deadline', 'unknown'):
                deadlines.append((fact, link))

    answers, issue = reviewed_questions(db, batch, task, items, links, qualifiers)
    if issue:
        raise HTTPException(409, issue['reason'])
    if window_issue(task.id, items, links):
        raise HTTPException(409, 'clarification_required')
    due_at = None
    deadline_status = 'unmentioned'
    if deadlines:
        fact, link = deadlines[0]
        if len(deadlines) > 1:
            for candidate, _ in deadlines:
                t = candidate.proposal['time']
                if t['strength'] == 'preference':
                    continue
                if (t['role'] != 'deadline' or t['tense'] != 'current' or t['bound'] not in ('upper', 'lower')
                        or (t['bound'] == 'lower' and t['strength'] != 'mandatory')
                        or not boundary(t['raw'])):
                    raise HTTPException(409, 'clarification_required')
            if time_decision is None:
                raise HTTPException(409, 'confirmed_time_required')
            chosen = next((pair for pair in deadlines if pair[1].id == time_decision.link_id), None)
            if chosen is None:
                raise HTTPException(422, 'invalid_time_target')
            fact, link = chosen
        time = fact.proposal['time']
        if time['tense'] != 'current' or time['role'] != 'deadline':
            raise HTTPException(409, 'clarification_required')
        if time['bound'] == 'no_deadline':
            deadline_status = 'explicit_none'
        elif (time_decision is None and (task.clarification or {}).get('state') == 'deferred'
              and task.clarification.get('link_id') == str(link.id) and precision_only(time)):
            deadline_status = 'deferred'
        else:
            if time['bound'] == 'lower':
                raise HTTPException(409, 'clarification_required')
            if time_decision is None:
                raise HTTPException(409, 'confirmed_time_required')
            if (time_decision.candidate_task_id, time_decision.date_id, time_decision.link_id) != (
                task.id, fact.id, link.id
            ):
                raise HTTPException(422, 'invalid_time_target')
            try:
                zone = ZoneInfo(time_decision.timezone)
            except (ZoneInfoNotFoundError, ValueError):
                raise HTTPException(422, 'invalid_timezone')
            if time['form'] == 'relative' and time_decision.reference_time is None:
                raise HTTPException(422, 'reference_time_required')
            due_at = time_decision.confirmed_time
            for pair in adopted:
                bound = pair['fact']['proposal'].get('time')
                if (bound and bound['strength'] == 'mandatory'
                        and bound['tense'] == 'current'
                        and bound['role'] != 'start' and bound['bound'] in ('upper', 'lower')
                        and not permits_confirmation(bound, due_at, zone, time_decision.reference_time)):
                    raise HTTPException(422, 'outside_delivery_window')
            deadline_status = 'specified'
    if time_decision is not None and due_at is None:
        raise HTTPException(422, 'invalid_time_target')
    return adopted, deadline_status, due_at, answers


def answer_evidence(db, batch, edge, question, *, snapshot=False):
    """Freeze the evidence actually used now; the recorded answer remains immutable."""
    if edge.state != 'accepted' or question.state != 'accepted':
        raise HTTPException(409, 'clarification_required')
    events = db.scalars(select(AuditLog).where(
        AuditLog.target_id.in_([edge.id, question.id]), AuditLog.after_json['batch_id'].astext == str(batch.id),
        AuditLog.after_json['source_id'].astext == str(batch.source_id)
    ).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())).all()
    answer_event = next((e for e in events if e.action == 'answer_question' and e.target_id == edge.id
                         and e.target_type == edge.__tablename__), None)
    if snapshot and answer_event is None:
        raise HTTPException(409, 'missing_answer_audit')

    def evidence(owner):
        frozen = []
        if not owner.evidence:
            raise HTTPException(409, 'ambiguous_evidence')
        for index, q in enumerate(owner.evidence):
            spans = q['spans']
            span = q.get('selected_span') if len(spans) != 1 else spans[0]
            if (not span or span not in spans or not 0 <= span[0] < span[1] <= len(batch.raw_text)
                    or batch.raw_text[span[0]:span[1]] != q['quote']):
                raise HTTPException(409, 'ambiguous_evidence')
            audit = answer_event
            if len(spans) > 1:
                version = q.get('version', 0)
                event_id = q.get('selection_event_id')
                # Legacy, unversioned choices also have an audit event but no stored event ID.
                if type(version) is not int or version < 0 or bool(event_id) != (version > 0):
                    raise HTTPException(409, 'missing_evidence_audit')
                audit = next((e for e in events if e.action == 'choose_evidence' and e.target_id == owner.id
                              and e.after_json.get('index') == index and e.after_json.get('selected_span') == span
                              and e.target_type == owner.__tablename__ and e.after_json.get('quote') == q['quote']
                              and e.after_json.get('version', 0) == version
                              and (not event_id or str(e.id) == event_id)), None)
                if audit is None:
                    raise HTTPException(409, 'missing_evidence_audit')
            frozen.append({**q, 'selected_span': span, 'needs_clarification': False,
                           'evidence_id': f'{owner.__tablename__}/{owner.id}/{index}',
                           'version': q.get('version', 0), **({'audit_id': str(audit.id)} if audit else {})})
        return frozen

    result = {'evidence': evidence(edge), 'question_evidence': evidence(question)}
    if snapshot:
        result.update(snapshot_version=2, source_id=str(batch.source_id), batch_id=str(batch.id),
                      generation=batch.generation, answer_event_id=str(answer_event.id))
    return result


def unresolved_evidence(passages):
    return any(q['needs_clarification'] and not q.get('selected_span') for q in passages)


def _confirm_task(db, current, batch, row, time_decision, distinct_task):
    if unresolved_evidence(row.evidence):
        raise HTTPException(409, 'ambiguous_evidence')
    if batch.generation > 1 and not distinct_task:
        prior = select(CandidateItem.id).join(ExtractionBatch).where(
            ExtractionBatch.source_id == batch.source_id, ExtractionBatch.generation < batch.generation,
            CandidateItem.kind == 'task', CandidateItem.state != 'pending').limit(1)
        if db.scalar(prior):
            raise HTTPException(409, 'confirm_distinct_task')
    adopted, deadline_status, due_at, answers = _task_basis(db, batch, row, time_decision)
    task = Task(workspace_id=current.workspace_id, created_by=current.profile.id,
                title=row.reviewed_text or row.proposal['text'], due_at=due_at)
    db.add(task)
    db.flush()
    row.task_id = task.id
    row.confirmation = {
        'id': str(batch.source_id), 'quote': row.evidence[0]['quote'], 'batch_id': str(batch.id),
        'generation': batch.generation, 'candidate_id': str(row.id), 'task_id': str(task.id),
        'evidence': row.evidence, 'adopted': adopted, 'deadline_status': deadline_status,
        'time_decision': time_decision.model_dump(mode='json') if time_decision else None,
        'distinct_task': distinct_task,
        'clarification': row.clarification,
        'answers': answers,
    }
    record_change(db, current, task, 'create', after={**view(task), 'inbox_source': row.confirmation})


def _decide(db, current, batch_id, model, target_id, state, time_decision=None, distinct_task=False):
    with db.begin_nested():
        batch = _scope(db, current, batch_id, write=True)
        row = db.scalar(select(model).where(model.id == target_id, model.batch_id == batch.id)
                        .execution_options(populate_existing=True))
        if row is None:
            raise HTTPException(404, '候选或关联不存在')
        creating = isinstance(row, CandidateItem) and row.kind == 'task' and state == 'accepted'
        if (time_decision or distinct_task) and not creating:
            raise HTTPException(422, 'invalid_task_decision')
        if row.state != 'pending':
            if row.state != state:
                raise HTTPException(409, 'already_reviewed')
            if creating:
                original = row.confirmation
                clock = time_decision.model_dump(mode='json') if time_decision else None
                if original['time_decision'] != clock or original['distinct_task'] != distinct_task:
                    raise HTTPException(409, 'already_reviewed')
            return row
        if (model is CandidateLink and state == 'accepted' and row.relation == 'applies_to'
                and date_excluded(db.get(CandidateItem, row.from_id))):
            raise HTTPException(409, '日期已确认不适用于本批次任务')
        if creating:
            _confirm_task(db, current, batch, row, time_decision, distinct_task)
        row.state = state
        row.reviewed_by = current.profile.id
        row.reviewed_at = utcnow()
        _audit(db, current, batch, 'review_' + state, row,
               {'before': 'pending', 'after': state, 'evidence': row.evidence})
    return row


def review_item(db: Session, current: Identity, batch_id: UUID, decision: ItemDecision, *,
                time_decision: ConfirmTime | None = None, distinct_task: bool = False) -> CandidateItem:
    decision = ItemDecision.model_validate(decision.model_dump())
    if not isinstance(distinct_task, bool):
        raise HTTPException(422, 'invalid_distinct_task')
    if time_decision is not None:
        time_decision = ConfirmTime.model_validate(time_decision.model_dump())
    return _decide(db, current, batch_id, CandidateItem, decision.item_id, decision.state,
                   time_decision, distinct_task)


def review_link(db: Session, current: Identity, batch_id: UUID, decision: LinkDecision) -> CandidateLink:
    decision = LinkDecision.model_validate(decision.model_dump())
    return _decide(db, current, batch_id, CandidateLink, decision.link_id, decision.state)
