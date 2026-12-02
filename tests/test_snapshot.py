"""Snapshot reading: allowlist mapping, timestamp labels, persistence."""

from __future__ import annotations

import copy
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.main import app
from app.db import get_session
from app.models import utcnow
from app.reasons import repository
from app.reasons.snapshot import MatchSnapshot, SnapshotError, month_label

from tests.conftest import load_payload

ALL_CASES = ["case01", "case02", "case03", "case04", "case05", "case06", "case07", "case08", "case09", "case10"]


def test_case_list_has_ten_snapshots(case_names: list[str]) -> None:
    assert len(case_names) == 10


@pytest.mark.parametrize("case", ALL_CASES)
def test_fixture_parses_into_a_snapshot(case: str) -> None:
    payload = load_payload(case)
    snapshot = MatchSnapshot.from_payload(payload)
    assert snapshot.run_id == payload["run_id"]
    assert snapshot.demand.demand_type_name
    assert snapshot.factors


def test_unknown_keys_are_not_copied_to_the_views() -> None:
    snapshot = MatchSnapshot.from_payload(load_payload("case06"))
    assert not hasattr(snapshot, "relations")
    assert not hasattr(snapshot.candidate, "contacts")
    assert not hasattr(snapshot.candidate, "staff_note")
    assert not hasattr(snapshot.candidate, "remark")
    assert "contacts" not in snapshot.candidate.__dict__


def test_capability_field_prefix_uses_the_array_index() -> None:
    snapshot = MatchSnapshot.from_payload(load_payload("case02"))
    assert [cap.field_prefix for cap in snapshot.candidate.capabilities] == [
        "company.capabilities[0]",
        "company.capabilities[1]",
    ]


@pytest.mark.parametrize(
    ("timestamp", "label"),
    [
        ("2026-11-20T09:30:00+00:00", "2026-11"),
        ("2026-01-05T00:00:00+00:00", "2026-01"),
        ("2025-12-05T10:00:00Z", "2025-12"),
        ("2026-08-12T03:00:00+08:00", "2026-08"),
    ],
)
def test_month_label_renders_year_and_month(timestamp: str, label: str) -> None:
    assert month_label(timestamp) == label


def test_month_label_rejects_a_bad_timestamp() -> None:
    with pytest.raises(SnapshotError):
        month_label("not-a-timestamp")


def test_missing_demand_field_is_rejected() -> None:
    payload = copy.deepcopy(load_payload("case01"))
    del payload["demand"]["track"]
    with pytest.raises(SnapshotError):
        MatchSnapshot.from_payload(payload)


def test_missing_capability_field_is_rejected() -> None:
    payload = copy.deepcopy(load_payload("case01"))
    del payload["candidate"]["capabilities"][0]["region"]
    with pytest.raises(SnapshotError):
        MatchSnapshot.from_payload(payload)


def test_factor_without_resolvable_template_key_is_rejected() -> None:
    payload = copy.deepcopy(load_payload("case01"))
    payload["factors"] = [{"factor": "mystery_factor", "contribution": 9.0}]
    with pytest.raises(SnapshotError):
        MatchSnapshot.from_payload(payload)


def test_default_template_key_is_derived_from_the_factor_name() -> None:
    payload = copy.deepcopy(load_payload("case01"))
    payload["factors"] = [{"factor": "industry_chain", "contribution": 9.0}]
    snapshot = MatchSnapshot.from_payload(payload)
    assert snapshot.factors[0].template_key == "chain"


def test_negative_reference_is_rejected() -> None:
    payload = copy.deepcopy(load_payload("case01"))
    payload["factors"][0]["capability_ref"] = -1
    with pytest.raises(SnapshotError):
        MatchSnapshot.from_payload(payload)


def test_contribution_must_be_a_number() -> None:
    payload = copy.deepcopy(load_payload("case01"))
    payload["factors"][0]["contribution"] = "12"
    with pytest.raises(SnapshotError):
        MatchSnapshot.from_payload(payload)


def test_repository_roundtrip_keeps_the_payload(session: Session, scope_ids: dict[str, uuid.UUID]) -> None:
    payload: dict[str, Any] = load_payload("case01")
    row = repository.add_snapshot(session, payload=payload, **scope_ids)
    assert row.run_id == payload["run_id"]
    loaded = repository.load_snapshot(session, row.id)
    assert loaded.demand.demand_type_name == "找客户"
    assert len(loaded.factors) == 2


def test_repository_stores_factors_one_row_each(session: Session, scope_ids: dict[str, uuid.UUID]) -> None:
    row = repository.add_snapshot(session, payload=load_payload("case02"), **scope_ids)
    stored = session.query(repository.MatchFactor).filter_by(snapshot_id=row.id).all()
    assert len(stored) == 6
    assert float(stored[0].contribution) == 9.0


def test_missing_snapshot_raises_not_found(session: Session) -> None:
    with pytest.raises(repository.SnapshotNotFound):
        repository.get_snapshot_row(session, uuid.uuid4())


def test_soft_deleted_snapshot_is_not_loaded(session: Session, scope_ids: dict[str, uuid.UUID]) -> None:
    row = repository.add_snapshot(session, payload=load_payload("case01"), **scope_ids)
    row.deleted_at = utcnow()
    session.flush()
    with pytest.raises(repository.SnapshotNotFound):
        repository.get_snapshot_row(session, row.id)


def test_reasons_are_persisted_with_rank_order(session: Session, scope_ids: dict[str, uuid.UUID]) -> None:
    from app.reasons.generator import generate_reasons

    row = repository.add_snapshot(session, payload=load_payload("case02"), **scope_ids)
    reasons = generate_reasons(MatchSnapshot.from_payload(row.payload))
    stored = repository.store_reasons(
        session, snapshot_row=row, reasons=reasons, created_by=scope_ids["created_by"]
    )
    assert [item.rank_index for item in stored] == [0, 1, 2, 3]
    reloaded = repository.load_reasons(session, row.id)
    assert [item.text for item in reloaded] == [reason.text for reason in reasons]


def test_health_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_endpoint_accepts_an_inline_snapshot(session: Session) -> None:
    app.dependency_overrides[get_session] = lambda: session
    try:
        client = TestClient(app)
        response = client.post("/api/v1/match/reasons", json={"snapshot": load_payload("case01")})
        assert response.status_code == 200
        body = response.json()
        assert body["run_id"] == "run-2040-case01"
        assert len(body["reasons"]) == 2
        assert set(body["reasons"][0]) == {"factor", "contribution", "text", "evidence"}
        assert set(body["reasons"][0]["evidence"][0]) == {
            "entity",
            "entity_id",
            "field_path",
            "value",
            "source_label",
            "updated_at",
        }
    finally:
        app.dependency_overrides.clear()


def test_endpoint_rejects_two_sources_at_once(session: Session) -> None:
    app.dependency_overrides[get_session] = lambda: session
    try:
        client = TestClient(app)
        response = client.post(
            "/api/v1/match/reasons",
            json={"snapshot": load_payload("case01"), "snapshot_id": str(uuid.uuid4())},
        )
        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_endpoint_reports_missing_snapshot(session: Session) -> None:
    app.dependency_overrides[get_session] = lambda: session
    try:
        client = TestClient(app)
        response = client.post("/api/v1/match/reasons", json={"snapshot_id": str(uuid.uuid4())})
        assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_endpoint_can_persist_generated_reasons(session: Session, scope_ids: dict[str, uuid.UUID]) -> None:
    row = repository.add_snapshot(session, payload=load_payload("case01"), **scope_ids)
    app.dependency_overrides[get_session] = lambda: session
    try:
        client = TestClient(app)
        response = client.post("/api/v1/match/reasons", json={"snapshot_id": str(row.id), "persist": True})
        assert response.status_code == 200
        assert len(repository.load_reasons(session, row.id)) == 2
    finally:
        app.dependency_overrides.clear()
