"""The template file is the only source of reason wording."""

from __future__ import annotations

import pytest

from app.reasons import templates
from app.reasons.safety import contains_contact_text, contains_relation_word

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
