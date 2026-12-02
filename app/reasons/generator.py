"""Structured reason generation.

The generator is intentionally plain: every sentence is produced by a template
from app.reasons.templates, every value is copied from the match snapshot of
the current run, and no language model is involved anywhere. That keeps each
run reproducible and lets every word in a reason be traced back to a field.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Final

from app.reasons import templates
from app.reasons.plan import Reason, ReasonPlan
from app.reasons.planner import plan_reason
from app.reasons.safety import UnsafeReason, check_evidence_path, check_text, check_value
from app.reasons.snapshot import Factor, MatchSnapshot

#: A factor must reach this contribution to earn a reason. The boundary is the
#: contract, so it lives in one constant instead of a literal at the call site.
MIN_CONTRIBUTION: Final[float] = 5.0

#: At most this many reasons per candidate.
MAX_REASONS: Final[int] = 4

#: Contribution is compared at this precision so 4.99 and 5.00 behave as
#: written in the acceptance criteria.
CONTRIBUTION_DECIMALS: Final[int] = 2


def qualifies(contribution: float) -> bool:
    """True when a factor reaches the contribution threshold."""

    return round(contribution, CONTRIBUTION_DECIMALS) >= MIN_CONTRIBUTION


def rank_factors(factors: Sequence[Factor]) -> list[Factor]:
    """Keep every qualifying factor, highest contribution first.

    Filtering by contribution happens here and only here, before anything is
    rendered, so a factor below the threshold can never occupy a slot. The cap
    of four is applied while reasons are produced, which lets a lower ranked
    qualifying factor take the place of one whose text cannot be stated safely.
    """

    eligible = [factor for factor in factors if qualifies(factor.contribution)]
    eligible.sort(key=lambda factor: (-factor.contribution, factor.position))
    return eligible


def generate_reasons(snapshot: MatchSnapshot) -> list[Reason]:
    """Generate the reasons of one candidate inside one snapshot."""

    reasons: list[Reason] = []
    for factor in rank_factors(snapshot.factors):
        reason = build_reason(snapshot, factor)
        if reason is None:
            continue
        reasons.append(reason)
        if len(reasons) == MAX_REASONS:
            break
    return reasons


def generate_reasons_from_payload(payload: dict[str, Any]) -> list[Reason]:
    return generate_reasons(MatchSnapshot.from_payload(payload))


def build_reason(snapshot: MatchSnapshot, factor: Factor) -> Reason | None:
    """Render one factor, or return None when it cannot be stated safely."""

    plan: ReasonPlan | None = plan_reason(snapshot, factor)
    if plan is None:
        return None
    try:
        for name, value in plan.values.items():
            check_value(value, field_path=plan.origins[name])
        text = templates.render(factor.template_key, plan.values)
        check_text(text)
        for item in plan.evidence:
            check_evidence_path(item.field_path)
    except UnsafeReason:
        return None
    except (templates.UnknownTemplate, templates.MissingTemplateValue):
        return None
    return Reason(
        factor=factor.name,
        contribution=round(factor.contribution, CONTRIBUTION_DECIMALS),
        text=text,
        evidence=plan.evidence,
    )
