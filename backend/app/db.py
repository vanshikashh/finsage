"""
Database setup. Uses SQLite for local/first-run development so there's zero
external setup required — no Postgres install needed to get real data
flowing. schema.sql (Postgres) remains the target production schema;
this is a deliberate simplification for local dev, not a replacement.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

DATABASE_URL = "sqlite:///./finsage.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
