"""Factor to text-variable mapping.

Each factor kind knows which snapshot fields it may read. Keeping the mapping
here (rather than inside the generator) makes the field allowlist reviewable in
one place.
"""

from __future__ import annotations

from typing import Final

from app.reasons.plan import Evidence, ReasonPlan
from app.reasons.snapshot import Capability, Factor, MatchSnapshot, Tag, month_label


def _first_index(length: int, requested: int | None) -> int | None:
    if length == 0:
        return None
    if requested is None:
        return 0
    if 0 <= requested < length:
        return requested
    return None


def _complement(snapshot: MatchSnapshot, factor: Factor) -> ReasonPlan | None:
    capabilities = snapshot.candidate.capabilities
    index = _first_index(len(capabilities), factor.capability_ref)
    if index is None:
        return None
    capability: Capability = capabilities[index]
    demand = snapshot.demand
    candidate = snapshot.candidate
    values = {
        "demand_type_name": demand.demand_type_name,
        "capability_name": capability.name,
        "capability_region": capability.region,
        "capability_source": capability.source,
        "capability_updated_month": month_label(capability.updated_at, capability.field_prefix + ".updated_at"),
    }
    origins = {
        "demand_type_name": "demand.demand_type_name",
        "capability_name": capability.field_prefix + ".name",
        "capability_region": capability.field_prefix + ".region",
        "capability_source": capability.field_prefix + ".source",
        "capability_updated_month": capability.field_prefix + ".updated_at",
    }
    evidence = (
        Evidence("demand_item", demand.entity_id, "demand.demand_type_name", demand.demand_type_name, demand.source_label, demand.updated_at),
        Evidence("company", candidate.entity_id, capability.field_prefix + ".name", capability.name, capability.source, capability.updated_at),
        Evidence("company", candidate.entity_id, capability.field_prefix + ".region", capability.region, capability.source, capability.updated_at),
    )
    return ReasonPlan(values=values, origins=origins, evidence=evidence)


def _chain(snapshot: MatchSnapshot, factor: Factor) -> ReasonPlan | None:
    demand = snapshot.demand
    candidate = snapshot.candidate
    match: Tag | None = None
    if factor.tag_ref is not None and 0 <= factor.tag_ref < len(candidate.tags):
        candidate_tag = candidate.tags[factor.tag_ref]
        if candidate_tag.name == demand.track:
            match = candidate_tag
    if match is None:
        for tag in candidate.tags:
            if tag.name == demand.track:
                match = tag
                break
    if match is None:
        return None
    values = {"track": demand.track}
    origins = {"track": "demand.track"}
    evidence = (
        Evidence("demand_item", demand.entity_id, "demand.track", demand.track, demand.source_label, demand.updated_at),
        Evidence("company", candidate.entity_id, match.field_prefix + ".name", match.name, match.source, match.updated_at),
    )
    return ReasonPlan(values=values, origins=origins, evidence=evidence)


def _region(snapshot: MatchSnapshot, factor: Factor) -> ReasonPlan | None:
    demand = snapshot.demand
    candidate = snapshot.candidate
    if demand.region != candidate.region:
        return None
    values = {
        "region": candidate.region,
        "region_source": candidate.region_source,
        "region_updated_month": month_label(candidate.region_updated_at, "candidate.region_updated_at"),
    }
    origins = {
        "region": "company.region",
        "region_source": "company.region_source",
        "region_updated_month": "company.region_updated_at",
    }
    evidence = (
        Evidence("demand_item", demand.entity_id, "demand.region", demand.region, demand.source_label, demand.updated_at),
        Evidence("company", candidate.entity_id, "company.region", candidate.region, candidate.region_source, candidate.region_updated_at),
    )
    return ReasonPlan(values=values, origins=origins, evidence=evidence)


def _tag_match(snapshot: MatchSnapshot, factor: Factor) -> ReasonPlan | None:
    tags = snapshot.candidate.tags
    index = _first_index(len(tags), factor.tag_ref)
    if index is None:
        return None
    tag: Tag = tags[index]
    demand = snapshot.demand
    candidate = snapshot.candidate
    values = {
        "tag_name": tag.name,
        "tag_source": tag.source,
        "tag_updated_month": month_label(tag.updated_at, tag.field_prefix + ".updated_at"),
        "demand_type_name": demand.demand_type_name,
    }
    origins = {
        "tag_name": tag.field_prefix + ".name",
        "tag_source": tag.field_prefix + ".source",
        "tag_updated_month": tag.field_prefix + ".updated_at",
        "demand_type_name": "demand.demand_type_name",
    }
    evidence = (
        Evidence("demand_item", demand.entity_id, "demand.demand_type_name", demand.demand_type_name, demand.source_label, demand.updated_at),
        Evidence("company", candidate.entity_id, tag.field_prefix + ".name", tag.name, tag.source, tag.updated_at),
    )
    return ReasonPlan(values=values, origins=origins, evidence=evidence)


PLANNERS: Final[dict[str, object]] = {
    "complement": _complement,
    "chain": _chain,
    "region": _region,
    "tag_match": _tag_match,
}


def plan_reason(snapshot: MatchSnapshot, factor: Factor) -> ReasonPlan | None:
    planner = PLANNERS.get(factor.template_key)
    if planner is None:
        return None
    return planner(snapshot, factor)  # type: ignore[operator]
