import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

load_dotenv()
db_url = os.getenv("DATABASE_URL", "sqlite:///mslookup.db")

engine_kwargs: dict = {"pool_pre_ping": True}
if db_url.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
    if ":memory:" in db_url:
        engine_kwargs["poolclass"] = StaticPool

engine = create_engine(db_url, **engine_kwargs)

if db_url.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        if ":memory:" not in db_url:
            cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


def get_session():
    with Session(engine, expire_on_commit=False) as session:
        yield session


def get_engine():
    return engine
