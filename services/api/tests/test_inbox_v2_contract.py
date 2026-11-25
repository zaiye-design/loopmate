"""Offline tests. Run with pytest --noconftest to omit V1's database fixtures."""
import json
from hashlib import sha256
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas.inbox_v2 import (
    MAX_ITEMS, MAX_JSON_BYTES, MAX_LINKS, MAX_QUOTES, MAX_SOURCE, ConfirmTime, DeferDate,
    ItemDecision, LinkDecision, ModelExtraction, TaskDeadline,
)
from app.services.inbox_v2_validation import validate_extraction

CASES = json.loads((Path(__file__).parent / 'fixtures/inbox_v2_cases.json').read_text(encoding='utf-8'))
BY_ID = {case['id']: case for case in CASES}
ANNOTATED_GRAPHS = [pytest.param(case, id=case['id']) for case in CASES] + [
    pytest.param({'raw': case['raw'], **variant}, id=f"{case['id']}-{variant['name']}")
    for case in CASES for variant in case.get('alternatives', [])
]
QUALITY_FIELDS = {'node_kinds', 'edges', 'date_semantics'}


def validate(raw, proposal):
    return validate_extraction(raw, json.dumps(proposal, ensure_ascii=False))


def item(name, kind, quote):
    return {'id': name, 'kind': kind, 'text': quote, 'evidence': [quote]}


def edge(source, target, relation, quote):
    return {'from': source, 'to': target, 'relation': relation, 'evidence': [quote]}


def test_corpus_inventory():
    assert [case['id'] for case in CASES] == ['A1', 'A2', *'BCDEFGHIJKLMN', 'Q1', 'Q2', 'Q3']
    assert len({case['raw'] for case in CASES}) == 18
    # Pinned to the 15 design inputs followed by the three original review inputs.
    digest = sha256('\n'.join(case['raw'] for case in CASES).encode()).hexdigest()
    assert digest == '7eabb07c31dceacdbbbad0a4c6e70b5446012b984a261fa49c71157f843c8850'
    assert all(case['forbidden'] and case['expected']['meaning'] for case in CASES)
    f = BY_ID['F']
    assert [graph['expected']['task_count'] for graph in [f, *f['alternatives']]] == [1, 2]
    failures = [bad['fails'] for case in CASES for bad in case['forbidden']]
    assert len(failures) == 43
    assert set(failures) == QUALITY_FIELDS | {'extra_forbidden', 'historical_date'}


@pytest.mark.parametrize('case', ANNOTATED_GRAPHS)
def test_annotated_example(case):
    raw = case['raw']
    result = validate(raw, case['proposal'])
    count = sum(item.proposal.kind == 'task' for item in result.items)
    assert count == case['expected']['task_count']
    nodes = [item.proposal for item in result.items]
    assert [n.text for n in nodes if n.kind == 'task'] == case['expected']['example_actions']
    assert [n.time.raw for n in nodes if n.kind == 'date'] == case['expected']['date_words']
    edges = [link.proposal for link in result.links]
    assert sorted(f'{p.source} {p.relation} {p.target}' for p in edges) == sorted(case['expected']['edges'])
    for owner in [*result.items, *result.links]:
        assert owner.proposal.evidence == [part.quote for part in owner.evidence]
        for part in owner.evidence:
            assert all(raw[start:end] == part.quote for start, end in part.spans)
    assert all(link.state == 'pending' for link in result.links)
    # The wire format survives nesting and uses "from"/"to" in JSON.
    graph = ModelExtraction.model_validate(case['proposal'])
    assert validate_extraction(raw, graph.model_dump_json(by_alias=True)) == result


@pytest.mark.parametrize(('case_id', 'node_id', 'role', 'tense', 'form', 'bound'), [
    ('D', 'd1', 'deadline', 'historical', 'absolute', 'upper'),
    ('D', 'd2', 'deadline', 'current', 'relative', 'upper'),
    ('E', 'd2', 'event', 'current', 'relative', 'lower'),
    ('I', 'd1', 'event', 'historical', 'relative', 'unknown'),
    ('I', 'd2', 'start', 'current', 'relative', 'point'),
    ('K', 'd1', 'deadline', 'current', 'unknown', 'no_deadline'),
])
def test_time_dimensions(case_id, node_id, role, tense, form, bound):
    case = BY_ID[case_id]
    graph = validate(case['raw'], case['proposal'])
    fact = next(item.proposal.time for item in graph.items if item.proposal.id == node_id)
    assert (fact.role, fact.tense, fact.form, fact.bound) == (role, tense, form, bound)


def test_unknown_time_and_unassigned_date_are_preserved():
    case = BY_ID['J']
    graph = validate(case['raw'], case['proposal'])
    assert not any(link.proposal.relation == 'applies_to' for link in graph.links)
    assert graph.items[1].proposal.time.raw == '周五之前'
    assert graph.items[1].proposal.time.reference_raw is None
    assert graph.items[1].proposal.time.timezone_raw is None


@pytest.mark.parametrize(('case_id', 'kinds'), [
    ('A1', ['background']), ('B', ['background']), ('G', ['ambiguity']),
    ('Q2', ['background', 'background']),
])
def test_background_is_not_a_constraint_and_uncertainty_stays_explicit(case_id, kinds):
    case = BY_ID[case_id]
    graph = validate(case['raw'], case['proposal'])
    assert [item.proposal.kind for item in graph.items] == kinds


@pytest.mark.parametrize('case_id', ['E', 'M', 'N', 'Q3'])
def test_conflict_inputs_keep_both_mandatory_bounds_on_one_action(case_id):
    case = BY_ID[case_id]
    graph = validate(case['raw'], case['proposal'])
    dates = [i.proposal for i in graph.items if i.proposal.kind == 'date']
    assert {d.time.bound for d in dates} == {'upper', 'lower'}
    assert all(d.time.strength == 'mandatory' for d in dates)
    applies_to = [link.proposal for link in graph.links if link.proposal.relation == 'applies_to']
    assert all(link.target == 't1' for link in applies_to)
    assert {d.id for d in dates} <= {link.source for link in applies_to}


def test_review_domains_are_separate():
    states = ('unmentioned', 'explicit_none', 'unassigned', 'ambiguous', 'conflicted', 'specified')
    assert [TaskDeadline(status=s).status for s in states] == list(states)
    ids = {key: UUID(int=n) for n, key in enumerate(('candidate_task_id', 'date_id', 'link_id'), 1)}
    accepted = LinkDecision(link_id=ids['link_id'], state='accepted')
    assert 'confirmed_time' not in accepted.model_dump()
    with pytest.raises(ValidationError):
        DeferDate(decision='defer_date')
    defer = DeferDate(**ids, question_id=UUID(int=4), decision='defer_date')
    assert 'confirmed_time' not in defer.model_dump()
    now = datetime(2026, 11, 23, tzinfo=timezone.utc)
    confirm = ConfirmTime(**ids, decision='confirm_time', confirmed_time=now, timezone='UTC')
    assert confirm.confirmed_time == now
    with pytest.raises(ValidationError, match='timezone'):
        ConfirmTime(**ids, decision='confirm_time', confirmed_time=now.replace(tzinfo=None), timezone='UTC')


def test_empty_extraction():
    graph = validate('背景', {'items': [], 'links': []})
    assert graph.items == graph.links == []


def test_whitespace_emoji_and_overlapping_occurrences():
    raw = '  🙂提交🙂提交aaa  '
    graph = validate(raw, {'items': [item('t1', 'task', '🙂提交'),
                                     item('b1', 'background', 'aa'),
                                     item('b2', 'background', raw)], 'links': []})
    repeated, overlapping, whole = [node.evidence[0] for node in graph.items]
    assert repeated.spans == ((2, 5), (5, 8))
    assert overlapping.spans == ((8, 10), (9, 11))
    assert repeated.needs_clarification and overlapping.model_dump()['needs_clarification']
    assert whole.spans == ((0, len(raw)),) and not whole.needs_clarification
    assert whole.quote == raw


def test_shared_fact_and_qualified_time():
    case = BY_ID['H']
    graph = validate(case['raw'], case['proposal'])
    assert [p.proposal.kind for p in graph.items].count('constraint') == 1
    assert [(e.proposal.source, e.proposal.target, e.state) for e in graph.links] == [
        ('c1', 't1', 'pending'), ('c1', 't2', 'pending')]
    raw = '若获批准，周五前提交'
    proposal = {'items': [item('c1', 'constraint', '若获批准'),
                          {**item('d1', 'date', '周五前'), 'time': {
                              'raw': '周五前', 'role': 'deadline', 'tense': 'current', 'form': 'relative'}}],
                'links': [edge('c1', 'd1', 'qualified_by', raw)]}
    assert validate(raw, proposal).links[0].evidence[0].quote == raw


@pytest.mark.parametrize(('owner', 'key'), [
    ('batch', 'extraction_id'), ('batch', 'review_revision'), ('batch', 'deadline_status'),
    ('item', 'task_id'), ('item', 'candidate_id'), ('item', 'reviewed_text'), ('item', 'state'),
    ('item', 'confirmed_at'), ('item', 'defer_date'), ('item', 'due_at'),
    ('time', 'confirmed_time'), ('time', 'reference_time'), ('time', 'decision'),
    ('edge', 'link_id'), ('edge', 'state'), ('edge', 'accepted'), ('edge', 'evidence_ids'),
])
def test_model_cannot_write_reserved_fields(owner, key):
    case = BY_ID['A2']
    proposal = deepcopy(case['proposal'])
    target = {'batch': proposal, 'item': proposal['items'][0], 'edge': proposal['links'][0],
              'time': proposal['items'][-1]['time']}[owner]
    target[key] = 'supplied by model'
    with pytest.raises(ValidationError) as error:
        validate(case['raw'], proposal)
    assert any(e['type'] == 'extra_forbidden' and e['loc'][-1] == key for e in error.value.errors())


def test_only_batch_local_names_and_plain_quotes():
    case = BY_ID['H']
    proposal = deepcopy(case['proposal'])
    proposal['items'][0]['id'] = str(UUID(int=1))
    with pytest.raises(ValidationError):
        validate(case['raw'], proposal)
    proposal = deepcopy(case['proposal'])
    proposal['items'][0]['evidence'] = [{'quote': '市场简报', 'start': 0, 'end': 4}]
    with pytest.raises(ValidationError):
        validate(case['raw'], proposal)


@pytest.mark.parametrize(('source', 'target', 'relation', 'error'), [
    ('t1', 'c1', 'applies_to', 'invalid endpoints'),
    ('c1', 't1', 'questions', 'invalid endpoints'),
    ('t1', 'c1', 'qualified_by', 'invalid endpoints'),
    ('c1', 't1', 'context_of', 'invalid endpoints'),
    ('c1', 'c1', 'questions', 'self-link'),
    ('c1', 't9', 'applies_to', 'unknown endpoint'),
    ('d9', 't1', 'applies_to', 'unknown endpoint'),
])
def test_invalid_links(source, target, relation, error):
    case = BY_ID['H']
    proposal = deepcopy(case['proposal'])
    proposal['links'] = [edge(source, target, relation, case['raw'])]
    with pytest.raises(ValueError, match=error):
        validate(case['raw'], proposal)


def test_local_names_do_not_leak_between_calls():
    case = BY_ID['H']
    validate(case['raw'], case['proposal'])
    next_batch = {'items': [item('t1', 'task', '交稿')], 'links': [edge('c1', 't1', 'applies_to', '交稿')]}
    with pytest.raises(ValueError, match='unknown endpoint'):
        validate('交稿', next_batch)


@pytest.mark.parametrize(('field', 'error'), [('items', 'duplicate local'), ('links', 'duplicate link')])
def test_duplicate_identifiers_or_relationships(field, error):
    case = BY_ID['H']
    proposal = deepcopy(case['proposal'])
    proposal[field].append(proposal[field][0])
    with pytest.raises(ValueError, match=error):
        validate(case['raw'], proposal)


@pytest.mark.parametrize('field', ['items', 'links'])
def test_invalid_last_citation_rejects_whole_response(field):
    case = BY_ID['H']
    expected = validate(case['raw'], case['proposal'])
    invalid = deepcopy(case['proposal'])
    invalid[field][-1]['evidence'].append('原文没有这句话')
    with pytest.raises(ValueError, match='not found verbatim'):
        validate(case['raw'], invalid)
    assert validate(case['raw'], case['proposal']) == expected


@pytest.mark.parametrize('field', ['raw', 'timezone_raw', 'reference_raw'])
def test_date_wording_must_be_supported_by_its_own_evidence(field):
    case = BY_ID['D']
    proposal = deepcopy(case['proposal'])
    proposal['items'][-1]['time'][field] = '旧版原计划'
    with pytest.raises(ValueError, match='absent from its own evidence'):
        validate(case['raw'], proposal)


@pytest.mark.parametrize('raw', ['', '  ', 'a\x00b', 'x' * (MAX_SOURCE + 1)], ids=['empty', 'blank', 'nul', 'long'])
def test_invalid_source(raw):
    with pytest.raises(ValueError, match='source text'):
        validate(raw, {'items': [], 'links': []})


def test_text_and_evidence_limits():
    quote = 'x' * 2000
    valid = {**item('t1', 'task', quote), 'text': 'x' * 200, 'evidence': [quote] * 4}
    validate(quote, {'items': [valid], 'links': []})
    for changes in ({'text': 'x' * 201}, {'text': ' '}, {'evidence': []}, {'evidence': [quote] * 5},
                    {'evidence': [quote + 'x']}, {'evidence': [False]}, {'kind': 'unknown'}):
        with pytest.raises(ValidationError):
            validate(quote, {'items': [{**valid, **changes}], 'links': []})


def test_batch_size_limits():
    tasks = [item(f't{i}', 'task', 'x') for i in range(25)]
    facts = [item(f'c{i}', 'constraint', 'x') for i in range(25)]
    edges = [edge(c['id'], t['id'], 'applies_to', 'x') for c in facts for t in tasks]
    items = tasks + facts
    links = edges[:MAX_LINKS]
    assert len(items) == MAX_ITEMS
    validate('x', {'items': items, 'links': links})
    for proposal in ({'items': [*items, item('b1', 'background', 'x')], 'links': links},
                     {'items': items, 'links': edges[:MAX_LINKS + 1]}):
        with pytest.raises(ValidationError, match='at most'):
            validate('x', proposal)
    for owner in [*items, *links][:MAX_QUOTES - len(items) - len(links)]:
        owner['evidence'].append('x')
    validate('x', {'items': items, 'links': links})
    links[-1]['evidence'].append('x')
    with pytest.raises(ValueError, match='too many evidence passages'):
        validate('x', {'items': items, 'links': links})


def test_match_budget_counts_repeated_use_without_truncation():
    raw = 'x' * MAX_SOURCE
    first = item('b1', 'background', 'x')
    first['evidence'].append('x')
    graph = validate(raw, {'items': [first], 'links': []})
    assert graph.items[0].evidence[-1].spans[-1] == (MAX_SOURCE - 1, MAX_SOURCE)
    first['evidence'].append('x')
    with pytest.raises(ValueError, match='too many evidence spans'):
        validate(raw, {'items': [first], 'links': []})


def test_json_byte_budget_before_parsing():
    wire = b'{"items":[],"links":[]}'
    at_limit = wire.ljust(MAX_JSON_BYTES)
    assert validate_extraction('x', at_limit).items == []
    with pytest.raises(ValueError, match='byte limit'):
        validate_extraction('x', at_limit + b' ')
    with pytest.raises(ValueError, match='byte limit'):
        validate_extraction('x', '🙂' * (MAX_JSON_BYTES // 4 + 1))


@pytest.mark.parametrize('payload', ['{', '{}', 'null', '{"items":[],"links":{}}'])
def test_invalid_json_or_envelope(payload):
    with pytest.raises(ValidationError):
        validate_extraction('x', payload)


@pytest.mark.parametrize('changes', [{'role': 'start', 'bound': 'no_deadline'},
                                     {'bound': 'point', 'inclusive': False},
                                     {'bound': 'upper', 'inclusive': 'true'}])
def test_inconsistent_or_coerced_boundaries(changes):
    case = BY_ID['I']
    proposal = deepcopy(case['proposal'])
    proposal['items'][-1]['time'].update(changes)
    with pytest.raises(ValidationError):
        validate(case['raw'], proposal)


def test_current_deadline_cannot_be_relabelled_as_historical_context():
    case = BY_ID['D']
    proposal = deepcopy(case['proposal'])
    proposal['links'].append(edge('d2', 'b1', 'context_of', case['raw']))
    with pytest.raises(ValueError, match='invalid endpoints'):
        validate(case['raw'], proposal)


def semantic_fields(graph):
    nodes = [record.proposal for record in graph.items]
    return {
        'node_kinds': {n.id: n.kind for n in nodes},
        'task_count': sum(n.kind == 'task' for n in nodes),
        'date_semantics': {
            n.id: n.time.model_dump(include={'role', 'tense', 'form', 'bound'})
            for n in nodes if n.kind == 'date'
        },
        'edges': sorted(f'{link.proposal.source} {link.proposal.relation} {link.proposal.target}'
                        for link in graph.links),
    }


@pytest.mark.parametrize('case', ANNOTATED_GRAPHS)
def test_machine_readable_meaning(case):
    actual = semantic_fields(validate(case['raw'], case['proposal']))
    expected = case['expected']
    assert actual['task_count'] == expected['task_count']
    assert actual['node_kinds'] == expected['node_kinds'], expected['meaning']
    assert actual['date_semantics'] == expected['date_semantics'], expected['meaning']
    assert actual['edges'] == sorted(expected['edges']), expected['meaning']


def counterexample(proposal, changes):
    """Apply field replacements or list appends to a fresh copy of the golden proposal."""
    result = deepcopy(proposal)
    for path, value in changes.items():
        *parents, field = path.split('/')
        target = result
        for key in parents:
            target = target[int(key)] if isinstance(target, list) else target[key]
        if isinstance(target, dict):
            target[field] = value
        elif field == '-':
            target.append(value)
        else:
            target[int(field)] = value
    return result


def forbidden_examples(*failures):
    return [
        pytest.param(case, bad, id=f"{case['id']}-{i}")
        for case in CASES for i, bad in enumerate(case['forbidden'], 1)
        if bad['fails'] in failures
    ]


@pytest.mark.parametrize(('case', 'bad'), forbidden_examples('extra_forbidden'))
def test_schema_rejection(case, bad):
    proposal = counterexample(case['proposal'], bad['changes'])
    with pytest.raises(ValidationError) as exc:
        validate(case['raw'], proposal)
    keys = {path.split('/')[-1] for path in bad['changes']}
    assert {e['loc'][-1] for e in exc.value.errors() if e['type'] == 'extra_forbidden'} == keys


@pytest.mark.parametrize(('case', 'bad'), forbidden_examples('historical_date'))
def test_business_rule_rejection(case, bad):
    proposal = counterexample(case['proposal'], bad['changes'])
    ModelExtraction.model_validate(proposal)  # The wire schema permits this graph.
    with pytest.raises(ValueError, match='historical date cannot apply'):
        validate(case['raw'], proposal)


@pytest.mark.parametrize(('case', 'bad'), forbidden_examples(*QUALITY_FIELDS))
def test_semantic_quality_assessment(case, bad):
    proposal = counterexample(case['proposal'], bad['changes'])
    actual = semantic_fields(validate(case['raw'], proposal))
    field = bad['fails']
    expected = case['expected'][field]
    if field == 'edges':
        expected = sorted(expected)
    assert actual[field] != expected, bad['inference']


@pytest.mark.parametrize(('tense', 'target', 'relation', 'allowed'), [
    ('historical', 't1', 'applies_to', False),
    ('historical', 'b1', 'context_of', True),
    ('current', 't1', 'applies_to', True),
    ('current', 'b1', 'context_of', False),
])
def test_event_date_target_by_tense(tense, target, relation, allowed):
    case = BY_ID['I']
    proposal = deepcopy(case['proposal'])
    proposal['items'][1]['time']['tense'] = tense
    proposal['links'][0] = edge('d1', target, relation, '上周一开过会')
    if allowed:
        assert validate(case['raw'], proposal).links[0].proposal.target == target
    else:
        with pytest.raises(ValueError, match='historical date cannot apply|invalid endpoints'):
            validate(case['raw'], proposal)


def assert_only_pending_proposals(raw, proposal):
    graph = validate(raw, proposal)
    assert set(graph.model_dump()) == {'items', 'links'}
    for field, records in [('items', graph.items), ('links', graph.links)]:
        # Preserve every supplied node, date role and edge; never infer a deadline
        # or add a direct date-to-task edge by following other candidate links.
        assert [r.proposal.model_dump(by_alias=True, exclude_unset=True) for r in records] == proposal[field]
        for record in records:
            assert record.model_dump(exclude={'proposal', 'evidence'}) == {'state': 'pending'}


def test_unknown_event_with_context_and_task_links_remains_pending():
    raw = '讨论安排在周五，具体是哪一周未说明。请整理讨论纪要。'
    date = {**item('d1', 'date', '周五'), 'time': {
        'raw': '周五', 'role': 'event', 'tense': 'unknown', 'form': 'relative'}}
    proposal = {
        'items': [item('b1', 'background', '讨论安排在周五'), date, item('t1', 'task', '请整理讨论纪要')],
        'links': [edge('d1', 'b1', 'context_of', '讨论安排在周五'),
                  edge('d1', 't1', 'applies_to', raw)],
    }
    assert_only_pending_proposals(raw, proposal)


def test_constraint_qualified_by_historical_deadline_does_not_propagate_it():
    raw = '旧计划的截止日期为上周五。请编写情况说明，文中须引用旧计划的截止日期。'
    date = {**item('d1', 'date', '上周五'), 'time': {
        'raw': '上周五', 'role': 'deadline', 'tense': 'historical', 'form': 'relative'}}
    constraint = item('c1', 'constraint', '文中须引用旧计划的截止日期')
    proposal = {
        'items': [date, constraint, item('t1', 'task', '请编写情况说明')],
        'links': [edge('c1', 'd1', 'qualified_by', raw),
                  edge('c1', 't1', 'applies_to', '请编写情况说明，文中须引用旧计划的截止日期')],
    }
    assert_only_pending_proposals(raw, proposal)


@pytest.mark.parametrize(('key', 'value'), [
    ('item_decision', {'item_id': str(UUID(int=1)), 'state': 'accepted'}),
    ('state', 'pending'),
])
def test_model_cannot_supply_item_review(key, value):
    case = BY_ID['H']
    proposal = counterexample(case['proposal'], {f'items/2/{key}': value})
    with pytest.raises(ValidationError) as exc:
        validate(case['raw'], proposal)
    assert any(e['type'] == 'extra_forbidden' and e['loc'][-1] == key for e in exc.value.errors())


@pytest.mark.parametrize('state', ['accepted', 'rejected'])
def test_item_and_link_decisions_have_disjoint_targets(state):
    case = BY_ID['H']
    graph = validate(case['raw'], case['proposal'])
    item_decision = ItemDecision(item_id=UUID(int=1), state=state)
    assert item_decision.model_dump() == {'item_id': UUID(int=1), 'state': state}
    with pytest.raises(ValidationError):
        LinkDecision.model_validate(item_decision.model_dump())
    assert [link.state for link in graph.links] == ['pending', 'pending']

    link_decision = LinkDecision(link_id=UUID(int=2), state=state)
    assert link_decision.model_dump() == {'link_id': UUID(int=2), 'state': state}
    with pytest.raises(ValidationError):
        ItemDecision.model_validate(link_decision.model_dump())
    assert all(item.state == 'pending' for item in graph.items)
    assert all('state' not in item.proposal.model_dump() for item in graph.items)
    for contract in (ItemDecision, LinkDecision):
        with pytest.raises(ValidationError) as exc:
            contract.model_validate({**item_decision.model_dump(), **link_decision.model_dump()})
        assert exc.value.errors()[0]['type'] == 'extra_forbidden'
    for located in (graph.items[-1], graph.links[0]):
        with pytest.raises(ValidationError, match='frozen'):
            located.state = state


@pytest.mark.parametrize(('case_id', 'date_index', 'hint'), [
    ('C', 2, '交终稿'),  # Names the other existing task.
    ('J', 1, '准备简报'),  # Names the only task, but the date has no applies_to link.
    ('E', 1, '交付文稿'),  # Reword an existing hint on one of two mandatory bounds.
])
def test_action_hint_cannot_retarget_or_assign_date(case_id, date_index, hint):
    case = BY_ID[case_id]
    expected = validate(case['raw'], case['proposal']).model_dump()
    time = expected['items'][date_index]['proposal']['time']
    assert time['action'] != hint
    time['action'] = hint
    proposal = counterexample(case['proposal'], {f'items/{date_index}/time/action': hint})
    graph = validate(case['raw'], proposal)
    assert graph.model_dump() == expected
    assert semantic_fields(graph)['edges'] == sorted(case['expected']['edges'])
    assert all(link.state == 'pending' for link in graph.links)
