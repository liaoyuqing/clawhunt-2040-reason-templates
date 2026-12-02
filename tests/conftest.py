"""Shared test fixtures.

All fixture data is fictional: the snapshots under tests/fixtures/snapshots are
invented companies and invented people, and the ids are opaque labels rather
than real identifiers.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base

FIXTURES = Path(__file__).parent / "fixtures"
SNAPSHOT_DIR = FIXTURES / "snapshots"


def load_payload(case: str) -> dict[str, Any]:
    return json.loads((SNAPSHOT_DIR / f"{case}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def expected_cases() -> dict[str, list[str]]:
    payload = json.loads((FIXTURES / "reason_snapshots.json").read_text(encoding="utf-8"))
    return payload["cases"]


@pytest.fixture(scope="session")
def case_names() -> list[str]:
    return sorted(path.stem for path in SNAPSHOT_DIR.glob("*.json"))


@pytest.fixture()
def engine() -> Iterator[Engine]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def session(engine: Engine) -> Iterator[Session]:
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    with factory() as db:
        yield db


@pytest.fixture()
def scope_ids() -> dict[str, uuid.UUID]:
    return {"org_id": uuid.uuid4(), "site_id": uuid.uuid4(), "created_by": uuid.uuid4()}
