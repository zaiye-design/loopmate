from datetime import datetime
from uuid import UUID
from sqlalchemy import Text, ForeignKey, ForeignKeyConstraint, UniqueConstraint, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from app.models.work import Record

class AchievementTask(Base):
    __tablename__ = 'achievement_tasks'
    __table_args__ = (
        ForeignKeyConstraint(['achievement_id','workspace_id'], ['achievements.id','achievements.workspace_id'], ondelete='CASCADE'),
        ForeignKeyConstraint(['task_id','workspace_id'], ['tasks.id','tasks.workspace_id']),
    )
    achievement_id: Mapped[UUID] = mapped_column(primary_key=True)
    task_id: Mapped[UUID] = mapped_column(primary_key=True)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey('workspaces.id'))

class Skill(Record, Base):
    __tablename__ = 'skills'
    __table_args__ = (UniqueConstraint('workspace_id','name'), UniqueConstraint('id','workspace_id'))
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(Text)

class AchievementSkill(Base):
    __tablename__ = 'achievement_skills'
    __table_args__ = (
        ForeignKeyConstraint(['achievement_id','workspace_id'], ['achievements.id','achievements.workspace_id'], ondelete='CASCADE'),
        ForeignKeyConstraint(['skill_id','workspace_id'], ['skills.id','skills.workspace_id']),
    )
    achievement_id: Mapped[UUID] = mapped_column(primary_key=True)
    skill_id: Mapped[UUID] = mapped_column(primary_key=True)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey('workspaces.id'))

class Artifact(Record, Base):
    __tablename__ = 'artifacts'
    __table_args__ = (UniqueConstraint('id','workspace_id'),)
    title: Mapped[str] = mapped_column(Text)
    artifact_type: Mapped[str] = mapped_column(Text)
    storage_path: Mapped[str] = mapped_column(Text, unique=True)
    external_url: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[UUID] = mapped_column(ForeignKey('profiles.id'))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(Text)
    media_type: Mapped[str] = mapped_column(Text)

class AchievementEvidence(Record, Base):
    __tablename__ = 'achievement_evidence'
    __table_args__ = (
        ForeignKeyConstraint(['achievement_id','workspace_id'], ['achievements.id','achievements.workspace_id'], ondelete='CASCADE'),
        ForeignKeyConstraint(['artifact_id','workspace_id'], ['artifacts.id','artifacts.workspace_id']),
        UniqueConstraint('artifact_id'),
    )
    achievement_id: Mapped[UUID]
    artifact_id: Mapped[UUID]
    quote: Mapped[str | None] = mapped_column(Text)
