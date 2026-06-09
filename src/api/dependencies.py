from __future__ import annotations
from typing import Generator

from sqlalchemy.orm import Session, sessionmaker

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        from ..main import build_engine
        _engine = build_engine()
    return _engine


def get_db() -> Generator[Session, None, None]:
    SessionLocal = sessionmaker(bind=get_engine())
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
