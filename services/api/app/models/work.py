from datetime import date, datetime, timezone
from uuid import UUID, uuid4
from sqlalchemy import Text, ForeignKey, ForeignKeyConstraint, DateTime, Date, CheckConstraint, UniqueConstraint, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Record:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey('workspaces.id'), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Project(Record, Base):
    __tablename__ = 'projects'
    __table_args__ = (
        UniqueConstraint('id', 'workspace_id', name='uq_project_workspace'),
        CheckConstraint("status IN ('planning','active','paused','completed','archived')", name='ck_project_status'),
        CheckConstraint("priority IN ('low','medium','high','urgent')", name='ck_project_priority'),
        CheckConstraint('due_date IS NULL OR start_date IS NULL OR due_date >= start_date', name='ck_project_dates'),
    )
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default='planning')
    priority: Mapped[str] = mapped_column(Text, default='medium')
    start_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[UUID] = mapped_column(ForeignKey('profiles.id'))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Task(Record, Base):
    __tablename__ = 'tasks'
    __table_args__ = (
        UniqueConstraint('id', 'workspace_id', name='uq_task_workspace'),
        ForeignKeyConstraint(['project_id', 'workspace_id'], ['projects.id', 'projects.workspace_id'], name='fk_task_project_workspace'),
        ForeignKeyConstraint(['parent_task_id', 'workspace_id'], ['tasks.id', 'tasks.workspace_id'], name='fk_task_parent_workspace'),
        CheckConstraint("status IN ('todo','in_progress','waiting','blocked','done','cancelled')", name='ck_task_status'),
        CheckConstraint("priority IN ('low','medium','high','urgent')", name='ck_task_priority'),
        CheckConstraint('due_at IS NULL OR start_at IS NULL OR due_at >= start_at', name='ck_task_dates'),
        CheckConstraint('parent_task_id IS NULL OR parent_task_id <> id', name='ck_task_parent'),
        Index('ix_task_workspace_status_due', 'workspace_id', 'status', 'due_at'),
        Index('ix_task_project_status', 'project_id', 'status'),
    )
    project_id: Mapped[UUID | None]
    parent_task_id: Mapped[UUID | None]
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default='todo')
    priority: Mapped[str] = mapped_column(Text, default='medium')
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    estimate_minutes: Mapped[int | None]
    actual_minutes: Mapped[int | None]
    sort_order: Mapped[int] = mapped_column(default=0)
    created_by: Mapped[UUID] = mapped_column(ForeignKey('profiles.id'))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Achievement(Record, Base):
    __tablename__ = 'achievements'
    __table_args__ = (
        UniqueConstraint('id', 'workspace_id', name='uq_achievement_workspace'),
        ForeignKeyConstraint(['project_id', 'workspace_id'], ['projects.id', 'projects.workspace_id'], name='fk_achievement_project_workspace'),
        ForeignKeyConstraint(['task_id', 'workspace_id'], ['tasks.id', 'tasks.workspace_id'], name='fk_achievement_task_workspace'),
        CheckConstraint("status IN ('draft','confirmed','archived')", name='ck_achievement_status'),
        Index('ix_achievement_workspace_created', 'workspace_id', 'created_at'),
    )
    project_id: Mapped[UUID | None]
    task_id: Mapped[UUID | None]
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    achievement_type: Mapped[str] = mapped_column(Text, default='工作交付', server_default='工作交付')
    situation: Mapped[str | None] = mapped_column(Text)
    responsibility: Mapped[str | None] = mapped_column(Text)
    action: Mapped[str | None] = mapped_column(Text)
    result: Mapped[str | None] = mapped_column(Text)
    impact_summary: Mapped[str | None] = mapped_column(Text)
    metrics_json: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(Text, default='draft')
    confirmed_by: Mapped[UUID | None] = mapped_column(ForeignKey('profiles.id'))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class TaskEvent(Record, Base):
    __tablename__ = 'task_events'
    __table_args__ = (ForeignKeyConstraint(['task_id', 'workspace_id'], ['tasks.id', 'tasks.workspace_id'], ondelete='CASCADE', name='fk_event_task_workspace'),)
    task_id: Mapped[UUID]
    actor_id: Mapped[UUID] = mapped_column(ForeignKey('profiles.id'))
    event_type: Mapped[str] = mapped_column(Text)
    old_value: Mapped[dict | None] = mapped_column(JSONB)
    new_value: Mapped[dict | None] = mapped_column(JSONB)
    note: Mapped[str | None] = mapped_column(Text)


class AuditLog(Record, Base):
    __tablename__ = 'audit_logs'
    actor_id: Mapped[UUID] = mapped_column(ForeignKey('profiles.id'))
    action: Mapped[str] = mapped_column(Text)
    target_type: Mapped[str] = mapped_column(Text)
    target_id: Mapped[UUID]
    before_json: Mapped[dict | None] = mapped_column(JSONB)
    after_json: Mapped[dict | None] = mapped_column(JSONB)
