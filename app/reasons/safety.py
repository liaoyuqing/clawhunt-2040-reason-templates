"""Output guards for generated reasons.

Three things must never reach a reason, no matter what the snapshot contains:
contact details of any kind, staff-only remarks, and competitor/conflict
relations. The snapshot reader already drops those fields by only mapping an
allowlist, so this module is the second line of defence: it inspects the values
that were actually used and the sentence that was actually produced.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

#: Field names that must never appear in an evidence field path.
CONTACT_FIELD_TOKENS: Final[tuple[str, ...]] = (
    "phone",
    "mobile",
    "tel",
    "email",
    "mail",
    "contact",
    "wechat",
    "weixin",
    "wxid",
    "qq",
    "im_handle",
    "address",
    "id_card",
    "idcard",
)

#: Field names reserved for staff remarks.
NOTE_FIELD_TOKENS: Final[tuple[str, ...]] = (
    "staff_note",
    "staff_remark",
    "remark",
    "comment",
    "memo",
    "note",
    "internal",
)

#: Field names that carry a competitor / conflict relation.
RELATION_FIELD_TOKENS: Final[tuple[str, ...]] = (
    "competitor",
    "competition",
    "conflict",
    "rival",
    "dispute",
    "relation_type",
)

#: Wording that would disclose a competitor or conflict relation.
RELATION_WORDS: Final[tuple[str, ...]] = ("竞争", "竞品", "冲突", "对抗", "同业对手", "竞争对手")

#: Separators (space, dash, dot, full stop, full-width space) may sit between digits.
PHONE_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"(?<!\d)(?:\+?86[\s-]?)?1[3-9](?:[\s.\-\u3000]?\d){9}(?!\d)"
)
EMAIL_PATTERN: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
#: Obfuscated mailboxes: name(at)host(dot)com, name [at] host [dot] com, name＠host。
OBFUSCATED_EMAIL_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"[A-Za-z0-9._%+-]{2,}\s*(?:\(at\)|\[at\]|＠|\s@\s)\s*[A-Za-z0-9-]{2,}"
    r"(?:\s*(?:\.|\(dot\)|\[dot\]|。)\s*[A-Za-z]{2,})+",
    re.IGNORECASE,
)
LONG_DIGITS_PATTERN: Final[re.Pattern[str]] = re.compile(r"(?<!\d)\d{11,}(?!\d)")

#: Text-level contact detectors, applied to every rendered sentence.
CONTACT_TEXT_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    PHONE_PATTERN,
    EMAIL_PATTERN,
    OBFUSCATED_EMAIL_PATTERN,
    LONG_DIGITS_PATTERN,
)


class UnsafeReason(ValueError):
    """A reason carried contact data, a staff remark or a relation wording."""


def normalize_path(field_path: str) -> str:
    """Lower-case and unify separators before token matching."""

    return field_path.strip().lower().replace("-", "_").replace(" ", "_")


def _hit_tokens(field_path: str, tokens: tuple[str, ...]) -> list[str]:
    normalized = normalize_path(field_path)
    return [token for token in tokens if token in normalized]


def contact_tokens_in_path(field_path: str) -> list[str]:
    return _hit_tokens(field_path, CONTACT_FIELD_TOKENS)


def note_tokens_in_path(field_path: str) -> list[str]:
    return _hit_tokens(field_path, NOTE_FIELD_TOKENS)


def relation_tokens_in_path(field_path: str) -> list[str]:
    return _hit_tokens(field_path, RELATION_FIELD_TOKENS)


def contains_contact_text(text: str) -> bool:
    """Detect contact data in any shape: full-width digits become ASCII first."""

    normalized = unicodedata.normalize("NFKC", text)
    return any(pattern.search(normalized) for pattern in CONTACT_TEXT_PATTERNS)


def contains_relation_word(text: str) -> bool:
    return any(word in text for word in RELATION_WORDS)


def check_value(value: str, *, field_path: str) -> None:
    """Raise if one template variable is not safe to expose."""

    if contains_contact_text(value):
        raise UnsafeReason(f"{field_path}: contact pattern in value")
    if contact_tokens_in_path(field_path):
        raise UnsafeReason(f"{field_path}: contact field")
    if note_tokens_in_path(field_path):
        raise UnsafeReason(f"{field_path}: staff remark field")
    if relation_tokens_in_path(field_path):
        raise UnsafeReason(f"{field_path}: relation field")


def check_text(text: str) -> None:
    """Raise if the rendered sentence is not safe to expose."""

    if contains_contact_text(text):
        raise UnsafeReason("contact pattern in rendered text")
    if contains_relation_word(text):
        raise UnsafeReason("competitor or conflict wording in rendered text")


def check_evidence_path(field_path: str) -> None:
    if contact_tokens_in_path(field_path):
        raise UnsafeReason(f"{field_path}: contact field")
    if note_tokens_in_path(field_path):
        raise UnsafeReason(f"{field_path}: staff remark field")
    if relation_tokens_in_path(field_path):
        raise UnsafeReason(f"{field_path}: relation field")
