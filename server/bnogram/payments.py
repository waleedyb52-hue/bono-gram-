"""Moyasar: open a hosted payment page for 100 SAR, then trust only what Moyasar's own API confirms."""
from __future__ import annotations

import re
from dataclasses import dataclass

import httpx


class PaymentError(Exception):
    pass


ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def _id(x: str) -> str:
    if not ID.match(str(x)):
        raise PaymentError("bad id")
    return str(x)


@dataclass
class Invoice:
    id: str
    status: str
    amount: int
    currency: str
    url: str
    paid_payment: str | None      # id of the payment that paid it


class Moyasar:
    def __init__(self, secret_key: str, api: str = "https://api.moyasar.com/v1", client: httpx.Client | None = None):
        self.key, self.api = secret_key, api.rstrip("/")
        self.http = client or httpx.Client(timeout=15)

    def _req(self, method: str, path: str, **kw) -> dict:
        if not self.key:
            raise PaymentError("payments are not set up")
        try:
            r = self.http.request(method, self.api + path, auth=(self.key, ""), **kw)
        except httpx.HTTPError as e:
            raise PaymentError(f"could not reach Moyasar: {type(e).__name__}") from None
        if r.status_code >= 400:
            raise PaymentError(f"Moyasar answered {r.status_code}")
        try:
            d = r.json()
        except ValueError:
            raise PaymentError("Moyasar sent something that is not JSON") from None
        if not isinstance(d, dict):
            raise PaymentError("unexpected answer from Moyasar")
        return d

    @staticmethod
    def _inv(d: dict) -> Invoice:
        if "id" not in d:
            raise PaymentError("invoice without id")
        paid = next((p.get("id") for p in d.get("payments") or [] if p.get("status") == "paid"), None)
        return Invoice(str(d["id"]), str(d.get("status", "")), int(d.get("amount", 0)), str(d.get("currency", "")), str(d.get("url", "")), paid)

    def create_invoice(self, amount: int, currency: str, description: str, callback_url: str, success_url: str, back_url: str) -> Invoice:
        return self._inv(self._req("POST", "/invoices", json={"amount": amount, "currency": currency, "description": description,
                                                              "callback_url": callback_url, "success_url": success_url, "back_url": back_url}))

    def invoice(self, invoice_id: str) -> Invoice:
        return self._inv(self._req("GET", f"/invoices/{_id(invoice_id)}"))

    def payment(self, payment_id: str) -> dict:
        return self._req("GET", f"/payments/{_id(payment_id)}")
