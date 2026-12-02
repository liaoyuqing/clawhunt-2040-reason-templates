"""Reason text templates.

This module is the single place that holds user-visible wording. Editing a
sentence here changes every generated reason that uses the same key, which is
why the generator never inlines text of its own.
"""

from __future__ import annotations

import string
from collections.abc import Mapping
from typing import Final


class UnknownTemplate(KeyError):
    """The requested template key is not registered."""


class MissingTemplateValue(KeyError):
    """The template asks for a variable the generator did not supply."""


TEMPLATES: Final[dict[str, str]] = {
    "complement": (
        "需求「{demand_type_name}」↔ 对方能力"
        "「{capability_name}·{capability_region}」（来源：{capability_source}，"
        "{capability_updated_month} 更新）"
    ),
    "chain": "双方同属「{track}」赛道，处于产业链上下游（来源：行业标签）",
    "region": (
        "双方同处「{region}」区域，便于就近对接（来源：{region_source}，"
        "{region_updated_month} 更新）"
    ),
    "tag_match": (
        "对方标签「{tag_name}」与需求「{demand_type_name}」同类"
        "（来源：{tag_source}，{tag_updated_month} 更新）"
    ),
}

TEMPLATE_KEYS: Final[tuple[str, ...]] = tuple(TEMPLATES)


def get_template(key: str) -> str:
    try:
        return TEMPLATES[key]
    except KeyError as exc:
        raise UnknownTemplate(key) from exc


def render(key: str, values: Mapping[str, str]) -> str:
    """Render one template with the supplied values.

    Formatting is a single pass over the template, so a value that happens to
    contain braces is copied verbatim and never re-expanded. Only the template
    itself is parsed; a placeholder left unresolved there is an error, never a
    silently truncated sentence.
    """

    template = get_template(key)
    try:
        return template.format(**values)
    except KeyError as exc:
        raise MissingTemplateValue(f"{key}:{exc}") from exc


def variables_of(key: str) -> tuple[str, ...]:
    """Template variable names used by one template, in source order."""

    names = [field for _, field, _, _ in string.Formatter().parse(get_template(key)) if field]
    return tuple(names)
