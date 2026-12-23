"""Tables. Works on SQLite for one machine and on PostgreSQL (set BN_DATABASE_URL) for more."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (JSON, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, create_engine,
                        event)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


from sqlalchemy.types import TypeDecorator  # noqa: E402


class TZ(TypeDecorator):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, v, dialect):
        if v is not None and v.tzinfo is None:
            raise ValueError("naive datetime")
        return v.astimezone(timezone.utc) if v is not None else None

    def process_result_value(self, v, dialect):
        return v.replace(tzinfo=timezone.utc) if v is not None and v.tzinfo is None else v


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    pw: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(80), default="")
    role: Mapped[str] = mapped_column(String(10), default="user")          # user | admin
    grinder: Mapped[str] = mapped_column(String(20), default="df54")
    grinder_esp: Mapped[str] = mapped_column(String(20), default="df54")
    target_um: Mapped[float | None] = mapped_column(Float, nullable=True)      # V60 size the last bean photo asked for
    roast: Mapped[str | None] = mapped_column(String(10), nullable=True)
    created: Mapped[datetime] = mapped_column(TZ, default=now)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(TZ, nullable=True)


class Session(Base):
    __tablename__ = "sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created: Mapped[datetime] = mapped_column(TZ, default=now)
    expires: Mapped[datetime] = mapped_column(TZ)
    agent: Mapped[str] = mapped_column(String(200), default="")


class Subscription(Base):
    """One row per paid (or granted) period. A person is subscribed while any row covers now."""
    __tablename__ = "subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    starts: Mapped[datetime] = mapped_column(TZ)
    ends: Mapped[datetime] = mapped_column(TZ, index=True)
    source: Mapped[str] = mapped_column(String(12))                         # moyasar | admin
    ref: Mapped[str] = mapped_column(String(80), unique=True)               # payment id, or admin grant id: a payment counts once
    amount: Mapped[int] = mapped_column(Integer, default=0)
    created: Mapped[datetime] = mapped_column(TZ, default=now)


class Checkout(Base):
    """A payment page we opened for a person. Only invoices we created can turn into a subscription."""
    __tablename__ = "checkouts"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    invoice_id: Mapped[str] = mapped_column(String(80), unique=True)
    url: Mapped[str] = mapped_column(Text)
    amount: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="initiated")
    created: Mapped[datetime] = mapped_column(TZ, default=now)


class Usage(Base):
    """Every counted analysis. The unique index makes the free try impossible to use twice, even at the same instant."""
    __tablename__ = "usage"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    month: Mapped[str] = mapped_column(String(7))                           # YYYY-MM in the business time zone
    slot: Mapped[int | None] = mapped_column(Integer, nullable=True)        # 1..free_per_month for a free try, null when paid
    kind: Mapped[str] = mapped_column(String(10))                           # beans | grounds | shot
    created: Mapped[datetime] = mapped_column(TZ, default=now, index=True)
    __table_args__ = (UniqueConstraint("user_id", "month", "slot", name="one_free_try"),)


class Calibration(Base):
    """A measured photo of this person's grounds at a known dial setting: teaches the server where their dial sits."""
    __tablename__ = "calibrations"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    grinder: Mapped[str] = mapped_column(String(20))
    x: Mapped[float] = mapped_column(Float)
    D: Mapped[float] = mapped_column(Float)
    n: Mapped[int] = mapped_column(Integer)
    s2: Mapped[float | None] = mapped_column(Float, nullable=True)     # sum of d^2 and d^3, so a second photo of the same
    s3: Mapped[float | None] = mapped_column(Float, nullable=True)     # grind can be pooled grain by grain
    photos: Mapped[int] = mapped_column(Integer, default=1)
    created: Mapped[datetime] = mapped_column(TZ, default=now)


class Shot(Base):
    __tablename__ = "shots"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    coffee: Mapped[str] = mapped_column(String(60), default="")
    grinder: Mapped[str] = mapped_column(String(20))
    x: Mapped[float] = mapped_column(Float)
    t: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    dose: Mapped[float] = mapped_column(Float, default=18)
    created: Mapped[datetime] = mapped_column(TZ, default=now)


class Feedback(Base):
    """Corrections people make to a roast reading. Features only, unless they agreed to share the photo."""
    __tablename__ = "feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    said: Mapped[str] = mapped_column(String(10))
    truth: Mapped[str] = mapped_column(String(10))
    features: Mapped[list] = mapped_column(JSON)
    photo: Mapped[str | None] = mapped_column(String(100), nullable=True)
    model: Mapped[str] = mapped_column(String(40))
    created: Mapped[datetime] = mapped_column(TZ, default=now)


class Audit(Base):
    __tablename__ = "audit"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    action: Mapped[str] = mapped_column(String(40))
    target: Mapped[str] = mapped_column(String(80), default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created: Mapped[datetime] = mapped_column(TZ, default=now, index=True)


Index("ix_usage_month", Usage.user_id, Usage.month)


def make_engine(url: str):
    kw = {"connect_args": {"check_same_thread": False, "timeout": 15}} if url.startswith("sqlite") else {"pool_pre_ping": True}
    eng = create_engine(url, future=True, **kw)
    if url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _pragmas(con, _):
            c = con.cursor()
            c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA foreign_keys=ON"); c.execute("PRAGMA busy_timeout=15000")
            c.close()
    return eng


def init(url: str):
    eng = make_engine(url)
    Base.metadata.create_all(eng)
    return eng, sessionmaker(eng, expire_on_commit=False, future=True)
