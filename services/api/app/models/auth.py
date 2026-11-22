from datetime import datetime
from uuid import UUID
from sqlalchemy import Text, ForeignKey, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class Account(Base):
    __tablename__ = 'auth_accounts'
    user_id: Mapped[UUID] = mapped_column(ForeignKey('profiles.id'), primary_key=True)
    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)


class AuthSession(Base):
    __tablename__ = 'auth_sessions'
    token_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey('profiles.id'), index=True)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey('workspaces.id'))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
