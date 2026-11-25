import json
import os
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from queue import Queue
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, event, func, select, text
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal, engine
from app.core.permissions import Identity
from app.models import AuditLog, AuthSession, CandidateItem, CandidateLink, ExtractionBatch, Profile, SourceItem, Task, TaskEvent
from app.schemas.inbox_v2 import ConfirmTime, ItemDecision, LinkDecision
from app.models import Workspace, WorkspaceMember
from app.models.work import utcnow
from app.services import inbox_v2 as inbox
from conftest import register


CASES = {c['id']: c for c in json.loads((Path(__file__).parent / 'fixtures/inbox_v2_cases.json')
                                        .read_text(encoding='utf-8'))}


def actor(client, db, email='review@example.test'):
    uid = UUID(register(client, email)['id'])
    return Identity(db.get(Profile, uid), db.scalar(select(AuthSession).where(AuthSession.user_id == uid)))


def publish(db, user, case='H', **kwargs):
    example = CASES[case]
    return inbox.persist_extraction(db, user, example['raw'], json.dumps(example['proposal']), **kwargs)


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_atomic_graph_versions_and_verbatim_evidence(client, db):
    user = actor(client, db)
    first = publish(db, user)
    assert publish(db, user).id == first.id
    second = publish(db, user, base_batch_id=first.id)
    assert second.source_id == first.source_id and second.generation == 2
    for batch in [first, second]:
        graph = inbox.read_extraction(db, user, batch.id)
        assert graph['raw_text'] == CASES['H']['raw']
        assert len(graph['items']) == 3 and len(graph['links']) == 2
        for row in graph['items'] + graph['links']:
            assert row['state'] == 'pending'
            for passage in row['evidence']:
                assert all(graph['raw_text'][a:b] == passage['quote'] for a, b in passage['spans'])
    assert count(db, Task) == 0
    with pytest.raises(HTTPException, match='stale_extraction'):
        publish(db, user, base_batch_id=first.id)
    assert count(db, ExtractionBatch) == 2


def test_invalid_or_zero_task_extraction(client, db):
    user = actor(client, db)
    case = CASES['H']
    for changes in [{'state': 'accepted'}, {'evidence': ['absent']}]:
        proposal = deepcopy(case['proposal'])
        proposal['links'][-1].update(changes)
        with pytest.raises(ValueError):
            inbox.persist_extraction(db, user, case['raw'], json.dumps(proposal))
    assert count(db, SourceItem) == count(db, ExtractionBatch) == count(db, CandidateItem) == 0
    batch = publish(db, user, 'Q2')
    assert len(inbox.read_extraction(db, user, batch.id)['items']) == 2
    assert count(db, CandidateLink) == count(db, Task) == 0


def graph_ids(db, batch):
    items = {r.local_id: r.id for r in db.scalars(select(CandidateItem).where(CandidateItem.batch_id == batch.id))}
    links = list(db.scalars(select(CandidateLink.id).where(CandidateLink.batch_id == batch.id)
                            .order_by(CandidateLink.position)))
    return items, links


def decide(db, user, batch, item_id, state='accepted', **kwargs):
    return inbox.review_item(db, user, batch.id, ItemDecision(item_id=item_id, state=state), **kwargs)


def link(db, user, batch, link_id, state='accepted'):
    return inbox.review_link(db, user, batch.id, LinkDecision(link_id=link_id, state=state))


@pytest.mark.parametrize('first', ['item', 'link'])
def test_shared_fact_decisions_are_independent(client, db, first):
    user = actor(client, db)
    batch = publish(db, user)
    items, links = graph_ids(db, batch)
    if first == 'item':
        decide(db, user, batch, items['c1'])
        assert [db.get(CandidateLink, k).state for k in links] == ['pending', 'pending']
        link(db, user, batch, links[0])
    else:
        link(db, user, batch, links[0])
        assert db.get(CandidateItem, items['c1']).state == 'pending'
        with pytest.raises(HTTPException, match='review_required'):
            decide(db, user, batch, items['t1'])
        decide(db, user, batch, items['c1'])
    confirmed = decide(db, user, batch, items['t1'])
    assert [e['link']['id'] for e in confirmed.confirmation['adopted']] == [str(links[0])]
    assert db.get(CandidateLink, links[1]).state == 'pending'
    link(db, user, batch, links[1], 'rejected')
    decide(db, user, batch, items['t2'], 'rejected')
    assert db.get(CandidateItem, items['c1']).state == db.get(CandidateLink, links[0]).state == 'accepted'
    assert confirmed.state == 'accepted' and count(db, Task) == 1
    with pytest.raises(HTTPException, match='already_reviewed'):
        link(db, user, batch, links[1])
    with pytest.raises(HTTPException, match='already_reviewed'):
        decide(db, user, batch, items['t2'])


def test_scope_kind_and_version_checks(client, db):
    user = actor(client, db)
    first = publish(db, user)
    other = actor(client, db, 'other@example.test')
    items, edges = graph_ids(db, first)
    for attempt in [lambda: inbox.read_extraction(db, other, first.id),
                    lambda: decide(db, other, first, items['c1']),
                    lambda: link(db, other, first, edges[0]),
                    lambda: link(db, user, first, items['c1']),
                    lambda: decide(db, user, first, edges[0])]:
        with pytest.raises(HTTPException) as exc:
            attempt()
        assert exc.value.status_code == 404
    second = publish(db, user, base_batch_id=first.id)
    for attempt in [lambda: decide(db, user, second, items['c1']), lambda: link(db, user, second, edges[0])]:
        with pytest.raises(HTTPException) as exc:
            attempt()
        assert exc.value.status_code == 404
    second_items, _ = graph_ids(db, second)
    with pytest.raises(IntegrityError) as error, db.begin_nested():
        db.add(CandidateLink(batch_id=second.id, position=2, from_id=items['c1'], to_id=second_items['t1'],
                             relation='applies_to', evidence=[]))
        db.flush()
    assert error.value.orig.sqlstate == '23503'  # The batch-qualified endpoint FK rejected the edge.
    with pytest.raises(HTTPException, match='historical_read_only'):
        decide(db, user, first, items['c1'])
    assert all(r['state'] == 'pending' for r in inbox.read_extraction(db, user, first.id)['items'])


def test_source_trace_replay_and_deleted_task(client, db):
    user = actor(client, db)
    batch = publish(db, user, 'F')
    items, _ = graph_ids(db, batch)
    row = decide(db, user, batch, items['t1'])
    tid = row.task_id
    assert decide(db, user, batch, items['t1']).task_id == tid
    assert count(db, TaskEvent) == 1
    assert count(db, AuditLog) == 3  # publication, task creation, candidate review
    assert client.get(f'/api/tasks/{tid}').json()['source'] == row.confirmation
    assert row.confirmation['evidence'][0]['quote'] in batch.raw_text
    assert client.post(f'/api/inbox/{batch.source_id}/extract').status_code == 409
    assert client.post(f'/api/inbox/{batch.source_id}/items/{row.id}/review',
                       json={'state': 'accepted', 'text': 'duplicate'}).status_code == 409
    assert client.delete(f'/api/tasks/{tid}').status_code == 204
    replay = decide(db, user, batch, items['t1'])
    assert replay.task_id is None and replay.confirmation['task_id'] == str(tid)
    assert count(db, Task) == 0
    new = publish(db, user, 'F', base_batch_id=batch.id)
    with pytest.raises(HTTPException, match='confirm_distinct_task'):
        decide(db, user, new, graph_ids(db, new)[0]['t1'])
    assert inbox.read_extraction(db, user, batch.id)['items'][0]['confirmation'] == row.confirmation


def test_late_review_failure_rolls_back_task_event_and_state(client, db):
    user = actor(client, db)
    batch = publish(db, user, 'F')
    cid = graph_ids(db, batch)[0]['t1']
    def fail(mapper, conn, target):
        if target.action == 'review_accepted':
            raise RuntimeError('injected audit failure')
    event.listen(AuditLog, 'before_insert', fail)
    try:
        with pytest.raises(RuntimeError, match='injected audit failure'):
            decide(db, user, batch, cid)
    finally:
        event.remove(AuditLog, 'before_insert', fail)
    assert count(db, Task) == count(db, TaskEvent) == 0
    assert count(db, AuditLog) == 1
    row = db.get(CandidateItem, cid)
    assert (row.state, row.reviewed_by, row.task_id, row.confirmation) == ('pending', None, None, None)
    assert decide(db, user, batch, cid).task_id is not None


def test_changed_payload_requires_explicit_version_and_legacy_is_preserved(client, db):
    user = actor(client, db)
    initial = publish(db, user, 'F')
    case = CASES['F']
    split = json.dumps(case['alternatives'][0]['proposal'])
    with pytest.raises(HTTPException, match='explicit_reextraction_required'):
        inbox.persist_extraction(db, user, case['raw'], split)
    second = inbox.persist_extraction(db, user, case['raw'], split, base_batch_id=initial.id)
    assert len(inbox.read_extraction(db, user, second.id)['items']) == 2
    raw = CASES['A1']['raw']
    sid = client.post('/api/inbox', json={'raw_text': raw}).json()['id']
    with pytest.raises(HTTPException, match='protocol_mismatch'):
        publish(db, user, 'A1')
    assert client.get(f'/api/inbox/{sid}').json()['processing_status'] == 'pending'


def test_deadline_requires_human_time_and_exact_reviewed_edge(client, db):
    user = actor(client, db)
    case = CASES['C']
    proposal = deepcopy(case['proposal'])
    proposal['items'][2]['time']['action'] = '交终稿'
    batch = inbox.persist_extraction(db, user, case['raw'], json.dumps(proposal))
    items, edges = graph_ids(db, batch)
    now = datetime(2026, 11, 24, tzinfo=timezone.utc)
    due = datetime(2026, 11, 25, 9, tzinfo=timezone.utc)
    clock = ConfirmTime(candidate_task_id=items['t1'], date_id=items['d1'], link_id=edges[0],
                        decision='confirm_time', confirmed_time=due, timezone='Asia/Shanghai', reference_time=now)
    decide(db, user, batch, items['d1'])
    with pytest.raises(HTTPException, match='review_required'):
        decide(db, user, batch, items['t1'], time_decision=clock)
    link(db, user, batch, edges[0])
    with pytest.raises(HTTPException, match='confirmed_time_required'):
        decide(db, user, batch, items['t1'])
    with pytest.raises(HTTPException, match='invalid_time_target'):
        decide(db, user, batch, items['t1'], time_decision=clock.model_copy(update={'link_id': edges[1]}))
    confirmed = decide(db, user, batch, items['t1'], time_decision=clock)
    assert db.get(Task, confirmed.task_id).due_at == due
    assert confirmed.confirmation['time_decision']['link_id'] == str(edges[0])
    assert db.get(CandidateItem, items['t2']).state == 'pending'


@pytest.mark.parametrize('historical', [False, True], ids=['unknown-event', 'indirect-history'])
def test_event_and_indirect_dates_cannot_assign_deadline(client, db, historical):
    user = actor(client, db)
    raw = '会议日期周五。请整理报告，须引用会议安排。'
    def item(key, kind, quote):
        return {'id': key, 'kind': kind, 'text': quote, 'evidence': [quote]}
    def edge(src, dest, kind):
        return {'from': src, 'to': dest, 'relation': kind, 'evidence': [raw]}
    date = item('d', 'date', '周五')
    date['time'] = {'raw': '周五', 'role': 'deadline' if historical else 'event',
                    'tense': 'historical' if historical else 'unknown', 'form': 'relative', 'action': '整理报告'}
    nodes = [date, item('t', 'task', '请整理报告')]
    if historical:
        nodes.append(item('c', 'constraint', '须引用会议安排'))
        relations = [edge('c', 'd', 'qualified_by'), edge('c', 't', 'applies_to')]
    else:
        nodes.append(item('b', 'background', '会议日期周五'))
        relations = [edge('d', 'b', 'context_of'), edge('d', 't', 'applies_to')]
    batch = inbox.persist_extraction(db, user, raw, json.dumps({'items': nodes, 'links': relations}))
    items, links = graph_ids(db, batch)
    for key, cid in items.items():
        if key != 't':
            decide(db, user, batch, cid)
    for lid in links:
        link(db, user, batch, lid)
    result = decide(db, user, batch, items['t'])
    assert db.get(Task, result.task_id).due_at is None
    assert [x['link']['id'] for x in result.confirmation['adopted']] == [str(links[1])]
    qualifiers = result.confirmation['adopted'][0]['qualifiers']
    if historical:
        assert qualifiers[0]['link']['id'] == str(links[0])
        assert qualifiers[0]['fact']['proposal']['time']['tense'] == 'historical'
    else:
        assert qualifiers == []


@pytest.mark.parametrize('case', ['J', 'K', 'M'])
def test_unassigned_explicit_none_and_competing_mandatory_windows(client, db, case):
    user = actor(client, db)
    batch = publish(db, user, case)
    items, links = graph_ids(db, batch)
    if case == 'J':
        with pytest.raises(HTTPException, match='unassigned_date'):
            decide(db, user, batch, items['t1'])
    else:
        for key, cid in items.items():
            if key.startswith('d'):
                decide(db, user, batch, cid)
        for lid in links:
            link(db, user, batch, lid)
        if case == 'K':
            row = decide(db, user, batch, items['t1'])
            assert row.confirmation['deadline_status'] == 'explicit_none'
            assert db.get(Task, row.task_id).due_at is None
        else:
            with pytest.raises(HTTPException, match='clarification_required'):
                decide(db, user, batch, items['t1'])
            assert decide(db, user, batch, items['t2']).task_id is not None


def test_concurrent_confirmation_waits_and_replays_one_task():
    # Two real commits are needed: opt in only after the runner has identified a disposable database.
    expected_db = os.environ.get('LOOPMATE_TEST_DATABASE')
    cluster = os.environ.get('LOOPMATE_TEST_CLUSTER')
    if not (cluster and expected_db):
        pytest.skip('requires independently verified PostgreSQL test database')
    assert engine.url.host == '127.0.0.1' and engine.url.port != 5432 and engine.url.database == expected_db
    uid, wid = uuid4(), uuid4()
    def identity(db):
        return Identity(db.get(Profile, uid), AuthSession(user_id=uid, workspace_id=wid))
    with SessionLocal.begin() as db:
        assert db.execute(text('SELECT system_identifier::text, current_database() FROM pg_control_system()')).one() == (
            cluster, expected_db)
        now = utcnow()
        db.add(Profile(id=uid, display_name='concurrency', timezone='UTC', created_at=now, updated_at=now))
        db.flush()
        db.add(Workspace(id=wid, owner_id=uid, name='concurrency', created_at=now, updated_at=now))
        db.flush()
        db.add(WorkspaceMember(user_id=uid, workspace_id=wid, joined_at=now, role='owner'))
        db.flush()
        batch = publish(db, identity(db), 'F')
        bid, cid = batch.id, graph_ids(db, batch)[0]['t1']
    decision = ItemDecision(item_id=cid, state='accepted')
    waiting = Queue()
    def retry():
        with SessionLocal.begin() as db:
            waiting.put(db.scalar(select(func.pg_backend_pid())))
            return inbox.review_item(db, identity(db), bid, decision).task_id
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with SessionLocal.begin() as db:
                task_id = inbox.review_item(db, identity(db), bid, decision).task_id
                holder = db.scalar(select(func.pg_backend_pid()))
                future = pool.submit(retry)
                pid = waiting.get(timeout=5)
                until = monotonic() + 2
                while holder not in db.scalar(select(func.pg_blocking_pids(pid))):
                    assert monotonic() < until, 'concurrent reviewer did not wait on the transaction'
                    sleep(0.01)
            assert future.result(timeout=5) == task_id
        with SessionLocal.begin() as db:
            assert db.scalars(select(Task.id).where(Task.workspace_id == wid)).all() == [task_id]
            assert len(db.scalars(select(TaskEvent.id).where(TaskEvent.task_id == task_id)).all()) == 1
            assert len(db.scalars(select(AuditLog.id).where(AuditLog.target_id == cid)).all()) == 1
    finally:
        # Only the UUIDs created and committed by this test, in FK order.
        with SessionLocal.begin() as db:
            db.execute(delete(AuditLog).where(AuditLog.workspace_id == wid))
            db.execute(delete(CandidateItem).where(CandidateItem.batch_id == bid))
            db.execute(delete(ExtractionBatch).where(ExtractionBatch.id == bid))
            db.execute(delete(Task).where(Task.workspace_id == wid))
            db.execute(delete(SourceItem).where(SourceItem.workspace_id == wid))
            db.execute(delete(WorkspaceMember).where(WorkspaceMember.workspace_id == wid))
            db.execute(delete(Workspace).where(Workspace.id == wid))
            db.execute(delete(Profile).where(Profile.id == uid))
