from __future__ import annotations

from functools import lru_cache
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from fastapi import HTTPException

from .settings import DATABASE_URL


class Base(DeclarativeBase):
    pass


class DatabaseNotConfigured(RuntimeError):
    pass


def make_engine(url: str | None = None):
    target = url if url is not None else DATABASE_URL
    if not target:
        raise DatabaseNotConfigured("Set PINTIG_DATABASE_URL to a PostgreSQL connection string.")
    options = {"pool_pre_ping": True}
    if target.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}
    return create_engine(target, **options)


def make_session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session():
    try:
        factory = _default_session_factory()
    except DatabaseNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    session = factory()
    try:
        yield session
    finally:
        session.close()


@lru_cache(maxsize=1)
def _default_session_factory():
    return make_session_factory(make_engine())
