"""Database tables (SQLAlchemy ORM over SQLite by default)."""
from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text,
                        create_engine)
from sqlalchemy.orm import DeclarativeBase, mapped_column, relationship, sessionmaker

from . import config


def now():
    """Current UTC time without timezone info (SQLite stores naive datetimes)."""
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


_connect = {"check_same_thread": False, "timeout": 30} if config.DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(config.DATABASE_URL, connect_args=_connect)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id = mapped_column(Integer, primary_key=True)
    email = mapped_column(String(200), unique=True, nullable=False)
    password_hash = mapped_column(String(100), nullable=False)
    role = mapped_column(String(10), default="user")          # user or admin
    active = mapped_column(Boolean, default=True)
    created_at = mapped_column(DateTime, default=now)
    jobs = relationship("Job", back_populates="user")


class LoginSession(Base):
    """A login token (only its SHA-256 hash is stored)."""
    __tablename__ = "sessions"
    token_hash = mapped_column(String(64), primary_key=True)
    user_id = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at = mapped_column(DateTime)


class Job(Base):
    __tablename__ = "jobs"
    id = mapped_column(Integer, primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), nullable=True)   # empty for guests
    access_key = mapped_column(String(50))                    # lets a guest open own job
    file_name = mapped_column(String(200))
    file_path = mapped_column(String(300))
    seq_length = mapped_column(Integer)
    gc_content = mapped_column(Float)
    contigs = mapped_column(JSON)                             # contig name -> length
    engine = mapped_column(String(10))                        # blast, kmer or both
    identity_min = mapped_column(Float)
    coverage_min = mapped_column(Float)
    include_weak = mapped_column(Boolean, default=False)
    card_version = mapped_column(String(30))
    status = mapped_column(String(12), default="queued")
    progress = mapped_column(Integer, default=0)
    step = mapped_column(String(60), default="waiting in queue")
    error = mapped_column(Text)
    run_times = mapped_column(JSON)                           # engine -> seconds
    mutations = mapped_column(JSON)                           # point mutations found
    created_at = mapped_column(DateTime, default=now)
    started_at = mapped_column(DateTime)
    finished_at = mapped_column(DateTime)
    user = relationship("User", back_populates="jobs")
    hits = relationship("Hit", back_populates="job", cascade="all, delete-orphan")


class Hit(Base):
    """One detected gene. CARD details are copied in, so old results stay readable
    even after the model is rebuilt from a newer CARD release."""
    __tablename__ = "hits"
    id = mapped_column(Integer, primary_key=True)
    job_id = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    engine = mapped_column(String(10))
    aro_id = mapped_column(String(20))
    gene_name = mapped_column(String(200))
    gene_family = mapped_column(Text)
    drug_class = mapped_column(Text)
    mechanism = mapped_column(Text)
    contig = mapped_column(String(200))
    start = mapped_column(Integer)
    end = mapped_column(Integer)
    strand = mapped_column(String(1))
    identity = mapped_column(Float)
    coverage = mapped_column(Float)
    score = mapped_column(Float)
    category = mapped_column(String(10))                      # Perfect, Strict, Weak
    query_aln = mapped_column(Text)
    ref_aln = mapped_column(Text)
    job = relationship("Job", back_populates="hits")


def init_db():
    Base.metadata.create_all(engine)
