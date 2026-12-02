"""Replay safety: the same snapshot may be persisted twice without duplicates."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import MatchReason
from app.reasons import repository
from app.reasons.generator import generate_reasons
from app.reasons.snapshot import MatchSnapshot

from tests.conftest import load_payload


def _stored(session: Session, **ids: uuid.UUID) -> repository.MatchSnapshotRow:
    return repository.add_snapshot(session, payload=load_payload("case02"), **ids)


def _reasons(session: Session, snapshot_row: repository.MatchSnapshotRow) -> list[MatchReason]:
    return repository.load_reasons(session, snapshot_row.id)


def test_persisting_the_same_snapshot_twice_keeps_one_row_per_slot(
    session: Session, scope_ids: dict[str, uuid.UUID]
) -> None:
    snapshot_row = _stored(session, **scope_ids)
    snapshot = MatchSnapshot.from_payload(load_payload("case02"))
    reasons = generate_reasons(snapshot)

    first = repository.store_reasons(
        session, snapshot_row=snapshot_row, reasons=reasons, created_by=scope_ids["created_by"]
    )
    second = repository.store_reasons(
        session, snapshot_row=snapshot_row, reasons=reasons, created_by=scope_ids["created_by"]
    )

    assert len(first) == len(reasons) == 4
    assert len(second) == 4
    rows = _reasons(session, snapshot_row)
    assert len(rows) == 4
    assert [row.factor for row in rows] == [reason.factor for reason in reasons]
    assert [row.rank_index for row in rows] == [0, 1, 2, 3]
    assert [row.text for row in rows] == [reason.text for reason in reasons]


def test_a_second_row_for_the_same_slot_is_refused_by_the_index(
    session: Session, scope_ids: dict[str, uuid.UUID]
) -> None:
    snapshot_row = _stored(session, **scope_ids)
    snapshot = MatchSnapshot.from_payload(load_payload("case02"))
    reasons = generate_reasons(snapshot)
    repository.store_reasons(
        session, snapshot_row=snapshot_row, reasons=reasons, created_by=scope_ids["created_by"]
    )
    session.commit()

    duplicate = MatchReason(
        org_id=snapshot_row.org_id,
        site_id=snapshot_row.site_id,
        created_by=scope_ids["created_by"],
        snapshot_id=snapshot_row.id,
        factor=reasons[0].factor,
        contribution=reasons[0].contribution,
        rank_index=0,
        text=reasons[0].text,
        evidence=[item.as_dict() for item in reasons[0].evidence],
    )
    session.add(duplicate)
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()
    assert len(_reasons(session, snapshot_row)) == 4
