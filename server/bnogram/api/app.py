"""The Bnogram HTTP API. Run: uvicorn bnogram.api.app:app --proxy-headers"""

import json
import logging
import secrets
import threading
import time
import uuid
from collections import OrderedDict
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Annotated, Literal

import numpy as np
from fastapi import Depends, FastAPI, File, Form, Header, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DB

from .. import db as T
from .. import images, security, services
from ..config import Settings, settings
from ..ml import engine, grinders as G, roast
from ..payments import Moyasar, PaymentError

log = logging.getLogger("bnogram")

# ---------------------------------------------------------------- errors, in the app's language
SAY = {
    "auth": "سجّل دخولك أولًا.", "login": "البريد أو كلمة المرور غير صحيحة.", "locked": "محاولات كثيرة. جرّب بعد ربع ساعة.",
    "taken": "هذا البريد مسجّل. سجّل دخولك بدلًا من ذلك.", "email": "اكتب بريدًا صحيحًا.",
    "short": "كلمة المرور لازم 10 خانات على الأقل.", "long": "كلمة المرور طويلة جدًا.", "weak": "كلمة المرور سهلة التخمين. اختر غيرها.",
    "limit": "خلصت محاولتك المجانية لهذا الشهر. اشترك وصوّر بلا حد.", "slow": "طلبات كثيرة. انتظر قليلًا ثم أعد المحاولة.",
    "busy": "الخادم مشغول. أعد المحاولة بعد لحظات.", "type": "أرسل صورة JPEG أو PNG أو WebP.", "size": "الصورة كبيرة جدًا.",
    "pixels": "مقاس الصورة غير مناسب.", "broken": "ما قدرنا نفتح الصورة.", "paper": "صوّر الحبات على ورقة بيضاء، والورقة تملأ الصورة.",
    "nobeans": "ما لقينا حبات واضحة. انثرها متفرقة وصوّرها من فوق.", "card": "ما لقينا بطاقة القياس. خلّ العلامات الأربع ظاهرة.",
    "strip": "الشريط الرمادي في البطاقة غير واضح.", "far": "قرّب الجوال من البطاقة.", "few": "الرشة قليلة. رش أكثر داخل الإطار.",
    "crowd": "الرشة كثيفة. فرّقها أكثر.", "grinder": "اختر مطحنة من القائمة.", "csrf": "طلب غير مقبول.",
    "pay": "تعذّر فتح صفحة الدفع. أعد المحاولة.", "nopay": "الدفع غير مفعّل على هذا الخادم.", "notfound": "غير موجود.",
    "forbidden": "هذه الصفحة لصاحب الخدمة فقط.", "input": "بيانات غير صحيحة.", "espresso": "هذه المطحنة ما تطحن للإسبريسو.",
    "light": "الإضاءة قوية أو غير متساوية فما قدرنا نحسم درجة التحميص. صوّر في إضاءة هادئة بدون شمس مباشرة.",
    "reading": "انتهت صلاحية هذه القراءة. صوّر من جديد.", "password": "كلمة المرور غير صحيحة.",
}  # nosec B105
class Problem(Exception):
    def __init__(self, status: int, code: str, **extra):
        self.status, self.code, self.extra = status, code, extra


def problem(status: int, code: str, **extra):
    c = "card" if code.startswith("marks") else code
    return JSONResponse({"error": code, "message": SAY.get(c, SAY["input"]), **extra}, status_code=status)


# ---------------------------------------------------------------- state shared by requests
class State:
    def __init__(self, s: Settings, pay: Moyasar | None = None):
        s.check()
        self.s = s
        self.engine, self.Session = T.init(s.database_url)
        sha = s.roast_model_sha256 or (s.roast_model.with_suffix(".sha256").read_text().split()[0]
                                       if s.roast_model.with_suffix(".sha256").exists() else None)
        self.roast = roast.RoastModel(s.roast_model, sha)
        self.pay = pay or Moyasar(s.moyasar_secret_key, s.moyasar_api)
        self.limits = security.Limiter()
        self.work = threading.BoundedSemaphore(s.analysis_workers)
        self.readings: OrderedDict[str, tuple[int, float, list, str]] = OrderedDict()   # reading id -> (user, time, features, class)
        self.rlock = threading.Lock()

    def remember(self, uid: int, feats: list, cls: str) -> str:
        rid = secrets.token_urlsafe(12)
        with self.rlock:
            self.readings[rid] = (uid, time.time(), feats, cls)
            while len(self.readings) > 5000:
                self.readings.popitem(last=False)
        return rid


def create_app(s: Settings | None = None, pay: Moyasar | None = None) -> FastAPI:
    s = s or settings()

    @asynccontextmanager
    async def life(app: FastAPI):
        yield
        app.state.bn.engine.dispose()

    app = FastAPI(title="Bnogram API", version="1.0", lifespan=life, docs_url="/docs" if s.env != "prod" else None,
                  redoc_url=None, openapi_url="/openapi.json" if s.env != "prod" else None)
    app.state.bn = st = State(s, pay)
    if s.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=True,
                           allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type", "X-Bnogram"])

    @app.middleware("http")
    async def guard(request: Request, call_next):
        rid = uuid.uuid4().hex[:12]; t0 = time.perf_counter()
        n = request.headers.get("content-length")
        if n and (not n.isdigit() or int(n) > (s.max_upload_mb + 1) * 2 ** 20):
            resp = problem(413, "size")
        else:
            try:
                resp = await call_next(request)
            except Exception:                                    # never leak a stack trace to the caller
                log.exception("unhandled %s", rid)
                resp = JSONResponse({"error": "server", "message": "صار خطأ عندنا. جرّب مرة ثانية.", "id": rid}, status_code=500)
        h = resp.headers
        h["X-Request-Id"] = rid; h["X-Content-Type-Options"] = "nosniff"; h["Referrer-Policy"] = "no-referrer"
        h["X-Frame-Options"] = "DENY"; h["Cache-Control"] = h.get("Cache-Control", "no-store")
        h["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'" if not request.url.path.startswith("/docs") else h.get("Content-Security-Policy", "")
        if s.public_url.startswith("https://"):
            h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        log.info(json.dumps({"id": rid, "m": request.method, "p": request.url.path, "s": resp.status_code,
                             "ms": round((time.perf_counter() - t0) * 1000)}))
        return resp

    @app.exception_handler(Problem)
    async def _p(_, e: Problem):
        return problem(e.status, e.code, **e.extra)

    @app.exception_handler(RequestValidationError)
    async def _v(_, e: RequestValidationError):
        return problem(422, "input", fields=[".".join(str(x) for x in er["loc"][1:]) for er in e.errors()][:10])

    # ------------------------------------------------------------ dependencies
    def get_db():
        d = st.Session()
        try:
            yield d
        finally:
            d.close()

    Db = Annotated[DB, Depends(get_db)]

    def ip(request: Request) -> str:
        return request.client.host if request.client else "?"

    def limit(key: str, n: int, window: float):
        wait = st.limits.hit(key, n, window)
        if wait:
            raise Problem(429, "slow", retry_after=round(wait))

    def current(request: Request, d: Db, authorization: Annotated[str | None, Header()] = None,
                x_bnogram: Annotated[str | None, Header()] = None) -> T.User:
        tok = None
        if authorization and authorization.lower().startswith("bearer "):
            tok = authorization[7:].strip()
        elif request.cookies.get("bn_session"):
            tok = request.cookies["bn_session"]
            if request.method not in ("GET", "HEAD") and x_bnogram != "1":   # a cookie alone never changes anything
                raise Problem(403, "csrf")
        if not tok or len(tok) > 100:
            raise Problem(401, "auth")
        row = d.scalar(select(T.Session).where(T.Session.token_hash == security.token_hash(tok)))
        if not row or row.expires <= T.now():
            raise Problem(401, "auth")
        u = d.get(T.User, row.user_id)
        if not u:
            raise Problem(401, "auth")
        request.state.sess = row
        return u

    Me = Annotated[T.User, Depends(current)]

    def admin(u: Me) -> T.User:
        if u.role != "admin":
            raise Problem(403, "forbidden")
        return u

    Admin = Annotated[T.User, Depends(admin)]

    def plan_of(d: DB, u: T.User) -> services.Plan:
        return services.plan(d, u, s.free_per_month, s.timezone)

    def plan_json(p: services.Plan) -> dict:
        return {"kind": p.kind, "unlimited": p.unlimited, "free_left": p.free_left, "next_free": p.next_free.isoformat(),
                "ends": p.ends.isoformat() if p.ends else None, "price": {"amount": s.price_halalas / 100, "currency": s.currency,
                                                                          "days": s.period_days}}

    def me_json(d: DB, u: T.User) -> dict:
        return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "grinder": u.grinder, "grinder_esp": u.grinder_esp,
                "plan": plan_json(plan_of(d, u))}

    def issue(d: DB, u: T.User, resp: Response, agent: str) -> str:
        tok, h = security.new_token()
        d.add(T.Session(user_id=u.id, token_hash=h, expires=T.now() + timedelta(days=s.session_days), agent=agent[:200])); d.commit()
        resp.set_cookie("bn_session", tok, max_age=s.session_days * 86400, httponly=True, secure=s.public_url.startswith("https://"),
                        samesite="strict", path="/")
        return tok

    # ------------------------------------------------------------ accounts
    class Register(BaseModel):
        email: str = Field(max_length=254)
        password: str = Field(max_length=400)
        name: str = Field("", max_length=80)

    class Login(BaseModel):
        email: str = Field(max_length=254)
        password: str = Field(max_length=400)

    @app.get("/healthz")
    def health(d: Db):
        d.execute(select(1))
        return {"ok": True, "model": st.roast.version}

    @app.post("/v1/auth/register", status_code=201)
    def register(b: Register, request: Request, response: Response, d: Db):
        limit("reg:" + ip(request), 5, 3600)
        e = security.norm_email(b.email)
        if not security.EMAIL.match(e):
            raise Problem(422, "email")
        if (why := security.password_problem(b.password, e)):
            raise Problem(422, why)
        u = T.User(email=e, pw=security.hash_pw(b.password), name=b.name.strip())
        d.add(u)
        try:
            d.commit()
        except IntegrityError:
            d.rollback(); raise Problem(409, "taken")
        return {"token": issue(d, u, response, request.headers.get("user-agent", "")), "me": me_json(d, u)}

    @app.post("/v1/auth/login")
    def login(b: Login, request: Request, response: Response, d: Db):
        limit("login:" + ip(request), 20, 900)
        e = security.norm_email(b.email)
        u = d.scalar(select(T.User).where(T.User.email == e))
        if u and u.locked_until and u.locked_until > T.now():
            raise Problem(429, "locked")
        ok, rehash = security.check_pw(u.pw if u else None, b.password)
        if not ok:
            if u:
                u.failed_logins += 1
                if u.failed_logins >= 10:
                    u.locked_until, u.failed_logins = T.now() + timedelta(minutes=15), 0
                d.commit()
            raise Problem(401, "login")
        u.failed_logins, u.locked_until = 0, None
        if rehash:
            u.pw = rehash
        d.commit()
        return {"token": issue(d, u, response, request.headers.get("user-agent", "")), "me": me_json(d, u)}

    @app.post("/v1/auth/logout")
    def logout(request: Request, response: Response, u: Me, d: Db):
        d.delete(d.get(T.Session, request.state.sess.id)); d.commit(); response.delete_cookie("bn_session")
        return {"ok": True}

    @app.post("/v1/auth/logout-all")
    def logout_all(response: Response, u: Me, d: Db):
        d.execute(delete(T.Session).where(T.Session.user_id == u.id)); d.commit(); response.delete_cookie("bn_session")
        return {"ok": True}

    @app.get("/v1/me")
    def me(u: Me, d: Db):
        return me_json(d, u)

    class Prefs(BaseModel):
        name: str | None = Field(None, max_length=80)
        grinder: str | None = Field(None, max_length=20)
        grinder_esp: str | None = Field(None, max_length=20)

    @app.patch("/v1/me")
    def prefs(b: Prefs, u: Me, d: Db):
        if b.grinder is not None:
            if b.grinder not in G.BY_ID:
                raise Problem(422, "grinder")
            u.grinder = b.grinder
        if b.grinder_esp is not None:
            g = G.BY_ID.get(b.grinder_esp)
            if not g:
                raise Problem(422, "grinder")
            if g.espresso is None:
                raise Problem(422, "espresso")
            u.grinder_esp = b.grinder_esp
        if b.name is not None:
            u.name = b.name.strip()
        d.commit()
        return me_json(d, u)

    class Bye(BaseModel):
        password: str = Field(max_length=400)

    @app.post("/v1/me/delete")
    def delete_me(b: Bye, response: Response, u: Me, d: Db):
        """Deletes the account and everything stored about it. Payment records stay with the payment provider."""
        ok, _ = security.check_pw(u.pw, b.password)
        if not ok:
            raise Problem(401, "password")
        d.add(T.Audit(actor=None, action="account.delete", target=str(u.id))); d.delete(u); d.commit()
        response.delete_cookie("bn_session")
        return {"ok": True}

    # ------------------------------------------------------------ grinders
    @app.get("/v1/grinders")
    def grinders():
        return [g.public() for g in G.GRINDERS]

    # ------------------------------------------------------------ analysis, gated on the server
    def gate(d: DB, u: T.User) -> services.Plan:
        limit("try:" + str(u.id), 30, 3600)                       # failed photos are free, but not endless
        p = plan_of(d, u)
        if p.unlimited and u.role != "admin":
            limit("paid:" + str(u.id), s.paid_per_hour, 3600)
        if not p.may_analyse:
            raise Problem(402, "limit", plan=plan_json(p))
        return p

    async def read_upload(f: UploadFile) -> bytes:
        cap = int(s.max_upload_mb * 2 ** 20); buf = bytearray()
        while chunk := await f.read(1 << 20):
            buf += chunk
            if len(buf) > cap:
                raise Problem(413, "size")
        return bytes(buf)

    def heavy(fn, *a):
        if not st.work.acquire(timeout=20):
            raise Problem(503, "busy")
        try:
            return fn(*a)
        finally:
            st.work.release()

    def decode(b: bytes) -> np.ndarray:
        try:
            return images.decode(b, s.max_pixels)
        except images.BadImage as e:
            raise Problem(422, e.code)

    def cal_rows(d: DB, u: T.User, gid: str):
        rows = d.scalars(select(T.Calibration).where(T.Calibration.user_id == u.id, T.Calibration.grinder == gid)
                         .order_by(T.Calibration.created.desc()).limit(12)).all()
        return [{"x": r.x, "D": r.D, "n": r.n} for r in rows]

    def settings_for(d: DB, u: T.User, target: float) -> dict:
        out = {g.id: g.fmt(g.u2x(target)) for g in G.GRINDERS}
        g = G.BY_ID.get(u.grinder, G.DF54); un = G.unit(g, cal_rows(d, u, g.id))
        mine = {"grinder": g.id, "name": g.name, "dial": g.fmt(un.dial(target)), "unit": g.unit_ar,
                "calibrated_from": un.n, "plus_minus": round(un.sd(target), 1)}
        ge = G.BY_ID.get(u.grinder_esp, G.DF54)
        esp = {"grinder": ge.id, "name": ge.name, "dial": ge.fmt(ge.espresso)} if ge.espresso is not None else None
        return {"yours": mine, "all": out, "espresso_start": esp}

    @app.post("/v1/beans")
    async def beans(u: Me, d: Db, photo: UploadFile = File(...), share: bool = Form(False)):
        p = gate(d, u)
        raw = await read_upload(photo); img = decode(raw)
        try:
            r = heavy(roast.read, img, st.roast)
        except roast.NotReadable as e:
            raise Problem(422, e.code)
        if r["cls"] == "green":
            raise Problem(422, "nobeans", hint="green")
        if not services.spend(d, u, "beans", p, s.free_per_month):
            raise Problem(402, "limit", plan=plan_json(plan_of(d, u)))
        target = G.target_microns(r["p"])
        u.target_um, u.roast = target, r["cls"]; d.commit()
        rid = st.remember(u.id, r["features"][:40], r["cls"])
        if share and s.keep_training_photos:
            keep_photo(raw, "beans", r["cls"])
        return {"reading": rid, "roast": {"level": r["cls"], "ar": G.ROAST[r["cls"]]["ar"], "p": r["p"], "unsure": r["unsure"],
                                          "beans": r["n"], "agree": round(r["agree"], 3), "boxes": r["beans"][:80]},
                "target_um": round(target), "v60": settings_for(d, u, target), "model": r["model"], "plan": plan_json(plan_of(d, u))}

    def keep_photo(raw: bytes, kind: str, label: str) -> str:
        (s.data_dir / kind).mkdir(parents=True, exist_ok=True)
        name = f"{kind}/{label}-{uuid.uuid4().hex}.{images.kind(raw)}"
        (s.data_dir / name).write_bytes(raw)
        return name

    @app.post("/v1/grounds")
    async def grounds(u: Me, d: Db, photo: UploadFile = File(...), dial: str = Form(..., max_length=12),
                      grinder: str | None = Form(None, max_length=20), target_um: float | None = Form(None, ge=200, le=1400),
                      share: bool = Form(False)):
        p = gate(d, u)
        g = G.BY_ID.get(grinder or u.grinder)
        if not g:
            raise Problem(422, "grinder")
        x = g.parse(dial)
        if not (x == x) or not (g.lo - 5 <= x <= g.hi + 5):
            raise Problem(422, "input", fields=["dial"])
        raw = await read_upload(photo); img = decode(raw)
        try:
            m = heavy(engine.grains, img)
        except engine.Bad as e:
            raise Problem(422, e.code)
        if not services.spend(d, u, "grounds", p, s.free_per_month):
            raise Problem(402, "limit", plan=plan_json(plan_of(d, u)))
        dd = np.asarray(m["d"], float); s2, s3 = float((dd ** 2).sum()), float((dd ** 3).sum()); D, n, photos = m["D32"], m["n"], 1
        if not m["flag"]:
            # A second photo of the same grind, minutes later, is pooled with the first: measured on our DF54 photos,
            # two photos cut the average dial error from 2.5 to 1.8 clicks.
            prev = d.scalar(select(T.Calibration).where(T.Calibration.user_id == u.id, T.Calibration.grinder == g.id, T.Calibration.x == x,
                                                        T.Calibration.created > T.now() - timedelta(minutes=15), T.Calibration.s2.is_not(None),
                                                        T.Calibration.photos < 4).order_by(T.Calibration.created.desc()).limit(1))
            if prev:
                prev.s2 += s2; prev.s3 += s3; prev.n += n; prev.photos += 1; prev.D = prev.s3 / prev.s2
                D, n, photos = prev.D, prev.n, prev.photos
            else:
                d.add(T.Calibration(user_id=u.id, grinder=g.id, x=x, D=D, n=n, s2=s2, s3=s3))
            d.commit()
        target = target_um or u.target_um or G.ROAST["medium"]["u"]
        un = G.unit(g, cal_rows(d, u, g.id)); now_u = G.u_of(D); go = un.dial(target)
        steps = (go - x) / g.step
        if share and s.keep_training_photos:
            keep_photo(raw, "grounds", f"{g.id}_{x:g}")
        hist, edges = np.histogram(m["d"], bins=np.linspace(0, 2.4, 25))
        return {"measured": {"d32_mm": round(D, 4), "microns": round(now_u), "grains": n, "photos": photos, "flag": m["flag"],
                             "this_photo_d32_mm": round(m["D32"], 4), "plus_minus_um": round(G.sd_of(n)), "histogram": {"mm": edges.round(2).tolist(), "count": hist.tolist()}},
                "target_um": round(target), "dial_now": g.fmt(x), "dial_next": g.fmt(go), "steps": round(steps, 1),
                "move": "finer" if steps < -.5 else "coarser" if steps > .5 else "keep", "calibrated_from": un.n,
                "saved_for_calibration": not m["flag"], "plan": plan_json(plan_of(d, u))}

    class ShotIn(BaseModel):
        grinder: str | None = Field(None, max_length=20)
        dial: str = Field(max_length=12)
        seconds: float = Field(ge=3, le=180)
        grams_out: float = Field(gt=0, le=120)
        dose: float = Field(18, gt=3, le=40)
        coffee: str = Field("", max_length=60)
        target_seconds: float = Field(28, ge=10, le=90)
        ratio: float = Field(2.0, ge=1, le=4)

    @app.post("/v1/shots")
    def shot(b: ShotIn, u: Me, d: Db):
        p = gate(d, u)
        g = G.BY_ID.get(b.grinder or u.grinder_esp)
        if not g:
            raise Problem(422, "grinder")
        if g.espresso is None:
            raise Problem(422, "espresso")
        x = g.parse(b.dial)
        if not (x == x) or not (g.lo - 5 <= x <= g.hi + 5):
            raise Problem(422, "input", fields=["dial"])
        if not services.spend(d, u, "shot", p, s.free_per_month):
            raise Problem(402, "limit", plan=plan_json(plan_of(d, u)))
        d.add(T.Shot(user_id=u.id, coffee=b.coffee.strip(), grinder=g.id, x=x, t=b.seconds, y=b.grams_out, dose=b.dose)); d.commit()
        rows = d.scalars(select(T.Shot).where(T.Shot.user_id == u.id, T.Shot.grinder == g.id, T.Shot.coffee == b.coffee.strip())
                         .order_by(T.Shot.created.desc()).limit(40)).all()[::-1]
        Y = b.dose * b.ratio
        o = {"um": g.um_e, "T": b.target_seconds, "Y": Y, "st": g.step, "x0": g.espresso, "s0": 4 / max(1, g.um_e / 9) * 1.1}
        c = G.coach([{"x": r.x, "t": r.t, "y": r.y} for r in rows], o)
        return {"advice": c["v"], "dial_next": g.fmt(c["x"]), "dial_now": g.fmt(x), "shots": c["n"],
                "expected_seconds": round(c.get("mean", b.target_seconds), 1), "unusual": bool(c.get("odd")),
                "target": {"seconds": b.target_seconds, "grams_out": Y}, "plan": plan_json(plan_of(d, u))}

    @app.get("/v1/shots")
    def shots(u: Me, d: Db, coffee: str = ""):
        rows = d.scalars(select(T.Shot).where(T.Shot.user_id == u.id, T.Shot.coffee == coffee[:60]).order_by(T.Shot.created.desc()).limit(80)).all()
        return [{"grinder": r.grinder, "dial": G.BY_ID[r.grinder].fmt(r.x) if r.grinder in G.BY_ID else r.x, "seconds": r.t,
                 "grams_out": r.y, "dose": r.dose, "at": r.created.isoformat()} for r in rows]

    class Correction(BaseModel):
        reading: str = Field(max_length=40)
        truth: Literal["light", "medium", "dark"]

    @app.post("/v1/feedback")
    def feedback(b: Correction, u: Me, d: Db):
        with st.rlock:
            r = st.readings.get(b.reading)
        if not r or r[0] != u.id or time.time() - r[1] > 3600:
            raise Problem(404, "reading")
        d.add(T.Feedback(user_id=u.id, said=r[3], truth=b.truth, features=r[2], model=st.roast.version))
        u.roast = b.truth; u.target_um = G.ROAST[b.truth]["u"]; d.commit()
        return {"ok": True, "target_um": round(u.target_um), "v60": settings_for(d, u, u.target_um)}

    # ------------------------------------------------------------ paying
    @app.post("/v1/billing/checkout")
    def checkout(u: Me, d: Db):
        limit("pay:" + str(u.id), 10, 3600)
        if not s.moyasar_secret_key:
            raise Problem(503, "nopay")
        base = s.public_url.rstrip("/")
        try:
            inv = st.pay.create_invoice(s.price_halalas, s.currency, f"Bnogram {s.period_days} days", f"{base}/v1/billing/webhook",
                                        f"{base}/paid", f"{base}/plan")
        except PaymentError as e:
            log.warning("checkout failed: %s", e); raise Problem(502, "pay")
        d.add(T.Checkout(user_id=u.id, invoice_id=inv.id, url=inv.url, amount=inv.amount)); d.commit()
        return {"invoice": inv.id, "url": inv.url}

    def settle(d: DB, inv_id: str, actor: int | None = None) -> dict:
        """Ask Moyasar itself whether this invoice is paid, then add the period. Safe to call any number of times."""
        co = d.scalar(select(T.Checkout).where(T.Checkout.invoice_id == inv_id))
        if not co:
            raise Problem(404, "notfound")
        inv = st.pay.invoice(inv_id)
        co.status = inv.status; d.commit()
        if inv.status != "paid" or inv.amount != co.amount or inv.amount < s.price_halalas or inv.currency != s.currency or not inv.paid_payment:
            return {"status": inv.status, "active": False}
        end, added = services.extend(d, co.user_id, s.period_days, "moyasar", inv.paid_payment, inv.amount, actor)
        return {"status": "paid", "active": True, "ends": end.isoformat(), "new": added}

    @app.get("/v1/billing/checkout/{invoice_id}")
    def checkout_status(invoice_id: str, u: Me, d: Db):
        co = d.scalar(select(T.Checkout).where(T.Checkout.invoice_id == invoice_id[:80], T.Checkout.user_id == u.id))
        if not co:
            raise Problem(404, "notfound")
        try:
            return settle(d, co.invoice_id)
        except PaymentError:
            raise Problem(502, "pay")

    @app.post("/v1/billing/webhook")
    async def webhook(request: Request):
        body = await request.body()
        if len(body) > 256 * 1024:
            raise Problem(413, "size")
        try:
            ev = json.loads(body)
        except ValueError:
            raise Problem(400, "input")
        if not isinstance(ev, dict) or not s.moyasar_webhook_token or not security.same(str(ev.get("secret_token", "")), s.moyasar_webhook_token):
            log.warning("webhook with a wrong secret from %s", ip(request))
            raise Problem(401, "auth")
        kind = ev.get("type"); data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
        if kind != "payment_paid":
            return {"ok": True, "ignored": kind}
        pid = str(data.get("id", ""))
        d = st.Session()
        try:
            try:
                pay = st.pay.payment(pid)                         # the event is a hint; Moyasar's own record decides
            except PaymentError:
                raise Problem(502, "pay")                         # 5xx: Moyasar will try again later
            inv = str(pay.get("invoice_id") or "")
            if pay.get("status") != "paid" or not inv:
                return {"ok": True, "ignored": "not paid"}
            try:
                r = settle(d, inv)
            except Problem as e:
                if e.code == "notfound":
                    return {"ok": True, "ignored": "unknown invoice"}
                raise
            return {"ok": True, **r}
        finally:
            d.close()

    # ------------------------------------------------------------ the owner
    @app.get("/v1/admin/stats")
    def stats(a: Admin, d: Db):
        t = T.now()
        active = d.scalar(select(func.count(func.distinct(T.Subscription.user_id))).where(T.Subscription.starts <= t, T.Subscription.ends > t)) or 0
        users = d.scalar(select(func.count()).select_from(T.User)) or 0
        day = d.execute(select(T.Usage.kind, func.count()).where(T.Usage.created > t - timedelta(days=1)).group_by(T.Usage.kind)).all()
        paid30 = d.scalar(select(func.coalesce(func.sum(T.Subscription.amount), 0)).where(T.Subscription.source == "moyasar",
                                                                                          T.Subscription.created > t - timedelta(days=30))) or 0
        month = services.month_of(t, s.timezone)[0]
        free_used = d.scalar(select(func.count()).select_from(T.Usage).where(T.Usage.month == month, T.Usage.slot.is_not(None))) or 0
        return {"users": users, "subscribed": active, "monthly_revenue_sar": active * s.price_halalas / 100,
                "paid_last_30_days_sar": paid30 / 100, "analyses_last_day": dict(day), "free_tries_used_this_month": free_used}

    @app.get("/v1/admin/users")
    def users(a: Admin, d: Db, q: str = "", limit_: int = 50):
        stmt = select(T.User).order_by(T.User.created.desc()).limit(min(200, max(1, limit_)))
        if q:
            stmt = stmt.where(or_(T.User.email.contains(q[:80].lower()), T.User.name.contains(q[:80])))
        out = []
        for u in d.scalars(stmt):
            p = plan_of(d, u)
            out.append({"id": u.id, "email": u.email, "name": u.name, "role": u.role, "plan": p.kind,
                        "ends": p.ends.isoformat() if p.ends else None, "joined": u.created.isoformat()})
        return out

    class Grant(BaseModel):
        days: int = Field(30, ge=1, le=366)
        note: str = Field("", max_length=120)

    @app.post("/v1/admin/users/{uid}/grant")
    def grant(uid: int, b: Grant, a: Admin, d: Db):
        if not d.get(T.User, uid):
            raise Problem(404, "notfound")
        end, _ = services.extend(d, uid, b.days, "admin", "admin-" + uuid.uuid4().hex, 0, a.id)
        return {"ends": end.isoformat()}

    @app.post("/v1/admin/users/{uid}/stop")
    def stop_sub(uid: int, a: Admin, d: Db):
        if not d.get(T.User, uid):
            raise Problem(404, "notfound")
        return {"stopped": services.stop(d, uid, a.id)}

    @app.get("/v1/admin/audit")
    def audit(a: Admin, d: Db):
        return [{"at": r.created.isoformat(), "actor": r.actor, "action": r.action, "target": r.target, "detail": r.detail}
                for r in d.scalars(select(T.Audit).order_by(T.Audit.created.desc()).limit(200))]

    return app


def __getattr__(name):            # `uvicorn bnogram.api.app:app` builds the app on first use, from the environment
    if name == "app":
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        globals()["app"] = a = create_app()
        return a
    raise AttributeError(name)
