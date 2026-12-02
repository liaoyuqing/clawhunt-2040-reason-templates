"""POST /api/v1/match/reasons."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.schemas import ReasonRequest, ReasonResponse
from app.db import get_session
from app.reasons.generator import generate_reasons
from app.reasons.repository import SnapshotNotFound, get_snapshot_row, store_reasons
from app.reasons.snapshot import MatchSnapshot, SnapshotError

router = APIRouter(tags=["reasons"])


@router.post("/match/reasons", response_model=ReasonResponse)
def create_reasons(request: ReasonRequest, session: Session = Depends(get_session)) -> ReasonResponse:
    snapshot_row = None
    if request.snapshot_id is not None:
        try:
            snapshot_row = get_snapshot_row(session, request.snapshot_id)
        except SnapshotNotFound as exc:
            raise HTTPException(status_code=404, detail="snapshot not found") from exc
        snapshot = MatchSnapshot.from_payload(snapshot_row.payload)
    else:
        try:
            snapshot = MatchSnapshot.from_payload(request.snapshot or {})
        except SnapshotError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    reasons = generate_reasons(snapshot)
    if request.persist:
        if snapshot_row is None:
            raise HTTPException(status_code=422, detail="persist requires snapshot_id")
        store_reasons(session, snapshot_row=snapshot_row, reasons=reasons, created_by=snapshot_row.created_by)

    return ReasonResponse.model_validate(
        {"run_id": snapshot.run_id, "reasons": [reason.as_dict() for reason in reasons]}
    )
