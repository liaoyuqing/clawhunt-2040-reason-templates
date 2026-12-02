"""SQLAlchemy 2.0 models.

Every business table carries the platform-wide audit columns: id, org_id,
site_id, created_at, created_by, updated_at and deleted_at (soft delete).
Snapshots are stored as an immutable JSON payload; factors and generated
reasons are extracted into their own tables so they can be queried and audited.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, Uuid, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class AuditedMixin:
    """Platform-wide columns shared by every business table."""

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)


class MatchSnapshot(AuditedMixin, Base):
    """One immutable recommendation run snapshot."""

    __tablename__ = "match_snapshot"

    run_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    generated_at: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class MatchFactor(AuditedMixin, Base):
    """One scoring factor that belongs to a snapshot."""

    __tablename__ = "match_factor"

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("match_snapshot.id", ondelete="CASCADE"), nullable=False, index=True
    )
    factor: Mapped[str] = mapped_column(String(64), nullable=False)
    contribution: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    template_key: Mapped[str] = mapped_column(String(64), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    capability_ref: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tag_ref: Mapped[int | None] = mapped_column(Integer, nullable=True)


class MatchReason(AuditedMixin, Base):
    """One generated reason, kept for audit next to the snapshot it came from."""

    __tablename__ = "match_reason"
    __table_args__ = (
        UniqueConstraint("snapshot_id", "rank_index", name="uq_match_reason_replay_once"),
    )

    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("match_snapshot.id", ondelete="CASCADE"), nullable=False, index=True
    )
    factor: Mapped[str] = mapped_column(String(64), nullable=False)
    contribution: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    rank_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
