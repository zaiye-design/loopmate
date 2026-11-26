"""Validate one complete, untrusted extraction against its unchanged source text."""

from app.schemas.inbox_v2 import (
    MAX_JSON_BYTES, MAX_QUOTES, MAX_SOURCE, MAX_SPANS, Date, Link, LocatedItem, LocatedLink,
    LocatedQuote, ModelExtraction, Node, ValidatedExtraction,
)


def _check_link(link: Link, nodes: dict[str, Node]) -> None:
    source = nodes.get(link.source)
    target = nodes.get(link.target)
    if source is None or target is None:
        raise ValueError(f'{link.source} -> {link.target}: unknown endpoint in this batch')
    if link.source == link.target:
        raise ValueError(f'{link.source}: self-link')
    match link.relation:
        case 'applies_to':
            valid = source.kind in ('date', 'constraint') and target.kind == 'task'
            if valid and isinstance(source, Date) and source.time.tense == 'historical':
                raise ValueError('historical date cannot apply to a candidate task')
        case 'context_of':
            valid = (isinstance(source, Date) and target.kind == 'background'
                     and (source.time.tense == 'historical'
                          or (source.time.tense == 'unknown' and source.time.role == 'event')))
        case 'questions':
            valid = source.kind == 'ambiguity'
        case 'qualified_by':
            valid = source.kind == 'constraint' and target.kind == 'date'
    if not valid:
        raise ValueError(f'{link.relation}: invalid endpoints {source.kind} -> {target.kind}')


def _locate(raw_text: str, quote: str, remaining: int) -> LocatedQuote:
    spans = []
    start = raw_text.find(quote)
    while start >= 0:
        if len(spans) >= remaining:
            raise ValueError('too many evidence spans in batch')
        spans.append((start, start + len(quote)))
        start = raw_text.find(quote, start + 1)  # Overlapping occurrences count too.
    if not spans:
        raise ValueError('evidence not found verbatim in source')
    return LocatedQuote(quote=quote, spans=tuple(spans))


def validate_extraction(raw_text: str, payload: str | bytes) -> ValidatedExtraction:
    """Return a graph only after every claim, edge and passage has been checked."""
    if not isinstance(raw_text, str) or not 0 < len(raw_text) <= MAX_SOURCE:
        raise ValueError('invalid source text length')
    if not raw_text.strip() or '\x00' in raw_text:
        raise ValueError('empty or invalid source text')
    if not isinstance(payload, (bytes, str)):
        raise ValueError('expected model JSON text or bytes')
    if len(payload) > MAX_JSON_BYTES or (isinstance(payload, str) and len(payload.encode()) > MAX_JSON_BYTES):
        raise ValueError('model JSON exceeds byte limit')
    graph = ModelExtraction.model_validate_json(payload)

    nodes = {item.id: item for item in graph.items}
    if len(nodes) != len(graph.items):
        raise ValueError('duplicate local item ID')
    edges = set()
    for link in graph.links:
        _check_link(link, nodes)
        key = (link.source, link.target, link.relation)
        if key in edges:
            raise ValueError(f'duplicate link: {key}')
        edges.add(key)

    owners = [*graph.items, *graph.links]
    if sum(len(owner.evidence) for owner in owners) > MAX_QUOTES:
        raise ValueError('too many evidence passages in batch')
    remaining = MAX_SPANS
    locations = {}
    for owner in owners:
        if isinstance(owner, Date):
            for raw in (owner.time.raw, owner.time.reference_raw, owner.time.timezone_raw):
                if raw is not None and not any(raw in quote for quote in owner.evidence):
                    raise ValueError(f'{owner.id}: date wording absent from its own evidence')
        for quote in owner.evidence:
            if quote not in locations:
                locations[quote] = _locate(raw_text, quote, remaining)
            remaining -= len(locations[quote].spans)
            if remaining < 0:
                raise ValueError('too many evidence spans in batch')

    return ValidatedExtraction(
        items=[LocatedItem(proposal=item, evidence=[locations[q] for q in item.evidence])
               for item in graph.items],
        links=[LocatedLink(proposal=link, evidence=[locations[q] for q in link.evidence])
               for link in graph.links],
    )
