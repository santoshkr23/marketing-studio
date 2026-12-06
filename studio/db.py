import os
from pathlib import Path

from sqlalchemy import create_engine, text

engine = create_engine(os.getenv("DATABASE_URL", "postgresql+psycopg://studio@localhost/studio"), pool_pre_ping=True)


def migrate():
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(481372)"))
        conn.execute(text("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)"))
        applied = set(conn.execute(text("SELECT name FROM schema_migrations")).scalars())
        for path in sorted((Path(__file__).resolve().parents[1] / "migrations").glob("*.sql")):
            if path.name not in applied:
                conn.exec_driver_sql(path.read_text())
                conn.execute(text("INSERT INTO schema_migrations VALUES (:name)"), {"name": path.name})


if __name__ == "__main__":
    migrate()
