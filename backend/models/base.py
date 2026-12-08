from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

from dotenv import load_dotenv
import os

# load environment variables
load_dotenv()

# Supabase's session pooler allows 15 connections in total, shared by every
# running backend (Render and anyone running it locally). SQLAlchemy's default
# of up to 15 per process let one backend take all of them, and the rest failed
# with EMAXCONNSESSION. 7 each keeps two backends under the limit; a request
# past that waits for a free connection instead of failing.
engine = create_engine(
    os.getenv("DATABASE_URL"),
    pool_size=5,
    max_overflow=2,
    pool_timeout=30,
    # The pooler drops idle connections; check before use rather than fail
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()