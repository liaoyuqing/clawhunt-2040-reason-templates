"""Acceptance tests for the environment contract.

The generation path never reads a database URL; only the service assembly does.
These tests pin that split so the offline suite keeps running with an empty
environment while a misconfigured server still fails loudly.
"""

from __future__ import annotations

import pytest

from app.config import ConfigError, Settings, get_settings
from app.reasons.generator import generate_reasons
from app.reasons.snapshot import MatchSnapshot

from tests.conftest import load_payload


def test_settings_require_a_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLAWHUNT_DATABASE_URL", raising=False)
    with pytest.raises(ConfigError):
        get_settings()


def test_settings_reject_a_blank_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLAWHUNT_DATABASE_URL", "   ")
    with pytest.raises(ConfigError):
        get_settings()


def test_settings_read_the_url_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLAWHUNT_DATABASE_URL", "sqlite+pysqlite://")
    settings = get_settings()
    assert isinstance(settings, Settings)
    assert settings.database_url == "sqlite+pysqlite://"


def test_generation_never_needs_the_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLAWHUNT_DATABASE_URL", raising=False)
    reasons = generate_reasons(MatchSnapshot.from_payload(load_payload("case02")))
    assert len(reasons) == 4
