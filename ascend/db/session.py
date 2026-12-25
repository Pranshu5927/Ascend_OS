"""Engine and sessions. SQLite now; the URL can point at Postgres when hosted."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from ascend.config import get_settings
from ascend.db.models import Base, User

_engine: Engine | None = None
_factory: sessionmaker[Session] | None = None


def make_engine(url: str) -> Engine:
    is_sqlite = url.startswith("sqlite")
    engine = create_engine(url, connect_args={"check_same_thread": False} if is_sqlite else {})
    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _pragmas(conn, _):
            cur = conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")  # the API reads while an agent run writes
            cur.close()
    return engine


def init_db(url: str | None = None) -> Engine:
    """Create the tables (if missing) and the single local user."""
    global _engine, _factory
    settings = get_settings()
    if url is None:
        settings.storage_dir.mkdir(parents=True, exist_ok=True)
        url = settings.db_url
    _engine = make_engine(url)
    Base.metadata.create_all(_engine)
    _add_missing_columns(_engine)
    _factory = sessionmaker(_engine, expire_on_commit=False)
    with _factory() as s:
        if s.get(User, 1) is None:
            s.add(User(id=1, name="me"))
            s.commit()
    return _engine


def _add_missing_columns(engine: Engine) -> None:
    """create_all makes new tables but never changes old ones. Until there is a real migration tool,
    add new nullable columns to existing tables so a local database keeps working."""
    existing = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not existing.has_table(table.name):
                continue
            have = {c["name"] for c in existing.get_columns(table.name)}
            for column in table.columns:
                if column.name not in have and column.nullable:
                    kind = column.type.compile(dialect=engine.dialect)
                    conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN "{column.name}" {kind}'))


@contextmanager
def session() -> Iterator[Session]:
    if _factory is None:
        init_db()
    with _factory() as s:
        yield s
