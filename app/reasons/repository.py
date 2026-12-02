"""Persistence helpers for snapshots and generated reasons."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import MatchFactor, MatchReason, MatchSnapshot as MatchSnapshotRow
from app.reasons.plan import Reason
from app.reasons.snapshot import MatchSnapshot


class SnapshotNotFound(LookupError):
    """No live snapshot row with that id."""


def add_snapshot(
    session: Session,
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    created_by: uuid.UUID,
    payload: dict[str, Any],
) -> MatchSnapshotRow:
    """Store one snapshot payload and its factors."""

    snapshot = MatchSnapshot.from_payload(payload)
    row = MatchSnapshotRow(
        org_id=org_id,
        site_id=site_id,
        created_by=created_by,
        run_id=snapshot.run_id,
        generated_at=snapshot.generated_at,
        payload=payload,
    )
    session.add(row)
    session.flush()
    for factor in snapshot.factors:
        session.add(
            MatchFactor(
                org_id=org_id,
                site_id=site_id,
                created_by=created_by,
                snapshot_id=row.id,
                factor=factor.name,
                contribution=factor.contribution,
                template_key=factor.template_key,
                position=factor.position,
                capability_ref=factor.capability_ref,
                tag_ref=factor.tag_ref,
            )
        )
    session.flush()
    return row


def get_snapshot_row(session: Session, snapshot_id: uuid.UUID) -> MatchSnapshotRow:
    row = session.scalar(
        select(MatchSnapshotRow).where(
            MatchSnapshotRow.id == snapshot_id,
            MatchSnapshotRow.deleted_at.is_(None),
        )
    )
    if row is None:
        raise SnapshotNotFound(str(snapshot_id))
    return row


def load_snapshot(session: Session, snapshot_id: uuid.UUID) -> MatchSnapshot:
    row = get_snapshot_row(session, snapshot_id)
    return MatchSnapshot.from_payload(row.payload)


def store_reasons(
    session: Session,
    *,
    snapshot_row: MatchSnapshotRow,
    reasons: list[Reason],
    created_by: uuid.UUID,
) -> list[MatchReason]:
    """Write the reasons of one snapshot, idempotent per (snapshot_id, rank_index).

    A replay of the same persist call must not pile up a second copy, so the
    previous rows of this snapshot are dropped inside the same transaction and
    the unique index uq_match_reason_replay_once on (snapshot_id, rank_index) backstops a concurrent writer:
    the loser of that race gets IntegrityError instead of writing duplicates.
    """

    session.execute(delete(MatchReason).where(MatchReason.snapshot_id == snapshot_row.id))
    rows: list[MatchReason] = []
    for index, reason in enumerate(reasons):
        row = MatchReason(
            org_id=snapshot_row.org_id,
            site_id=snapshot_row.site_id,
            created_by=created_by,
            snapshot_id=snapshot_row.id,
            factor=reason.factor,
            contribution=reason.contribution,
            rank_index=index,
            text=reason.text,
            evidence=[item.as_dict() for item in reason.evidence],
        )
        session.add(row)
        rows.append(row)
    session.flush()
    return rows


def load_reasons(session: Session, snapshot_id: uuid.UUID) -> list[MatchReason]:
    return list(
        session.scalars(
            select(MatchReason)
            .where(MatchReason.snapshot_id == snapshot_id, MatchReason.deleted_at.is_(None))
            .order_by(MatchReason.rank_index)
        )
    )
