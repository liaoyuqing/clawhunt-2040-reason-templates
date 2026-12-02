"""The template file is the only source of reason wording."""

from __future__ import annotations

import pytest

from app.reasons import templates
from app.reasons.safety import contains_contact_text, contains_relation_word
from app.reasons.snapshot import MatchSnapshot
from app.reasons.templates import TEMPLATES, TEMPLATE_KEYS, MissingTemplateValue, render, variables_of

from tests.conftest import load_payload

KNOWN_VARIABLES = {
    "demand_type_name",
    "capability_name",
    "capability_region",
    "capability_source",
    "capability_updated_month",
    "track",
    "region",
    "region_source",
    "region_updated_month",
    "tag_name",
    "tag_source",
    "tag_updated_month",
}

SAMPLE_VALUES = {name: "样本" for name in KNOWN_VARIABLES}


def test_registry_exposes_the_four_documented_keys() -> None:
    assert set(templates.TEMPLATE_KEYS) == {"complement", "chain", "region", "tag_match"}


@pytest.mark.parametrize("key", sorted(templates.TEMPLATE_KEYS))
def test_every_template_renders_without_leftover_braces(key: str) -> None:
    rendered = templates.render(key, SAMPLE_VALUES)
    assert rendered
    assert "{" not in rendered and "}" not in rendered


@pytest.mark.parametrize("key", sorted(templates.TEMPLATE_KEYS))
def test_template_variables_are_known(key: str) -> None:
    assert set(templates.variables_of(key)) <= KNOWN_VARIABLES


def test_complement_variables_are_in_source_order() -> None:
    assert templates.variables_of("complement") == (
        "demand_type_name",
        "capability_name",
        "capability_region",
        "capability_source",
        "capability_updated_month",
    )


def test_unknown_key_raises_unknown_template() -> None:
    with pytest.raises(templates.UnknownTemplate):
        templates.get_template("no_such_key")


def test_missing_value_raises_missing_template_value() -> None:
    with pytest.raises(templates.MissingTemplateValue):
        templates.render("chain", {"unrelated": "x"})


@pytest.mark.parametrize("key", sorted(templates.TEMPLATE_KEYS))
def test_templates_carry_no_contact_or_relation_wording(key: str) -> None:
    rendered = templates.render(key, SAMPLE_VALUES)
    assert not contains_contact_text(rendered)
    assert not contains_relation_word(rendered)


def test_editing_the_template_changes_the_sentence(monkeypatch: pytest.MonkeyPatch) -> None:
    before = templates.render("chain", {"track": "企业服务"})
    monkeypatch.setitem(templates.TEMPLATES, "chain", "双方同在「{track}」赛道")
    after = templates.render("chain", {"track": "企业服务"})
    assert before == "双方同属「企业服务」赛道，处于产业链上下游（来源：行业标签）"
    assert after == "双方同在「企业服务」赛道"
    assert before != after


def test_template_module_exposes_no_prebuilt_sentences() -> None:
    for key, text in templates.TEMPLATES.items():
        assert "{" in text, key + " must still contain template variables"

def test_every_planner_key_has_a_template_and_every_template_a_planner() -> None:
    from app.reasons.planner import PLANNERS

    assert set(PLANNERS) == set(TEMPLATE_KEYS) == {"complement", "chain", "region", "tag_match"}


def test_a_value_that_looks_like_a_placeholder_is_not_expanded_again() -> None:
    values = {name: "x" for name in variables_of("chain")}
    values["track"] = "{track} 与 {demand_type_name}"
    rendered = render("chain", values)
    assert "{track} 与 {demand_type_name}" in rendered


def test_a_template_variable_without_a_value_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(TEMPLATES, "chain", "双方同属「{track}」赛道 {ghost_field}")
    with pytest.raises(MissingTemplateValue):
        render("chain", {"track": "上下游"})


def test_an_unknown_key_plans_to_nothing_so_the_factor_is_dropped() -> None:
    from app.reasons.planner import plan_reason

    snapshot = MatchSnapshot.from_payload(load_payload("case01"))
    factor = snapshot.factors[0]
    assert plan_reason(snapshot, factor) is not None
    object.__setattr__(factor, "template_key", "not_a_key")
    assert plan_reason(snapshot, factor) is None

