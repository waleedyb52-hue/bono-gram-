"""What a person may do right now, and the bookkeeping that goes with it. All checks live here, on the server."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DB

from .db import Audit, Subscription, Usage, User, now


@dataclass
class Plan:
    kind: str                      # owner | subscribed | free | used
    ends: datetime | None          # end of the subscription
    free_left: int
    next_free: datetime            # start of next month, business time
    month: str

    @property
    def unlimited(self) -> bool:
        return self.kind in ("owner", "subscribed")

    @property
    def may_analyse(self) -> bool:
        return self.unlimited or self.free_left > 0


def month_of(t: datetime, tz: str) -> tuple[str, datetime]:
    z = t.astimezone(ZoneInfo(tz))
    first_next = (z.replace(day=1, hour=0, minute=0, second=0, microsecond=0) + timedelta(days=32)).replace(day=1)
    return f"{z.year:04d}-{z.month:02d}", first_next.astimezone(timezone.utc)


def sub_end(db: DB, user_id: int, at: datetime | None = None) -> datetime | None:
    """End of the access the user has now, following renewals that start where the previous period ends."""
    at = at or now(); end = None
    for st, en in db.execute(select(Subscription.starts, Subscription.ends).where(Subscription.user_id == user_id, Subscription.ends > at)
                             .order_by(Subscription.starts)):
        if end is None:
            if st > at:
                return None
            end = en
        elif st <= end:
            end = max(end, en)
        else:
            break
    return end


def plan(db: DB, user: User, free_per_month: int, tz: str, at: datetime | None = None) -> Plan:
    at = at or now()
    month, nxt = month_of(at, tz)
    if user.role == "admin":
        return Plan("owner", None, free_per_month, nxt, month)
    end = sub_end(db, user.id, at)
    used = db.scalar(select(func.count()).select_from(Usage).where(Usage.user_id == user.id, Usage.month == month,
                                                                   Usage.slot.is_not(None))) or 0
    left = max(0, free_per_month - used)
    if end:
        return Plan("subscribed", end, left, nxt, month)
    return Plan("free" if left else "used", None, left, nxt, month)


def spend(db: DB, user: User, kind: str, p: Plan, free_per_month: int) -> bool:
    """Record one analysis that gave a result. For a free try, takes a numbered slot that the database lets exist
    only once per person per month, so two photos sent at the same instant cannot both be free. False = no try left."""
    if p.unlimited:
        db.add(Usage(user_id=user.id, month=p.month, slot=None, kind=kind)); db.commit()
        return True
    for slot in range(1, free_per_month + 1):
        try:
            db.add(Usage(user_id=user.id, month=p.month, slot=slot, kind=kind)); db.commit()
            return True
        except IntegrityError:
            db.rollback()
    return False


def extend(db: DB, user_id: int, days: int, source: str, ref: str, amount: int, actor: int | None = None) -> tuple[datetime, bool]:
    """Add a period that starts when the current one ends. Idempotent on ref: the same payment never counts twice.
    Returns (end, added)."""
    if db.scalar(select(Subscription.id).where(Subscription.ref == ref)):
        return sub_end(db, user_id) or now(), False
    t = now()
    start = max(t, db.scalar(select(func.max(Subscription.ends)).where(Subscription.user_id == user_id)) or t)
    end = start + timedelta(days=days)
    try:
        db.add(Subscription(user_id=user_id, starts=start, ends=end, source=source, ref=ref, amount=amount))
        db.add(Audit(actor=actor, action="subscription.add", target=str(user_id), detail={"source": source, "ref": ref, "days": days}))
        db.commit()
    except IntegrityError:                         # another request recorded the same payment a moment ago
        db.rollback()
        return sub_end(db, user_id) or t, False
    return end, True


def stop(db: DB, user_id: int, actor: int | None) -> int:
    """End every current or future period now. Returns how many were cut."""
    t = now(); n = 0
    for s in db.scalars(select(Subscription).where(Subscription.user_id == user_id, Subscription.ends > t)):
        s.ends = max(s.starts, t) if s.starts > t else t
        if s.starts > t:
            s.starts = t
        n += 1
    db.add(Audit(actor=actor, action="subscription.stop", target=str(user_id), detail={"periods": n}))
    db.commit()
    return n
