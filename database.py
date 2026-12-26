from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker
from models import Base
from databases import Database
import os

# At the top of database.py
from dotenv import load_dotenv
load_dotenv()  # This loads the variables from .env

#DATABASE_URL = "postgresql://aditya:aditya123@localhost:5432/cricket_db"

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://aditya:aditya123@localhost:5432/cricket_db")

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

print(f"Connecting to database: {DATABASE_URL.split('@')[1] if '@' in DATABASE_URL else 'localhost'}")

DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "2"))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "1"))
DB_POOL_TIMEOUT = int(os.getenv("DB_POOL_TIMEOUT", "20"))
DB_POOL_RECYCLE = int(os.getenv("DB_POOL_RECYCLE", "1800"))
AUTO_CREATE_TABLES = os.getenv("AUTO_CREATE_TABLES", "false").lower() in {"1", "true", "yes"}
# Per-statement ceiling in ms; 0/unset = none. Only the web dyno sets it (Procfile): Heroku's
# router abandons a request at 30 s, but a runaway query would otherwise keep its pool slot
# while every other request queues behind it. Batch jobs share this engine and must not get it.
DB_STATEMENT_TIMEOUT_MS = int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "0") or 0)

print(
    "DB pool config:",
    f"pool_size={DB_POOL_SIZE}",
    f"max_overflow={DB_MAX_OVERFLOW}",
    f"pool_timeout={DB_POOL_TIMEOUT}",
    f"pool_recycle={DB_POOL_RECYCLE}",
    f"statement_timeout_ms={DB_STATEMENT_TIMEOUT_MS or 'none'}",
)

_connect_args = (
    {"options": f"-c statement_timeout={DB_STATEMENT_TIMEOUT_MS}"} if DB_STATEMENT_TIMEOUT_MS > 0 else {}
)

database = Database(DATABASE_URL)
engine = create_engine(
    DATABASE_URL,
    pool_size=DB_POOL_SIZE,
    max_overflow=DB_MAX_OVERFLOW,
    pool_timeout=DB_POOL_TIMEOUT,
    pool_recycle=DB_POOL_RECYCLE,
    pool_pre_ping=True,
    connect_args=_connect_args,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# Tests have tables of their own, the same shape as everyone else's, so nothing reads them without asking (migration 050).
# SET LOCAL lasts one transaction, so a pooled connection never carries it into another request; after_begin puts it back
# if the work spans several.
FORMAT_PATHS = {"TEST": "tests, public", "ALL": "every_format, public"}


@event.listens_for(Session, "after_begin")  # every session: the connector makes its own
def _keep_format_tables(session, transaction, connection):
    if session.info.get("format_path"):
        connection.execute(text(f"SET LOCAL search_path TO {session.info['format_path']}"))


@contextmanager
def format_tables(session, fmt):
    """Inside this, plain table names (matches, delivery_details, batting_stats...) in `session` mean the tables holding
    `fmt`: Tests' own for TEST, views over both sets for ALL, the shared ones (T20s and ODIs) for anything else."""
    path = FORMAT_PATHS.get((fmt or "").upper())
    if path is None or session.info.get("format_path") == path:
        yield session
        return
    session.info["format_path"] = path
    try:
        session.execute(text(f"SET LOCAL search_path TO {path}"))
        yield session
    except Exception:
        session.info.pop("format_path", None)
        session.rollback()  # which drops the SET LOCAL too
        raise
    session.info.pop("format_path", None)
    session.execute(text("SET LOCAL search_path TO DEFAULT"))


def match_format(session, match_id):
    """"TEST" when the match is in the Test tables, None otherwise."""
    found = session.execute(text("SELECT EXISTS (SELECT 1 FROM tests.matches WHERE id = :m)"), {"m": str(match_id)}).scalar()
    return "TEST" if found else None


def initialize_database():
    # Optional safety for local/dev only; production should rely on migrations.
    if AUTO_CREATE_TABLES:
        Base.metadata.create_all(bind=engine)

def get_database_connection():
    return engine, SessionLocal

def get_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
