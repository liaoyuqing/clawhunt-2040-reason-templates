"""Request and response bodies of the reason endpoint."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator


class ReasonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: uuid.UUID | None = None
    snapshot: dict[str, Any] | None = None
    persist: bool = False

    @model_validator(mode="after")
    def _exactly_one_source(self) -> "ReasonRequest":
        if (self.snapshot_id is None) == (self.snapshot is None):
            raise ValueError("provide exactly one of snapshot_id or snapshot")
        return self


class EvidenceOut(BaseModel):
    entity: str
    entity_id: str
    field_path: str
    value: str
    source_label: str
    updated_at: str


class ReasonOut(BaseModel):
    factor: str
    contribution: float
    text: str
    evidence: list[EvidenceOut]


class ReasonResponse(BaseModel):
    run_id: str
    reasons: list[ReasonOut]
