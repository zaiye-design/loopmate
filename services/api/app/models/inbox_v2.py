"""V2 extraction batches and their independently reviewable graph."""
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.work import utcnow


class ExtractionBatch(Base):
    __tablename__ = 'inbox_extractions'
    __table_args__ = (
        UniqueConstraint('source_id', 'generation'),
        CheckConstraint('generation > 0'),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(ForeignKey('source_items.id'))
    generation: Mapped[int]
    raw_text: Mapped[str] = mapped_column(Text)
    created_by: Mapped[UUID] = mapped_column(ForeignKey('profiles.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Reviewable:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey('inbox_extractions.id'))
    position: Mapped[int]
    evidence: Mapped[list] = mapped_column(JSONB)
    state: Mapped[str] = mapped_column(Text, server_default='pending')
    reviewed_by: Mapped[UUID | None] = mapped_column(ForeignKey('profiles.id'))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def review_constraints():
    return (
        UniqueConstraint('batch_id', 'position'),
        CheckConstraint("state IN ('pending','accepted','rejected')"),
        CheckConstraint("(state = 'pending') = (reviewed_at IS NULL) AND "
                        "(state = 'pending') = (reviewed_by IS NULL)"),
    )


class CandidateItem(Reviewable, Base):
    __tablename__ = 'inbox_v2_items'
    __table_args__ = (
        *review_constraints(),
        UniqueConstraint('batch_id', 'id'),
        UniqueConstraint('batch_id', 'local_id'),
        CheckConstraint("kind IN ('task','background','date','constraint','ambiguity')"),
    )
    local_id: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    proposal: Mapped[dict] = mapped_column(JSONB)
    reviewed_text: Mapped[str | None] = mapped_column(Text)
    clarification: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    task_id: Mapped[UUID | None] = mapped_column(ForeignKey('tasks.id', ondelete='SET NULL'), unique=True)
    confirmation: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))


class CandidateLink(Reviewable, Base):
    __tablename__ = 'inbox_candidate_links'
    __table_args__ = (
        *review_constraints(),
        ForeignKeyConstraint(['batch_id', 'from_id'], ['inbox_v2_items.batch_id', 'inbox_v2_items.id']),
        ForeignKeyConstraint(['batch_id', 'to_id'], ['inbox_v2_items.batch_id', 'inbox_v2_items.id']),
        UniqueConstraint('batch_id', 'from_id', 'to_id', 'relation'),
        CheckConstraint("relation IN ('applies_to','context_of','questions','qualified_by')"),
        CheckConstraint('from_id <> to_id'),
    )
    from_id: Mapped[UUID]
    to_id: Mapped[UUID]
    relation: Mapped[str] = mapped_column(Text)


class ExtractionRequest(Base):
    __tablename__ = 'inbox_extraction_requests'
    __table_args__ = (UniqueConstraint('source_id', 'request_id'), UniqueConstraint('source_id', 'attempt'),
                      CheckConstraint("status IN ('processing','completed','failed')"))
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(ForeignKey('source_items.id'))
    request_id: Mapped[UUID]
    attempt: Mapped[int]
    base_batch_id: Mapped[UUID | None] = mapped_column(ForeignKey('inbox_extractions.id'))
    batch_id: Mapped[UUID | None] = mapped_column(ForeignKey('inbox_extractions.id'))
    status: Mapped[str] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)
    created_by: Mapped[UUID] = mapped_column(ForeignKey('profiles.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
