"""Acceptance tests for structured reason generation."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from app.reasons import templates
from app.reasons.generator import MAX_REASONS, MIN_CONTRIBUTION, generate_reasons, qualifies, rank_factors
from app.reasons.safety import (
    UnsafeReason,
    check_evidence_path,
    check_text,
    contains_contact_text,
    contains_relation_word,
)
from app.reasons.snapshot import MatchSnapshot

from tests.conftest import SNAPSHOT_DIR, load_payload

CASE_NAMES = ["case01", "case02", "case03", "case04", "case05", "case06", "case07", "case08", "case09", "case10"]


def reasons_for(case: str) -> list:
    return generate_reasons(MatchSnapshot.from_payload(load_payload(case)))


def build_payload(**overrides: object) -> dict:
    payload = copy.deepcopy(load_payload("case01"))
    payload.update(overrides)
    return payload


# --------------------------------------------------------------------------
# AC1: ten fictional cases match the expected text snapshot word for word.
# --------------------------------------------------------------------------


@pytest.mark.parametrize("case", CASE_NAMES)
def test_reasons_match_the_expected_snapshot(case: str, expected_cases: dict[str, list[str]]) -> None:
    produced = [reason.text for reason in reasons_for(case)]
    assert produced == expected_cases[case]


def test_the_snapshot_file_covers_exactly_the_ten_cases(expected_cases: dict[str, list[str]]) -> None:
    assert sorted(expected_cases) == CASE_NAMES
    assert sorted(path.stem for path in SNAPSHOT_DIR.glob("*.json")) == CASE_NAMES


def test_generated_count_never_exceeds_the_expected_count(expected_cases: dict[str, list[str]]) -> None:
    for case in CASE_NAMES:
        assert len(reasons_for(case)) == len(expected_cases[case])


def test_expected_snapshot_is_a_real_file_not_an_inline_literal() -> None:
    raw = (SNAPSHOT_DIR.parent / "reason_snapshots.json").read_text(encoding="utf-8")
    assert json.loads(raw)["cases"]["case01"][0].startswith("需求「找客户」")


# --------------------------------------------------------------------------
# AC2: no contact detail, staff remark or competitor relation in the output.
# --------------------------------------------------------------------------


def test_evidence_field_paths_never_point_at_contact_fields() -> None:
    paths = [item.field_path for reason in reasons_for("case06") for item in reason.evidence]
    lowered = " ".join(paths).lower()
    for token in ("phone", "mobile", "email", "contact", "wechat", "tel"):
        assert token not in lowered


def test_reason_text_never_contains_contact_shapes() -> None:
    for case in CASE_NAMES:
        for reason in reasons_for(case):
            assert not contains_contact_text(reason.text), (case, reason.text)


def test_staff_remark_never_reaches_text_or_evidence() -> None:
    payload = load_payload("case06")
    reasons = reasons_for("case06")
    assert reasons
    joined = " ".join(reason.text for reason in reasons)
    assert "客户嫌贵" not in joined
    assert "脾气差" not in joined
    assert "内部备注" not in joined
    assert payload["candidate"]["staff_note"] not in joined
    for reason in reasons:
        for item in reason.evidence:
            assert "staff" not in item.field_path.lower()
            assert "remark" not in item.field_path.lower()


def test_competitor_and_conflict_relations_are_ignored() -> None:
    payload = load_payload("case06")
    assert payload["relations"]
    for reason in reasons_for("case06"):
        assert not contains_relation_word(reason.text)
        for item in reason.evidence:
            assert "relation" not in item.field_path.lower()
            assert "competitor" not in item.field_path.lower()


def test_factor_whose_source_carries_a_phone_number_is_dropped() -> None:
    reasons = reasons_for("case07")
    factors = [reason.factor for reason in reasons]
    assert "supply_demand_complement" not in factors
    assert factors == ["industry_chain", "region_proximity"]


def test_the_guard_rejects_a_phone_number() -> None:
    with pytest.raises(UnsafeReason):
        check_text("联系 13700009999 对接")


def test_the_guard_rejects_an_email_address() -> None:
    with pytest.raises(UnsafeReason):
        check_text("发信到 member-b@example-fake.test")


def test_the_guard_rejects_competitor_wording() -> None:
    with pytest.raises(UnsafeReason):
        check_text("这家是我们的竞争对手")


def test_the_guard_rejects_a_contact_field_path() -> None:
    with pytest.raises(UnsafeReason):
        check_evidence_path("company.contacts.phone")


def test_the_guard_rejects_a_staff_remark_field_path() -> None:
    with pytest.raises(UnsafeReason):
        check_evidence_path("company.staff_note")


def test_guard_accepts_a_clean_sentence() -> None:
    check_text("双方同属「企业服务」赛道，处于产业链上下游（来源：行业标签）")
    check_evidence_path("company.capabilities[0].name")


# --------------------------------------------------------------------------
# AC3: at most four reasons, ordered by descending contribution.
# --------------------------------------------------------------------------


def test_six_qualifying_factors_yield_exactly_four_reasons() -> None:
    assert len(reasons_for("case02")) == MAX_REASONS


def test_contributions_are_strictly_non_increasing() -> None:
    for case in CASE_NAMES:
        values = [reason.contribution for reason in reasons_for(case)]
        assert values == sorted(values, reverse=True), case


def test_rank_factors_keeps_every_qualifying_factor() -> None:
    snapshot = MatchSnapshot.from_payload(load_payload("case02"))
    ranked = rank_factors(snapshot.factors)
    assert len(ranked) == 6
    assert [factor.contribution for factor in ranked] == [12.0, 9.0, 8.5, 8.0, 6.5, 5.0]


def test_rank_factors_drops_a_factor_below_the_threshold_before_ranking() -> None:
    snapshot = MatchSnapshot.from_payload(load_payload("case03"))
    ranked = rank_factors(snapshot.factors)
    assert [factor.contribution for factor in ranked] == [5.0]
    assert all(qualifies(factor.contribution) for factor in ranked)


def test_a_lower_ranked_factor_takes_the_slot_of_an_unstatable_one() -> None:
    """Backfill: the cap applies to produced reasons, not to the ranked list."""

    from app.reasons import generator as generator_module

    snapshot = MatchSnapshot.from_payload(load_payload("case02"))
    ranked = rank_factors(snapshot.factors)
    highest = ranked[0]
    assert highest.contribution == 12.0
    real_build = generator_module.build_reason

    def refuse_the_highest(snap: MatchSnapshot, factor: object) -> object:
        if factor is highest:
            return None
        return real_build(snap, factor)  # type: ignore[arg-type]

    original = generator_module.build_reason
    generator_module.build_reason = refuse_the_highest  # type: ignore[assignment]
    try:
        produced = generator_module.generate_reasons(snapshot)
    finally:
        generator_module.build_reason = original  # type: ignore[assignment]

    contributions = [reason.contribution for reason in produced]
    assert len(produced) == MAX_REASONS
    assert contributions == [9.0, 8.5, 8.0, 6.5]
    assert 12.0 not in contributions


def test_ties_keep_the_snapshot_order() -> None:
    produced = [reason.text for reason in reasons_for("case09")]
    assert produced[0].startswith("对方标签「产业园区」")
    assert produced[1].startswith("双方同处「华南」")
    assert produced[2].startswith("双方同属「产业园区」")
    assert produced[3].startswith("需求「找渠道」")


def test_a_fifth_qualifying_factor_is_cut_off() -> None:
    texts = [reason.text for reason in reasons_for("case09")]
    assert all("上下游」与需求" not in text for text in texts)


# --------------------------------------------------------------------------
# AC4: a factor below contribution 5 does not produce a reason.
# --------------------------------------------------------------------------


def test_boundary_4_99_is_below_the_threshold() -> None:
    assert qualifies(4.99) is False
    texts = [reason.text for reason in reasons_for("case03")]
    assert texts == ["双方同属「企业服务」赛道，处于产业链上下游（来源：行业标签）"]


def test_boundary_5_00_is_at_the_threshold() -> None:
    assert qualifies(5.0) is True
    assert qualifies(5.0) is True


def test_negative_contribution_is_dropped() -> None:
    assert qualifies(-3.0) is False
    factors = [reason.factor for reason in reasons_for("case10")]
    assert factors == ["industry_chain"]


def test_all_factors_below_the_threshold_yield_no_reason() -> None:
    assert reasons_for("case08") == []


def test_threshold_constant_is_five() -> None:
    assert MIN_CONTRIBUTION == 5.0


# --------------------------------------------------------------------------
# Evidence shape and traceability.
# --------------------------------------------------------------------------


def test_every_evidence_item_has_the_six_documented_keys() -> None:
    for case in CASE_NAMES:
        for reason in reasons_for(case):
            assert reason.evidence
            for item in reason.evidence:
                assert set(item.as_dict()) == {
                    "entity",
                    "entity_id",
                    "field_path",
                    "value",
                    "source_label",
                    "updated_at",
                }
                assert item.as_dict() is not None


def test_evidence_values_come_from_the_snapshot() -> None:
    payload = load_payload("case01")
    reasons = reasons_for("case01")
    capability = payload["candidate"]["capabilities"][0]
    values = [item.value for item in reasons[0].evidence]
    assert capability["name"] in values
    assert capability["region"] in values
    assert payload["demand"]["demand_type_name"] in values


def test_every_quoted_fragment_inside_a_reason_is_traceable() -> None:
    for case in CASE_NAMES:
        for reason in reasons_for(case):
            fragments = [part for part in reason.text.split("「")[1:]]
            stripped = [part.split("」")[0].split("·")[0] for part in fragments]
            evidence_values = " | ".join(item.value for item in reason.evidence)
            for value in stripped:
                assert value in evidence_values, (case, value, evidence_values)


def test_regenerated_results_are_byte_identical() -> None:
    first = [reason.as_dict() for reason in reasons_for("case02")]
    second = [reason.as_dict() for reason in reasons_for("case02")]
    assert first == second


def test_no_language_model_dependency_exists_in_the_app() -> None:
    root = Path(__file__).resolve().parent.parent / "app"
    joined = "\n".join(path.read_text(encoding="utf-8") for path in root.rglob("*.py"))
    for needle in ("openai", "anthropic", "langchain", "transformers", "completion("):
        assert needle not in joined.lower()


# --------------------------------------------------------------------------
# Factors that cannot be stated from the snapshot are skipped, not guessed.
# --------------------------------------------------------------------------


def test_region_factor_is_skipped_when_the_two_regions_differ() -> None:
    factors = [reason.factor for reason in reasons_for("case04")]
    assert "region_proximity" not in factors


def test_chain_factor_is_skipped_when_no_tag_matches_the_track() -> None:
    payload = build_payload()
    payload["factors"] = [{"factor": "industry_chain", "contribution": 9.0, "template_key": "chain"}]
    payload["candidate"]["tags"] = [{"name": "无关标签", "source": "行业标签", "updated_at": "2026-09-01T00:00:00+00:00"}]
    assert generate_reasons(MatchSnapshot.from_payload(payload)) == []


def test_unknown_template_key_is_skipped() -> None:
    payload = build_payload()
    payload["factors"] = [{"factor": "mystery_factor", "contribution": 9.0, "template_key": "mystery_tpl"}]
    assert generate_reasons(MatchSnapshot.from_payload(payload)) == []


def test_referenced_capability_index_must_exist() -> None:
    payload = build_payload()
    payload["factors"] = [
        {"factor": "supply_demand_complement", "contribution": 9.0, "template_key": "complement", "capability_ref": 7}
    ]
    assert generate_reasons(MatchSnapshot.from_payload(payload)) == []


def test_template_edit_propagates_into_generated_reasons(monkeypatch: pytest.MonkeyPatch) -> None:
    original = reasons_for("case01")[1].text
    monkeypatch.setitem(
        templates.TEMPLATES,
        "chain",
        "双方同属「{track}」赛道，可在产业链上互相导流（来源：行业标签）",
    )
    changed = reasons_for("case01")[1].text
    assert original != changed
    assert changed == "双方同属「企业服务」赛道，可在产业链上互相导流（来源：行业标签）"

CONTACT_SHAPES = [
    "13812345678",
    "138 1234 5678",
    "138.1234.5678",
    "138-1234-5678",
    "+86 138 1234 5678",
    "请加 13812345678 细聊",
    "１２３４５６７８９０１２３",
]


@pytest.mark.parametrize("text", CONTACT_SHAPES)
def test_mobile_numbers_are_caught_in_every_separator_shape(text: str) -> None:
    assert contains_contact_text(text) is True
    with pytest.raises(UnsafeReason):
        check_text(text)


MAILBOX_SHAPES = [
    "abc@example.com",
    "abc(at)example.com",
    "abc [at] example [dot] com",
    "abc＠example.com",
    "abc (at) example (dot) com",
]


@pytest.mark.parametrize("text", MAILBOX_SHAPES)
def test_mailboxes_are_caught_including_obfuscated_ones(text: str) -> None:
    assert contains_contact_text(text) is True
    with pytest.raises(UnsafeReason):
        check_text(text)


BENIGN_TEXTS = [
    "2026 年 11 月更新过企业简介",
    "供需互补度 12.00 分",
    "覆盖 3 个能力标签",
]


@pytest.mark.parametrize("text", BENIGN_TEXTS)
def test_benign_sentences_are_not_flagged(text: str) -> None:
    assert contains_contact_text(text) is False
    check_text(text)
