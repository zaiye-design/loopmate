"""Offline V2 contract. Model suggestions carry batch-local names, never stored IDs."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, computed_field, model_validator,
)

# Keep V1 capture, item, suggestion and quote sizes. Allow two links per node
# on average and up to four passages per claim (action, qualifier, scope, time).
MAX_SOURCE = 16_000
MAX_ITEMS = 50
MAX_LINKS = 100
MAX_QUOTES_PER_OWNER = 4
MAX_QUOTES = 256  # Cap a whole response even when most items have several links.
MAX_SPANS = 2 * MAX_SOURCE  # Bound expansion of short, frequently repeated quotes.
MAX_JSON_BYTES = 4 * 1024 * 1024  # Pre-parse ceiling, including UTF-8 text and JSON overhead.

# Short local names such as t1 and draft_deadline cannot be UUIDs or qualified paths.
LocalId = Annotated[str, StringConstraints(pattern=r'^[A-Za-z][A-Za-z0-9_-]*$', max_length=24)]
Text = Annotated[str, StringConstraints(pattern=r'\S', max_length=200)]
Quote = Annotated[str, StringConstraints(pattern=r'\S', max_length=2000)]
Evidence = Annotated[list[Quote], Field(min_length=1, max_length=MAX_QUOTES_PER_OWNER)]
Strength = Literal['mandatory', 'preference', 'unknown']


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


# Model-owned fields. Strings are deliberately not stripped or normalized.
class TimeFact(Contract):
    raw: Quote
    role: Literal['deadline', 'start', 'event', 'unknown']
    tense: Literal['historical', 'current', 'unknown']
    form: Literal['absolute', 'relative', 'vague', 'unknown']
    bound: Literal['lower', 'upper', 'point', 'no_deadline', 'unknown'] = 'unknown'
    inclusive: bool | None = None
    strength: Strength = 'unknown'
    precision: Literal['minute', 'hour', 'day', 'month', 'year', 'unknown'] = 'unknown'
    action: Text | None = Field(default=None, description=(
        'Non-authoritative model hint for display. Conflict scope comes from reviewed, '
        'accepted applies_to links. Never use this text to assign a task or group conflicts.'
    ))
    timezone_raw: Quote | None = None
    reference_raw: Quote | None = None

    @model_validator(mode='after')
    def check_boundary(self):
        if self.bound == 'no_deadline' and self.role != 'deadline':
            raise ValueError('no_deadline is only valid for a deadline')
        if self.inclusive is not None and self.bound not in ('lower', 'upper'):
            raise ValueError('inclusivity requires an upper or lower bound')
        return self


class Item(Contract):
    id: LocalId
    text: Text
    evidence: Evidence


class Context(Item):
    """Situation, prior plan or history; never an instruction to act."""
    kind: Literal['background']


class Task(Item):
    """An explicit request or commitment backed by its action evidence."""
    kind: Literal['task']


class Date(Item):
    kind: Literal['date']
    time: TimeFact


class Constraint(Item):
    """A restriction on execution, scope or delivery."""
    kind: Literal['constraint']
    strength: Strength = 'unknown'


class Ambiguity(Item):
    """An unresolved question about intent, timing or scope."""
    kind: Literal['ambiguity']


Node = Annotated[Context | Task | Date | Constraint | Ambiguity, Field(discriminator='kind')]


class Link(Contract):
    """applies_to: non-historical Date or Constraint -> Task.
    context_of: historical Date or unknown-tense event Date -> Context.
    questions: Ambiguity -> another node; qualified_by: Constraint -> Date.
    """
    source: LocalId = Field(alias='from')
    target: LocalId = Field(alias='to')
    relation: Literal['applies_to', 'context_of', 'questions', 'qualified_by']
    evidence: Evidence


class ModelExtraction(Contract):
    items: list[Node] = Field(max_length=MAX_ITEMS)
    links: list[Link] = Field(max_length=MAX_LINKS)


# Server-owned evidence. Multiple spans are alternative occurrences, never
# multiple accepted citations. Each pair is [start, end) in Unicode code points.
class LocatedQuote(Contract):
    model_config = ConfigDict(frozen=True)
    quote: str
    spans: tuple[tuple[int, int], ...] = Field(min_length=1)

    @computed_field
    @property
    def needs_clarification(self) -> bool:
        return len(self.spans) > 1


class LocatedItem(Contract):
    proposal: Node
    evidence: list[LocatedQuote]
    state: Literal['pending'] = Field(default='pending', frozen=True)


class LocatedLink(Contract):
    proposal: Link
    evidence: list[LocatedQuote]
    state: Literal['pending'] = Field(default='pending', frozen=True)


class ValidatedExtraction(Contract):
    items: list[LocatedItem]
    links: list[LocatedLink]


# Later the review service computes this task-level summary. Extraction alone
# cannot establish accepted ownership, a conflict verdict or an agreed time.
DeadlineStatus = Literal['unmentioned', 'explicit_none', 'unassigned', 'ambiguous',
                         'conflicted', 'specified']


class TaskDeadline(Contract):
    status: DeadlineStatus


# Human input contracts only. Confirming a link does not confirm a clock time.
# These carry intent; this module grants no permission to defer or create tasks.
class ItemDecision(Contract):
    item_id: UUID
    state: Literal['accepted', 'rejected']


class LinkDecision(Contract):
    link_id: UUID
    state: Literal['accepted', 'rejected']


class DateDecision(Contract):
    candidate_task_id: UUID
    date_id: UUID
    link_id: UUID


class DeferDate(DateDecision):
    decision: Literal['defer_date']
    question_id: UUID


class ConfirmTime(DateDecision):
    decision: Literal['confirm_time']
    confirmed_time: AwareDatetime
    timezone: Text
    reference_time: AwareDatetime | None = None
