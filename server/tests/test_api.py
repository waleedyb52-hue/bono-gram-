"""The server's own rules: accounts, the free try, subscriptions, payments, the owner's pages, and attacks on them."""
import json, threading, time
from datetime import timedelta
import pytest
from conftest import signup, make_admin
from bnogram import db as T, services


def up(c, h, small, name, url="/v1/beans", **form):
    return c.post(url, headers=h, files={"photo": (name, small[name], "image/jpeg")}, data=form)


# ---------------------------------------------------------------- accounts
def test_register_login_logout(client):
    h = signup(client)
    me = client.get("/v1/me", headers=h).json(); assert me["email"] == "sara@example.com" and me["plan"]["kind"] == "free"
    assert client.post("/v1/auth/register", json={"email": "SARA@example.com ", "password": "قهوة-مختصة-2026"}).status_code == 409
    r = client.post("/v1/auth/login", json={"email": "sara@example.com", "password": "wrong password!"}); assert r.status_code == 401
    assert r.json()["message"] == "البريد أو كلمة المرور غير صحيحة."
    r = client.post("/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong password!"}); assert r.status_code == 401
    t = client.post("/v1/auth/login", json={"email": "sara@example.com", "password": "قهوة-مختصة-2026"}).json()["token"]
    h2 = {"Authorization": "Bearer " + t}
    assert client.post("/v1/auth/logout", headers=h2).status_code == 200
    assert client.get("/v1/me", headers=h2).status_code == 401
    assert client.get("/v1/me", headers=h).status_code == 200            # other sessions stay
    client.post("/v1/auth/logout-all", headers=h); assert client.get("/v1/me", headers=h).status_code == 401


@pytest.mark.parametrize("pw,code", [("short", "short"), ("password123", "weak"), ("aaaaaaaaaaaa", "weak"), ("x" * 201, "long")])
def test_weak_passwords(client, pw, code):
    r = client.post("/v1/auth/register", json={"email": "a@example.com", "password": pw}); assert r.status_code == 422 and r.json()["error"] == code


def test_bad_email_and_password_storage(client, app):
    assert client.post("/v1/auth/register", json={"email": "not-an-email", "password": "a-long-enough-pass"}).json()["error"] == "email"
    signup(client)
    with app.state.bn.Session() as d:
        u = d.query(T.User).one(); assert u.pw.startswith("$argon2id$") and "قهوة" not in u.pw
        s = d.query(T.Session).one(); assert len(s.token_hash) == 64            # only a hash of the token is stored


def test_lockout_after_ten_wrong_passwords(client):
    signup(client)
    for _ in range(10): client.post("/v1/auth/login", json={"email": "sara@example.com", "password": "wrong password!"})
    r = client.post("/v1/auth/login", json={"email": "sara@example.com", "password": "قهوة-مختصة-2026"}); assert r.status_code == 429 and r.json()["error"] == "locked"


def test_login_rate_limit_per_address(client):
    codes = [client.post("/v1/auth/login", json={"email": f"x{i}@example.com", "password": "wrong password!"}).status_code for i in range(22)]
    assert codes[:20] == [401] * 20 and codes[20] == 429


def test_cookie_needs_custom_header_to_change_things(client):
    signup(client)                                                    # the client now holds the httpOnly cookie
    assert client.get("/v1/me").status_code == 200
    assert client.patch("/v1/me", json={"grinder": "c40"}).status_code == 403            # a cross-site form could send this
    assert client.patch("/v1/me", json={"grinder": "c40"}, headers={"X-Bnogram": "1"}).json()["grinder"] == "c40"


def test_tokens_are_checked(client):
    for h in ({"Authorization": "Bearer nope"}, {"Authorization": "Bearer " + "x" * 300}, {"Authorization": "Basic abc"}, {}):
        assert client.get("/v1/me", headers=h, cookies={}).status_code == 401


def test_expired_session(client, app):
    h = signup(client)
    with app.state.bn.Session() as d:
        s = d.query(T.Session).one(); s.expires = T.now() - timedelta(seconds=1); d.commit()
    assert client.get("/v1/me", headers=h).status_code == 401


def test_preferences(client):
    h = signup(client)
    assert client.patch("/v1/me", headers=h, json={"grinder": "nope"}).status_code == 422
    assert client.patch("/v1/me", headers=h, json={"grinder_esp": "c3"}).json()["error"] == "espresso"
    assert client.patch("/v1/me", headers=h, json={"grinder": "ode2", "grinder_esp": "df64v", "name": " وليد "}).json()["name"] == "وليد"


def test_delete_account_removes_everything(client, app):
    h = signup(client)
    assert client.post("/v1/me/delete", headers=h, json={"password": "wrong"}).status_code == 401
    assert client.post("/v1/me/delete", headers=h, json={"password": "قهوة-مختصة-2026"}).json()["ok"]
    with app.state.bn.Session() as d:
        assert d.query(T.User).count() == 0 and d.query(T.Session).count() == 0


def test_security_headers_and_errors(client):
    r = client.get("/healthz"); assert r.status_code == 200
    for k in ("X-Content-Type-Options", "Content-Security-Policy", "X-Frame-Options", "Strict-Transport-Security", "X-Request-Id"):
        assert k in r.headers
    r = client.post("/v1/auth/login", content=b"{not json", headers={"Content-Type": "application/json"}); assert r.status_code == 422
    assert "Traceback" not in r.text


# ---------------------------------------------------------------- the free try, on the server
def test_free_try_then_limit(client, small_photos):
    h = signup(client)
    r = up(client, h, small_photos, "b_medium_1.jpg"); assert r.status_code == 200, r.text
    j = r.json(); assert j["roast"]["level"] == "medium" and j["plan"]["kind"] == "used" and j["v60"]["yours"]["dial"]
    r = up(client, h, small_photos, "b_dark_1.jpg"); assert r.status_code == 402 and r.json()["error"] == "limit"
    assert r.json()["plan"]["price"]["amount"] == 100
    shot = client.post("/v1/shots", headers=h, json={"dial": "12", "seconds": 30, "grams_out": 36}); assert shot.status_code == 402


def test_failed_photos_are_not_counted(client, small_photos):
    h = signup(client)
    for bad in (b"not an image at all", b"\x89PNG\r\n\x1a\n" + b"\0" * 100):
        r = client.post("/v1/beans", headers=h, files={"photo": ("x.png", bad, "image/png")}); assert r.status_code == 422
    r = up(client, h, small_photos, "all_40.jpg"); assert r.status_code == 422           # grounds, not beans
    r = up(client, h, small_photos, "b_light_3.jpg", url="/v1/grounds", dial="40"); assert r.status_code == 422   # beans, not grounds
    assert client.get("/v1/me", headers=h).json()["plan"]["free_left"] == 1
    assert up(client, h, small_photos, "b_light_3.jpg").json()["roast"]["level"] == "light"


def test_free_try_cannot_be_used_twice_at_once(client, small_photos):
    h = signup(client); codes = []
    def go(): codes.append(up(client, h, small_photos, "b_medium_1.jpg").status_code)
    th = [threading.Thread(target=go) for _ in range(6)]; [t.start() for t in th]; [t.join() for t in th]
    assert sorted(codes) == [200] + [402] * 5, codes


def test_new_month_gives_a_new_try(app):
    from datetime import datetime, timezone
    with app.state.bn.Session() as d:
        u = T.User(email="m@example.com", pw="x"); d.add(u); d.commit()
        jan31 = datetime(2027, 1, 31, 20, 59, tzinfo=timezone.utc)          # 23:59 in Riyadh
        p = services.plan(d, u, 1, "Asia/Riyadh", jan31); assert p.month == "2027-01" and p.next_free.isoformat() == "2027-01-31T21:00:00+00:00"
        assert services.spend(d, u, "beans", p, 1) and not services.spend(d, u, "beans", p, 1)
        assert services.plan(d, u, 1, "Asia/Riyadh", jan31).kind == "used"
        feb = services.plan(d, u, 1, "Asia/Riyadh", jan31 + timedelta(minutes=2)); assert feb.month == "2027-02" and feb.kind == "free"


def test_upload_limits(client):
    h = signup(client)
    big = b"\xff\xd8\xff" + b"0" * (13 * 2 ** 20)
    assert client.post("/v1/beans", headers=h, files={"photo": ("x.jpg", big, "image/jpeg")}).status_code == 413
    import io; from PIL import Image
    bomb = io.BytesIO(); Image.new("L", (12000, 12000)).save(bomb, "PNG")              # 144 MP of nothing, a few KB on the wire
    r = client.post("/v1/beans", headers=h, files={"photo": ("b.png", bomb.getvalue(), "image/png")}); assert r.status_code == 422 and r.json()["error"] in ("pixels", "broken")
    assert client.post("/v1/beans", headers=h, files={"photo": ("x.svg", b"<svg onload=alert(1)>", "image/svg+xml")}).json()["error"] == "type"


# ---------------------------------------------------------------- paying
def pay_flow(client, fake, h):
    co = client.post("/v1/billing/checkout", headers=h).json(); assert co["url"].startswith("https://")
    return co["invoice"]


def test_pay_then_unlimited(client, fake, small_photos):
    h = signup(client); up(client, h, small_photos, "b_medium_1.jpg")
    inv = pay_flow(client, fake, h)
    assert client.get(f"/v1/billing/checkout/{inv}", headers=h).json() == {"status": "initiated", "active": False}
    fake.pay(inv)
    r = client.get(f"/v1/billing/checkout/{inv}", headers=h).json(); assert r["active"] and r["new"]
    assert client.get(f"/v1/billing/checkout/{inv}", headers=h).json()["new"] is False         # checking again adds nothing
    me = client.get("/v1/me", headers=h).json()["plan"]; assert me["kind"] == "subscribed"
    for n in ("b_dark_1.jpg", "b_light_3.jpg", "b_medium_1.jpg"):
        assert up(client, h, small_photos, n).status_code == 200


def test_webhook_rules(client, fake, app):
    h = signup(client); inv = pay_flow(client, fake, h); pid = fake.pay(inv)
    ev = {"id": "ev1", "type": "payment_paid", "secret_token": "w" * 32, "data": {"id": pid, "status": "paid"}}
    assert client.post("/v1/billing/webhook", json={**ev, "secret_token": "wrong"}).status_code == 401
    assert client.post("/v1/billing/webhook", json={k: v for k, v in ev.items() if k != "secret_token"}).status_code == 401
    assert client.post("/v1/billing/webhook", content=b"[]", headers={"content-type": "application/json"}).status_code == 401
    r = client.post("/v1/billing/webhook", json=ev); assert r.status_code == 200 and r.json()["active"] and r.json()["new"]
    assert client.post("/v1/billing/webhook", json=ev).json()["new"] is False             # Moyasar retries: still one month
    with app.state.bn.Session() as d:
        assert d.query(T.Subscription).count() == 1


def test_webhook_cannot_be_faked(client, fake):
    h = signup(client); inv = pay_flow(client, fake, h)
    ev = lambda pid: {"type": "payment_paid", "secret_token": "w" * 32, "data": {"id": pid, "status": "paid", "amount": 10000}}
    assert client.post("/v1/billing/webhook", json=ev("pay_made_up")).status_code == 502      # Moyasar does not know it
    cheap = fake.pay(inv, amount=100)                                                          # paid 1 riyal on a 100 riyal invoice
    assert client.post("/v1/billing/webhook", json=ev(cheap)).json().get("active") is False
    fake.invoices["inv_other"] = {"id": "inv_other", "status": "paid", "amount": 10000, "currency": "SAR", "url": "", "payments": []}
    other = fake.pay("inv_other")                                                              # someone else's invoice, not opened by us
    assert client.post("/v1/billing/webhook", json=ev(other)).json()["ignored"] == "unknown invoice"
    failed = fake.pay(inv, status="failed")
    assert client.post("/v1/billing/webhook", json=ev(failed)).json()["ignored"] == "not paid"
    assert client.get("/v1/me", headers=h).json()["plan"]["kind"] == "free"


def test_cannot_see_someone_elses_checkout(client, fake):
    h1 = signup(client, "a@example.com"); inv = pay_flow(client, fake, h1); fake.pay(inv)
    h2 = signup(client, "b@example.com")
    assert client.get(f"/v1/billing/checkout/{inv}", headers=h2).status_code == 404
    assert client.get("/v1/me", headers=h2).json()["plan"]["kind"] == "free"


def test_payments_down(client, fake):
    h = signup(client); fake.down = True
    r = client.post("/v1/billing/checkout", headers=h); assert r.status_code == 502 and r.json()["error"] == "pay"


def test_renewal_adds_after_current_period(client, fake, app):
    h = signup(client)
    for _ in range(2):
        inv = pay_flow(client, fake, h); fake.pay(inv); client.get(f"/v1/billing/checkout/{inv}", headers=h)
    end = client.get("/v1/me", headers=h).json()["plan"]["ends"]
    from datetime import datetime
    days = (datetime.fromisoformat(end) - T.now()).total_seconds() / 86400; assert 59.9 < days <= 60


# ---------------------------------------------------------------- the owner
def test_admin_pages(client, app, fake):
    hu = signup(client, "user@example.com"); ha = signup(client, "owner@example.com"); make_admin(app, "owner@example.com")
    assert client.get("/v1/admin/stats", headers=hu).status_code == 403
    users = client.get("/v1/admin/users", headers=ha).json(); uid = next(u["id"] for u in users if u["email"] == "user@example.com")
    assert client.post(f"/v1/admin/users/{uid}/grant", headers=hu, json={"days": 30}).status_code == 403
    assert client.post(f"/v1/admin/users/{uid}/grant", headers=ha, json={"days": 30}).status_code == 200
    assert client.get("/v1/me", headers=hu).json()["plan"]["kind"] == "subscribed"
    st = client.get("/v1/admin/stats", headers=ha).json(); assert st["subscribed"] == 1 and st["monthly_revenue_sar"] == 100
    assert client.post(f"/v1/admin/users/{uid}/stop", headers=ha).json()["stopped"] == 1
    assert client.get("/v1/me", headers=hu).json()["plan"]["kind"] == "free"
    acts = [a["action"] for a in client.get("/v1/admin/audit", headers=ha).json()]; assert "subscription.add" in acts and "subscription.stop" in acts
    assert client.get("/v1/me", headers=ha).json()["plan"]["kind"] == "owner"
    assert client.post(f"/v1/admin/users/99999/grant", headers=ha, json={"days": 30}).status_code == 404


def test_owner_is_never_limited(client, app, small_photos):
    ha = signup(client, "owner@example.com"); make_admin(app, "owner@example.com")
    for n in ("b_dark_1.jpg", "b_light_3.jpg", "b_medium_1.jpg"):
        assert up(client, ha, small_photos, n).status_code == 200


# ---------------------------------------------------------------- the measuring itself, through the API
def test_grounds_measure_and_learn(client, app, small_photos):
    ha = signup(client, "owner@example.com"); make_admin(app, "owner@example.com")
    client.patch("/v1/me", headers=ha, json={"grinder": "df54"})
    r = up(client, ha, small_photos, "all_40.jpg", url="/v1/grounds", dial="40"); assert r.status_code == 200, r.text
    j = r.json(); assert j["measured"]["grains"] > 500 and j["saved_for_calibration"] and j["calibrated_from"] == 1
    assert abs(float(j["dial_now"]) - 40) < 1e-9 and j["move"] in ("finer", "coarser", "keep")
    r = up(client, ha, small_photos, "all_20.jpg", url="/v1/grounds", dial="٢٠"); assert r.json()["calibrated_from"] == 2   # Arabic digits
    r = up(client, ha, small_photos, "one_60_1.jpg", url="/v1/grounds", dial="20").json()     # a second photo at 20, pooled with the first
    assert r["calibrated_from"] == 2 and r["measured"]["photos"] == 2 and r["measured"]["grains"] > 2118
    assert up(client, ha, small_photos, "all_20.jpg", url="/v1/grounds", dial="abc").status_code == 422


def test_espresso_coach(client, app):
    ha = signup(client, "owner@example.com"); make_admin(app, "owner@example.com")
    client.patch("/v1/me", headers=ha, json={"grinder_esp": "df64v"})
    a = client.post("/v1/shots", headers=ha, json={"dial": "17", "seconds": 18, "grams_out": 36}).json()
    assert a["advice"] in ("move", "repeat") and float(a["dial_next"]) < 17          # too fast -> finer (smaller number)
    b = client.post("/v1/shots", headers=ha, json={"dial": a["dial_next"], "seconds": 28, "grams_out": 36}).json(); assert b["shots"] == 2
    assert len(client.get("/v1/shots", headers=ha).json()) == 2
    assert client.post("/v1/shots", headers=ha, json={"grinder": "c3", "dial": "12", "seconds": 28, "grams_out": 36}).json()["error"] == "espresso"


def test_feedback_moves_the_number(client, app, small_photos):
    ha = signup(client, "owner@example.com"); make_admin(app, "owner@example.com")
    r = up(client, ha, small_photos, "b_medium_1.jpg").json()
    f = client.post("/v1/feedback", headers=ha, json={"reading": r["reading"], "truth": "dark"}).json(); assert f["target_um"] == 645
    assert client.post("/v1/feedback", headers=ha, json={"reading": "made-up", "truth": "dark"}).status_code == 404
    hb = signup(client, "b@example.com")
    assert client.post("/v1/feedback", headers=hb, json={"reading": r["reading"], "truth": "light"}).status_code == 404   # not theirs
