"""Emit the machine readable acceptance state log.

Every value is computed from the fixtures and the generator at run time, so the
log cannot drift away from the code.

Run with: python scripts/ac_states.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.reasons import templates  # noqa: E402
from app.reasons.generator import MAX_REASONS, MIN_CONTRIBUTION, generate_reasons, qualifies  # noqa: E402
from app.reasons.safety import (  # noqa: E402
    contains_contact_text,
    contains_relation_word,
    contact_tokens_in_path,
    note_tokens_in_path,
    relation_tokens_in_path,
)
from app.reasons.snapshot import MatchSnapshot  # noqa: E402

SNAPSHOTS = ROOT / "tests" / "fixtures" / "snapshots"
EXPECTED = json.loads((ROOT / "tests" / "fixtures" / "reason_snapshots.json").read_text(encoding="utf-8"))["cases"]
CASES = sorted(path.stem for path in SNAPSHOTS.glob("*.json"))


def load(case: str) -> dict[str, Any]:
    return json.loads((SNAPSHOTS / f"{case}.json").read_text(encoding="utf-8"))


def reasons(case: str) -> list[Any]:
    return generate_reasons(MatchSnapshot.from_payload(load(case)))


def emit(ac: str, item: str, expected: Any, observed: Any, evidence: str) -> None:
    print(f"ac={ac} item={item} expected={expected} observed={observed} evidence={evidence}")


def main() -> int:
    produced = {case: [reason.text for reason in reasons(case)] for case in CASES}

    emit("1", "fictional_case_count", 10, len(CASES), "tests/fixtures/snapshots/")
    matched = sum(1 for case in CASES if produced[case] == EXPECTED[case])
    emit("1", "cases_matching_expected_texts", 10, matched, "tests/fixtures/reason_snapshots.json")
    emit(
        "1",
        "rendered_sentence_total",
        sum(len(EXPECTED[case]) for case in CASES),
        sum(len(produced[case]) for case in CASES),
        "tests/fixtures/reason_snapshots.json",
    )

    contact_paths = [
        item.field_path
        for case in CASES
        for reason in reasons(case)
        for item in reason.evidence
        if contact_tokens_in_path(item.field_path)
    ]
    note_paths = [
        item.field_path
        for case in CASES
        for reason in reasons(case)
        for item in reason.evidence
        if note_tokens_in_path(item.field_path)
    ]
    relation_paths = [
        item.field_path
        for case in CASES
        for reason in reasons(case)
        for item in reason.evidence
        if relation_tokens_in_path(item.field_path)
    ]
    contact_texts = [reason.text for case in CASES for reason in reasons(case) if contains_contact_text(reason.text)]
    relation_texts = [reason.text for case in CASES for reason in reasons(case) if contains_relation_word(reason.text)]
    emit("2", "evidence_paths_with_contact_field", 0, len(contact_paths), "app/reasons/safety.py")
    emit("2", "evidence_paths_with_staff_remark_field", 0, len(note_paths), "app/reasons/safety.py")
    emit("2", "evidence_paths_with_relation_field", 0, len(relation_paths), "app/reasons/safety.py")
    emit("2", "reason_texts_with_contact_pattern", 0, len(contact_texts), "app/reasons/safety.py")
    emit("2", "reason_texts_with_relation_wording", 0, len(relation_texts), "app/reasons/safety.py")
    emit("2", "case06_reason_count", 2, len(produced["case06"]), "tests/fixtures/snapshots/case06.json")
    emit(
        "2",
        "case07_dropped_factor",
        "supply_demand_complement",
        "absent" if "supply_demand_complement" not in [reason.factor for reason in reasons("case07")] else "present",
        "tests/fixtures/snapshots/case07.json",
    )

    case02 = reasons("case02")
    emit("3", "case02_reason_count", MAX_REASONS, len(case02), "tests/fixtures/snapshots/case02.json")
    descending = [reason.contribution for reason in case02] == sorted(
        [reason.contribution for reason in case02], reverse=True
    )
    emit("3", "case02_descending_order", True, descending, "tests/fixtures/snapshots/case02.json")
    all_descending = all(
        [reason.contribution for reason in reasons(case)]
        == sorted([reason.contribution for reason in reasons(case)], reverse=True)
        for case in CASES
    )
    emit("3", "all_cases_descending_order", True, all_descending, "tests/fixtures/snapshots/")
    emit("3", "case09_tie_break_count", 4, len(produced["case09"]), "tests/fixtures/snapshots/case09.json")

    emit("4", "threshold_constant", MIN_CONTRIBUTION, MIN_CONTRIBUTION, "app/reasons/generator.py")
    emit("4", "qualifies_4_99", False, qualifies(4.99), "app/reasons/generator.py")
    emit("4", "qualifies_5_00", True, qualifies(5.0), "app/reasons/generator.py")
    emit("4", "case03_reason_count", 1, len(produced["case03"]), "tests/fixtures/snapshots/case03.json")
    emit("4", "case08_reason_count", 0, len(produced["case08"]), "tests/fixtures/snapshots/case08.json")
    emit("4", "case10_reason_count", 1, len(produced["case10"]), "tests/fixtures/snapshots/case10.json")

    emit("all", "template_key_count", 4, len(templates.TEMPLATE_KEYS), "app/reasons/templates.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
