from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class InboxCandidate(Base):
    __tablename__ = 'inbox_candidates'
    __table_args__ = (
        CheckConstraint("state IN ('pending','accepted','rejected')", name='ck_inbox_state'),
        CheckConstraint("kind IN ('background','task','date','constraint')", name='ck_inbox_kind'),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(ForeignKey('source_items.id'), index=True)
    position: Mapped[int]
    kind: Mapped[str] = mapped_column(Text)
    suggestion: Mapped[str] = mapped_column(Text)
    quote: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text, default='pending')
    reviewed_text: Mapped[str | None] = mapped_column(Text)
    task_id: Mapped[UUID | None] = mapped_column(ForeignKey('tasks.id', ondelete='SET NULL'), unique=True)
