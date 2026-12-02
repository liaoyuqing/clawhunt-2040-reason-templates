"""SQLAlchemy 2.0 engine and session plumbing."""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

_ENGINES: dict[str, Engine] = {}


def get_engine() -> Engine:
    """Return the process-wide engine for the configured database URL."""

    settings = get_settings()
    engine = _ENGINES.get(settings.database_url)
    if engine is None:
        engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
        _ENGINES[settings.database_url] = engine
    return engine


def session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    return sessionmaker(bind=engine or get_engine(), expire_on_commit=False, future=True)


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""

    factory = session_factory()
    with factory() as session:
        yield session


def reset_engine_cache() -> None:
    """Test hook: forget cached engines."""

    _ENGINES.clear()
