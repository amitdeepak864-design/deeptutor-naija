"""Minimal Paystack REST client (server-side only).

Endpoints used:

* ``POST /transaction/initialize`` — start a checkout, get ``authorization_url``.
* ``GET  /transaction/verify/{reference}`` — authoritative payment status.

Webhooks are authenticated with the ``x-paystack-signature`` header: a hex
HMAC-SHA512 of the *raw* request body keyed with the secret key. Paystack's
newer ``Paystack-Signature`` header is not handled here; because a webhook is
only ever a trigger to call the verify endpoint, an unverifiable webhook cannot
grant anything.

The secret key comes from the environment and never leaves the server.
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

import httpx

from .settings import paystack_base_url, paystack_secret_key


class PaystackError(Exception):
    """Paystack could not be reached or rejected the request."""


class PaystackNotConfigured(PaystackError):
    """``PAYSTACK_SECRET_KEY`` is not set."""


def _headers() -> dict[str, str]:
    key = paystack_secret_key()
    if not key:
        raise PaystackNotConfigured(
            "Payments are not configured on this server (PAYSTACK_SECRET_KEY)."
        )
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


# Indirection so tests can inject an httpx transport without touching the network.
_transport: httpx.AsyncBaseTransport | None = None


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=paystack_base_url(), timeout=20.0, transport=_transport)


async def initialize_transaction(
    *,
    email: str,
    amount_kobo: int,
    reference: str,
    callback_url: str,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    body = {
        "email": email,
        "amount": amount_kobo,
        "currency": "NGN",
        "reference": reference,
        "callback_url": callback_url,
        "metadata": metadata,
    }
    try:
        async with _client() as client:
            resp = await client.post("/transaction/initialize", json=body, headers=_headers())
    except httpx.HTTPError as exc:
        raise PaystackError(f"Could not reach Paystack: {exc.__class__.__name__}") from exc
    data = _json(resp)
    if resp.status_code >= 400 or not data.get("status"):
        raise PaystackError(str(data.get("message") or f"Paystack error {resp.status_code}"))
    return dict(data.get("data") or {})


async def verify_transaction(reference: str) -> dict[str, Any]:
    try:
        async with _client() as client:
            resp = await client.get(f"/transaction/verify/{reference}", headers=_headers())
    except httpx.HTTPError as exc:
        raise PaystackError(f"Could not reach Paystack: {exc.__class__.__name__}") from exc
    data = _json(resp)
    if resp.status_code == 404:
        return {"status": "not_found"}
    if resp.status_code >= 400 or not data.get("status"):
        raise PaystackError(str(data.get("message") or f"Paystack error {resp.status_code}"))
    return dict(data.get("data") or {})


def _json(resp: httpx.Response) -> dict[str, Any]:
    try:
        payload = resp.json()
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def valid_webhook_signature(raw_body: bytes, signature: str | None) -> bool:
    key = paystack_secret_key()
    if not key or not signature:
        return False
    expected = hmac.new(key.encode(), raw_body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())
