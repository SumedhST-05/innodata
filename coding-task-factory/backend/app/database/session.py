"""SQLAlchemy engine and session utilities compatible with SQLite and PostgreSQL."""

from collections.abc import Generator
import logging

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.models.base import Base

logger = logging.getLogger(__name__)


def create_db_engine(database_url: str | None = None, echo: bool | None = None) -> Engine:
    """Create a SQLAlchemy engine configured for SQLite or PostgreSQL."""
    settings = get_settings()
    url = database_url or settings.database_url
    sql_echo = settings.database_echo if echo is None else echo

    connect_args: dict[str, object] = {}
    is_sqlite = url.startswith("sqlite")
    if is_sqlite:
        connect_args["check_same_thread"] = False

    db_engine = create_engine(
        url,
        echo=sql_echo,
        pool_pre_ping=True,
        connect_args=connect_args,
    )

    if is_sqlite:
        @event.listens_for(db_engine, "connect")
        def _enable_sqlite_fks(dbapi_conn, _connection_record) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return db_engine


engine = create_db_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db(target_engine: Engine | None = None) -> None:
    """Initialize database tables for registered ORM models."""
    Base.metadata.create_all(bind=target_engine or engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a scoped SQLAlchemy database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_health(db: Session | None = None) -> tuple[bool, str]:
    """Verify database connectivity with a lightweight SELECT 1 query."""
    owns_session = db is None
    session = db or SessionLocal()
    try:
        session.execute(text("SELECT 1"))
        dialect = session.bind.dialect.name if session.bind is not None else "unknown"
        return True, dialect
    except SQLAlchemyError as exc:
        logger.warning("Database health check failed: %s", exc)
        return False, "unavailable"
    finally:
        if owns_session:
            session.close()
