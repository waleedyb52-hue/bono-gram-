"""The real Moyasar client against recorded-style answers, the production settings check, and the owner tool."""
import base64, json, sys
import httpx, pytest
from bnogram.payments import Moyasar, PaymentError
from bnogram.config import Settings


def client(handler):
    return Moyasar("sk_test_abc", client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_create_invoice_sends_halalas_and_basic_auth():
    seen = {}
    def h(req):
        seen["auth"] = req.headers["authorization"]; seen["body"] = json.loads(req.content); seen["url"] = str(req.url)
        return httpx.Response(201, json={"id": "inv_1", "status": "initiated", "amount": 10000, "currency": "SAR", "url": "https://checkout.moyasar.com/inv_1", "payments": []})
    inv = client(h).create_invoice(10000, "SAR", "Bnogram 30 days", "https://x/cb", "https://x/ok", "https://x/back")
    assert seen["url"] == "https://api.moyasar.com/v1/invoices" and seen["body"]["amount"] == 10000
    assert seen["auth"] == "Basic " + base64.b64encode(b"sk_test_abc:").decode()
    assert inv.id == "inv_1" and inv.paid_payment is None


def test_paid_invoice_names_the_paying_payment():
    h = lambda req: httpx.Response(200, json={"id": "inv_1", "status": "paid", "amount": 10000, "currency": "SAR", "url": "",
                                              "payments": [{"id": "pay_failed", "status": "failed"}, {"id": "pay_ok", "status": "paid"}]})
    assert client(h).invoice("inv_1").paid_payment == "pay_ok"


@pytest.mark.parametrize("bad", ["../admin", "inv 1", "a/b", "x" * 81, ""])
def test_ids_cannot_reach_other_paths(bad):
    with pytest.raises(PaymentError):
        client(lambda req: httpx.Response(200, json={"id": "x"})).invoice(bad)


@pytest.mark.parametrize("resp", [httpx.Response(401, json={}), httpx.Response(500, text="oops"), httpx.Response(200, text="<html>"),
                                  httpx.Response(200, json=[1, 2]), httpx.Response(200, json={"status": "paid"})])
def test_bad_answers_become_payment_errors(resp):
    with pytest.raises(PaymentError):
        client(lambda req: resp).invoice("inv_1")


def test_network_failure_and_missing_key():
    def h(req): raise httpx.ConnectTimeout("slow")
    with pytest.raises(PaymentError):
        client(h).payment("pay_1")
    with pytest.raises(PaymentError):
        Moyasar("").invoice("inv_1")


def test_production_refuses_unsafe_settings():
    with pytest.raises(RuntimeError):
        Settings(env="prod", moyasar_secret_key="", moyasar_webhook_token="w" * 30, public_url="https://a.sa").check()
    with pytest.raises(RuntimeError):
        Settings(env="prod", moyasar_secret_key="sk", moyasar_webhook_token="w" * 30, public_url="http://a.sa").check()
    with pytest.raises(RuntimeError):
        Settings(env="prod", moyasar_secret_key="sk", moyasar_webhook_token="short", public_url="https://a.sa").check()
    Settings(env="prod", moyasar_secret_key="sk", moyasar_webhook_token="w" * 30, public_url="https://a.sa").check()


def test_owner_tool(tmp_path, monkeypatch):
    monkeypatch.setenv("BN_DATABASE_URL", f"sqlite:///{tmp_path/'o.db'}")
    from bnogram import cli, config
    config.settings.cache_clear()
    answers = iter(["short", "قهوة-بنوجرام-مختصة-77"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda p="": next(answers))
    assert cli.main(["make-owner", "Owner@Example.com"]) == 1           # weak password refused
    assert cli.main(["make-owner", "Owner@Example.com"]) == 0
    from bnogram import db as T
    _, S = T.init(f"sqlite:///{tmp_path/'o.db'}")
    with S() as d:
        assert d.query(T.User).one().role == "admin"
    config.settings.cache_clear()
