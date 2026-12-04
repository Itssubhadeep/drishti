"""Database engine and session helpers."""
from collections.abc import Iterator

from sqlalchemy import inspect, text
from sqlmodel import Session, SQLModel, create_engine

from app.config import get_settings

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        url = get_settings().database_url
        args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        _engine = create_engine(url, connect_args=args)
    return _engine


def set_engine(engine) -> None:
    """Used by tests to point the app at a temporary database."""
    global _engine
    _engine = engine


def _add_missing_columns(engine) -> None:
    """Tiny migration: add columns introduced in later phases to an existing database.

    For a final deployment use a real migration tool (Alembic)."""
    insp = inspect(engine)
    for table in SQLModel.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        have = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name in have:
                continue
            ddl_type = col.type.compile(dialect=engine.dialect)
            default = col.default.arg if col.default is not None and not callable(col.default.arg) else None
            default_sql = f" DEFAULT '{default}'" if isinstance(default, str) else ""
            with engine.begin() as conn:
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {ddl_type}{default_sql}'))


def init_db() -> None:
    from app import models  # noqa: F401  (registers tables)
    engine = get_engine()
    SQLModel.metadata.create_all(engine)
    _add_missing_columns(engine)


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
