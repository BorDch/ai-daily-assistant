from __future__ import annotations

import logging
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker, declarative_base

from config.settings import AppSettings

Base = declarative_base()


def make_connection_url(settings: AppSettings) -> URL:
    return URL.create(
        drivername="postgresql+psycopg",
        username=settings.db.user,
        password=settings.db.password,
        host=settings.db.host,
        port=settings.db.port,
        database=settings.db.name,
    )


def create_session_factory(settings: AppSettings):
    url = make_connection_url(settings)
    logging.info("db_connect_url %s", url)
    engine = create_engine(
        url,
        echo=False,
        future=True,
        pool_size=10,           # Базовый размер пула
        max_overflow=20,        # Дополнительные соединения при пиковой нагрузке
        pool_pre_ping=True,     # Проверка живости соединений
        pool_recycle=3600,      # Переподключение каждый час
    )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    return engine, SessionLocal


def health_check(engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:  # noqa: BLE001
        logging.error("DB health check failed: %s", exc)
        return False


@contextmanager
def session_scope(SessionLocal):
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


__all__ = ["Base", "create_session_factory", "session_scope", "health_check", "make_connection_url"]
