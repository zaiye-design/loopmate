from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.work import Record


class Feedback(Record, Base):
    __tablename__ = 'growth_feedback'
    __table_args__ = (
        UniqueConstraint('id', 'workspace_id'),
        ForeignKeyConstraint(['project_id', 'workspace_id'], ['projects.id', 'projects.workspace_id'],
                             ondelete='SET NULL (project_id)'),
        ForeignKeyConstraint(['task_id', 'workspace_id'], ['tasks.id', 'tasks.workspace_id'],
                             ondelete='SET NULL (task_id)'),
    )
    title: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    raw: Mapped[str] = mapped_column(Text)
    project_id: Mapped[UUID | None]
    task_id: Mapped[UUID | None]
    created_by: Mapped[UUID] = mapped_column(ForeignKey('profiles.id'))
    analyzed: Mapped[bool] = mapped_column(default=False)


class Finding(Record, Base):
    __tablename__ = 'growth_findings'
    __table_args__ = (
        ForeignKeyConstraint(['feedback_id', 'workspace_id'], ['growth_feedback.id', 'growth_feedback.workspace_id']),
        ForeignKeyConstraint(['skill_id', 'workspace_id'], ['skills.id', 'skills.workspace_id']),
        CheckConstraint("state IN ('pending','accepted','rejected')"),
    )
    feedback_id: Mapped[UUID]
    proposal: Mapped[dict] = mapped_column(JSONB)
    state: Mapped[str] = mapped_column(Text, default='pending')
    skill_id: Mapped[UUID | None]
    review: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    reviewed_by: Mapped[UUID | None] = mapped_column(ForeignKey('profiles.id'))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GapReport(Record, Base):
    __tablename__ = 'growth_gap_reports'
    role: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(Text)
    results: Mapped[dict | list] = mapped_column(JSONB)
    created_by: Mapped[UUID] = mapped_column(ForeignKey('profiles.id'))
