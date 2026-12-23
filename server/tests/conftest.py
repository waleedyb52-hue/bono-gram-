import shutil, sys
from pathlib import Path
import cv2
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import os
PH = Path(os.environ.get("BN_PHOTOS", ROOT.parent / "web" / "ph"))   # test photos: beans on the card, and DF54 grounds at 20/40/60/80
from bnogram.config import Settings
from bnogram.api.app import create_app
from bnogram.payments import Invoice, PaymentError


class FakeMoyasar:
    """Stands in for Moyasar: invoices we open, payments people make, and what the API answers about them."""
    def __init__(self):
        self.key = "sk_test_x"; self.invoices = {}; self.payments = {}; self.down = False; self.n = 0

    def create_invoice(self, amount, currency, description, callback_url, success_url, back_url):
        if self.down: raise PaymentError("down")
        self.n += 1; i = f"inv_{self.n:04d}"
        self.invoices[i] = {"id": i, "status": "initiated", "amount": amount, "currency": currency, "url": f"https://checkout.example/{i}", "payments": []}
        return self._inv(i)

    def _inv(self, i):
        d = self.invoices[i]; paid = next((p["id"] for p in d["payments"] if p["status"] == "paid"), None)
        return Invoice(d["id"], d["status"], d["amount"], d["currency"], d["url"], paid)

    def invoice(self, i):
        if self.down: raise PaymentError("down")
        if i not in self.invoices: raise PaymentError("404")
        return self._inv(i)

    def payment(self, p):
        if self.down: raise PaymentError("down")
        if p not in self.payments: raise PaymentError("404")
        return self.payments[p]

    def pay(self, inv, amount=None, status="paid"):     # a person pays on Moyasar's page
        pid = f"pay_{len(self.payments) + 1:04d}"; d = self.invoices[inv]
        p = {"id": pid, "status": status, "amount": amount or d["amount"], "currency": d["currency"], "invoice_id": inv}
        self.payments[pid] = p; d["payments"].append(p)
        if status == "paid" and (amount or d["amount"]) == d["amount"]: d["status"] = "paid"
        return pid


@pytest.fixture
def fake():
    return FakeMoyasar()


@pytest.fixture
def app(tmp_path, fake):
    s = Settings(env="test", database_url=f"sqlite:///{tmp_path/'t.db'}", public_url="https://bnogram.test", moyasar_secret_key="sk_test_x",
                 moyasar_webhook_token="w" * 32, data_dir=tmp_path / "data", analysis_workers=2)
    return create_app(s, pay=fake)


@pytest.fixture
def client(app):
    with TestClient(app, base_url="https://bnogram.test") as c:
        yield c


def signup(c, email="sara@example.com", pw="قهوة-مختصة-2026"):
    r = c.post("/v1/auth/register", json={"email": email, "password": pw}); assert r.status_code == 201, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def make_admin(app, email):
    from bnogram import db as T
    from sqlalchemy import update
    with app.state.bn.Session() as d:
        d.execute(update(T.User).where(T.User.email == email).values(role="admin")); d.commit()


def photo(name):
    return (name, (PH / name).read_bytes(), "image/jpeg")


@pytest.fixture(scope="session")
def small_photos(tmp_path_factory):
    """Phone photos are 12 MP; the server shrinks them anyway. Smaller copies keep the tests quick."""
    out = tmp_path_factory.mktemp("ph"); res = {}
    for n in ("b_light_3.jpg", "b_medium_1.jpg", "b_dark_1.jpg", "one_60_1.jpg", "all_40.jpg", "all_20.jpg"):
        im = cv2.imread(str(PH / n)); k = 2000 / max(im.shape[:2]) if n.startswith("b_") else 1
        im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else im
        p = out / n; cv2.imwrite(str(p), im, [cv2.IMWRITE_JPEG_QUALITY, 92]); res[n] = p.read_bytes()
    return res
