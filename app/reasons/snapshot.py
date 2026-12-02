"""Match snapshot reader.

A snapshot is an immutable copy of everything one recommendation run is allowed
to look at. The reader maps an explicit allowlist of keys and never touches
anything else, so a snapshot that happens to carry phone numbers, staff remarks
or competitor relations cannot leak them by accident: those keys are simply not
copied into the views below.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

#: Factors whose template key may be omitted in the snapshot.
DEFAULT_TEMPLATE_BY_FACTOR: Final[dict[str, str]] = {
    "supply_demand_complement": "complement",
    "industry_chain": "chain",
    "region_proximity": "region",
    "capability_tag_match": "tag_match",
}


class SnapshotError(ValueError):
    """The snapshot payload does not satisfy the documented contract."""


def _require_mapping(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SnapshotError(f"{where} must be an object")
    return value


def _require_list(value: Any, where: str) -> list[Any]:
    if not isinstance(value, list):
        raise SnapshotError(f"{where} must be an array")
    return value


def _require_str(source: dict[str, Any], key: str, where: str) -> str:
    value = source.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SnapshotError(f"{where}.{key} must be a non-empty string")
    return value.strip()


def _require_number(source: dict[str, Any], key: str, where: str) -> float:
    value = source.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SnapshotError(f"{where}.{key} must be a number")
    return float(value)


def _optional_index(source: dict[str, Any], key: str) -> int | None:
    value = source.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SnapshotError(f"{key} must be a non-negative integer when present")
    return value


def parse_timestamp(value: str, where: str) -> datetime:
    text = value.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError as exc:
        raise SnapshotError(f"{where} must be an ISO-8601 timestamp") from exc


def month_label(value: str, where: str = "updated_at") -> str:
    """Render an ISO timestamp as the year-month label used in reason text."""

    moment = parse_timestamp(value, where)
    return f"{moment.year:04d}-{moment.month:02d}"


@dataclass(frozen=True)
class Capability:
    name: str
    region: str
    source: str
    updated_at: str
    field_prefix: str


@dataclass(frozen=True)
class Tag:
    name: str
    source: str
    updated_at: str
    field_prefix: str


@dataclass(frozen=True)
class Demand:
    entity_id: str
    demand_type_name: str
    track: str
    region: str
    source_label: str
    updated_at: str


@dataclass(frozen=True)
class Candidate:
    entity_id: str
    region: str
    region_source: str
    region_updated_at: str
    capabilities: tuple[Capability, ...]
    tags: tuple[Tag, ...]


@dataclass(frozen=True)
class Factor:
    name: str
    contribution: float
    template_key: str
    position: int
    capability_ref: int | None = None
    tag_ref: int | None = None


@dataclass(frozen=True)
class MatchSnapshot:
    run_id: str
    generated_at: str
    demand: Demand
    candidate: Candidate
    factors: tuple[Factor, ...]

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "MatchSnapshot":
        root = _require_mapping(payload, "snapshot")

        demand_raw = _require_mapping(root.get("demand"), "snapshot.demand")
        demand = Demand(
            entity_id=_require_str(demand_raw, "entity_id", "snapshot.demand"),
            demand_type_name=_require_str(demand_raw, "demand_type_name", "snapshot.demand"),
            track=_require_str(demand_raw, "track", "snapshot.demand"),
            region=_require_str(demand_raw, "region", "snapshot.demand"),
            source_label=_require_str(demand_raw, "source_label", "snapshot.demand"),
            updated_at=_require_str(demand_raw, "updated_at", "snapshot.demand"),
        )
        parse_timestamp(demand.updated_at, "snapshot.demand.updated_at")

        candidate_raw = _require_mapping(root.get("candidate"), "snapshot.candidate")
        capabilities: list[Capability] = []
        for index, item in enumerate(
            _require_list(candidate_raw.get("capabilities", []), "snapshot.candidate.capabilities")
        ):
            where = f"snapshot.candidate.capabilities[{index}]"
            cap_raw = _require_mapping(item, where)
            capabilities.append(
                Capability(
                    name=_require_str(cap_raw, "name", where),
                    region=_require_str(cap_raw, "region", where),
                    source=_require_str(cap_raw, "source", where),
                    updated_at=_require_str(cap_raw, "updated_at", where),
                    field_prefix=f"company.capabilities[{index}]",
                )
            )
            parse_timestamp(capabilities[-1].updated_at, where + ".updated_at")

        tags: list[Tag] = []
        for index, item in enumerate(_require_list(candidate_raw.get("tags", []), "snapshot.candidate.tags")):
            where = f"snapshot.candidate.tags[{index}]"
            tag_raw = _require_mapping(item, where)
            tags.append(
                Tag(
                    name=_require_str(tag_raw, "name", where),
                    source=_require_str(tag_raw, "source", where),
                    updated_at=_require_str(tag_raw, "updated_at", where),
                    field_prefix=f"company.tags[{index}]",
                )
            )
            parse_timestamp(tags[-1].updated_at, where + ".updated_at")

        candidate = Candidate(
            entity_id=_require_str(candidate_raw, "entity_id", "snapshot.candidate"),
            region=_require_str(candidate_raw, "region", "snapshot.candidate"),
            region_source=_require_str(candidate_raw, "region_source", "snapshot.candidate"),
            region_updated_at=_require_str(candidate_raw, "region_updated_at", "snapshot.candidate"),
            capabilities=tuple(capabilities),
            tags=tuple(tags),
        )
        parse_timestamp(candidate.region_updated_at, "snapshot.candidate.region_updated_at")

        factors: list[Factor] = []
        raw_factors = _require_list(root.get("factors"), "snapshot.factors")
        for position, item in enumerate(raw_factors):
            where = f"snapshot.factors[{position}]"
            factor_raw = _require_mapping(item, where)
            name = _require_str(factor_raw, "factor", where)
            template_key = factor_raw.get("template_key")
            if template_key is None:
                template_key = DEFAULT_TEMPLATE_BY_FACTOR.get(name)
                if template_key is None:
                    raise SnapshotError(f"{where}.template_key is required for factor {name}")
            if not isinstance(template_key, str) or not template_key.strip():
                raise SnapshotError(f"{where}.template_key must be a non-empty string")
            factors.append(
                Factor(
                    name=name,
                    contribution=_require_number(factor_raw, "contribution", where),
                    template_key=template_key.strip(),
                    position=position,
                    capability_ref=_optional_index(factor_raw, "capability_ref"),
                    tag_ref=_optional_index(factor_raw, "tag_ref"),
                )
            )

        return cls(
            run_id=_require_str(root, "run_id", "snapshot"),
            generated_at=_require_str(root, "generated_at", "snapshot"),
            demand=demand,
            candidate=candidate,
            factors=tuple(factors),
        )
