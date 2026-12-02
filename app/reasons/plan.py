"""Value objects shared by the reason pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Evidence:
    """One field the reason text was built from."""

    entity: str
    entity_id: str
    field_path: str
    value: str
    source_label: str
    updated_at: str

    def as_dict(self) -> dict[str, str]:
        return {
            "entity": self.entity,
            "entity_id": self.entity_id,
            "field_path": self.field_path,
            "value": self.value,
            "source_label": self.source_label,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class Reason:
    """One rendered reason plus its traceable evidence."""

    factor: str
    contribution: float
    text: str
    evidence: tuple[Evidence, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "factor": self.factor,
            "contribution": self.contribution,
            "text": self.text,
            "evidence": [item.as_dict() for item in self.evidence],
        }


@dataclass(frozen=True)
class ReasonPlan:
    """Everything needed to render and verify one reason."""

    values: dict[str, str]
    origins: dict[str, str]
    evidence: tuple[Evidence, ...]
