from datetime import datetime
from uuid import UUID
from sqlalchemy import Text, ForeignKey, DateTime, Index, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base

class SourceItem(Base):
    __tablename__ = 'source_items'
    __table_args__ = (
        Index('ix_source_workspace_created', 'workspace_id', 'created_at'),
        CheckConstraint("source_type IN ('text','file','link','meeting_note')", name='ck_source_type'),
        CheckConstraint("processing_status IN ('pending','processing','completed','failed')", name='ck_source_status'),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey('workspaces.id'))
    source_type: Mapped[str] = mapped_column(Text)
    source_protocol: Mapped[int] = mapped_column(server_default='1')
    title: Mapped[str] = mapped_column(Text)
    raw_text: Mapped[str | None] = mapped_column(Text)
    storage_path: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str | None] = mapped_column(Text)
    processing_status: Mapped[str] = mapped_column(Text)
    created_by: Mapped[UUID] = mapped_column(ForeignKey('profiles.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
