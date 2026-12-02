"""Negative controls for the acceptance criteria.

Each control breaks exactly one rule on purpose and then evaluates the same
predicate the acceptance test evaluates. If the control does not turn that
predicate into False, the corresponding test would be passing for the wrong
reason, and this script exits non-zero.

Run with: python scripts/reverse_control.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.reasons import generator  # noqa: E402
from app.reasons.snapshot import MatchSnapshot  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "snapshots"
CHAIN_ONLY = ["双方同属「企业服务」赛道，处于产业链上下游（来源：行业标签）"]
PHONE_FRAGMENT = "13700003333"


def load(case: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{case}.json").read_text(encoding="utf-8"))


def texts(case: str) -> list[str]:
    return [reason.text for reason in generator.generate_reasons(MatchSnapshot.from_payload(load(case)))]


def contributions(case: str) -> list[float]:
    return [reason.contribution for reason in generator.generate_reasons(MatchSnapshot.from_payload(load(case)))]


def ac4_predicate() -> bool:
    """The assertion used by test_boundary_4_99_is_below_the_threshold."""

    return texts("case03") == CHAIN_ONLY


def ac3_predicate() -> bool:
    """The assertion used by test_contributions_are_strictly_non_increasing."""

    values = contributions("case02")
    return values == sorted(values, reverse=True) and len(values) == generator.MAX_REASONS


def ac2_predicate() -> bool:
    """The assertion used by test_factor_whose_source_carries_a_phone_number_is_dropped."""

    produced = texts("case07")
    return all(PHONE_FRAGMENT not in text for text in produced) and len(produced) == 2


def run_control(name: str, apply: Callable[[], None], restore: Callable[[], None], predicate: Callable[[], bool]) -> bool:
    before = predicate()
    apply()
    try:
        after = predicate()
    finally:
        restore()
    recovered = predicate()
    verdict = "PASS" if (before and not after and recovered) else "FAIL"
    print(
        f"control={name} before={before} after_break={after} after_restore={recovered} verdict={verdict}"
    )
    return verdict == "PASS"


def main() -> int:
    outcomes: list[bool] = []

    # Control 1: lower the contribution threshold from 5.0 to 0.0.
    original_min = generator.MIN_CONTRIBUTION

    def break_threshold() -> None:
        generator.MIN_CONTRIBUTION = 0.0

    def restore_threshold() -> None:
        generator.MIN_CONTRIBUTION = original_min

    outcomes.append(
        run_control("AC4-contribution-threshold-5-to-0", break_threshold, restore_threshold, ac4_predicate)
    )

    # Control 2: sort contributions ascending instead of descending.
    original_rank = generator.rank_factors

    def ascending_rank(factors: Any) -> list[Any]:
        eligible = [factor for factor in factors if generator.qualifies(factor.contribution)]
        eligible.sort(key=lambda factor: (factor.contribution, factor.position))
        return eligible[: generator.MAX_REASONS]

    def break_order() -> None:
        generator.rank_factors = ascending_rank

    def restore_order() -> None:
        generator.rank_factors = original_rank

    outcomes.append(run_control("AC3-sort-ascending-instead-of-descending", break_order, restore_order, ac3_predicate))

    # Control 3: remove the contact guards that build_reason calls.
    original_checks = (
        generator.check_value,
        generator.check_text,
        generator.check_evidence_path,
    )

    def noop(*args: Any, **kwargs: Any) -> None:
        return None

    def break_guards() -> None:
        generator.check_value = noop
        generator.check_text = noop
        generator.check_evidence_path = noop

    def restore_guards() -> None:
        generator.check_value, generator.check_text, generator.check_evidence_path = original_checks

    outcomes.append(run_control("AC2-remove-contact-guards", break_guards, restore_guards, ac2_predicate))

    passed = sum(1 for outcome in outcomes if outcome)
    print(f"RESULT={'PASS' if passed == len(outcomes) else 'FAIL'} controls={passed}/{len(outcomes)}")
    return 0 if passed == len(outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
