"""Paystack premium flow: verify-only granting, amount checks, idempotency, webhooks."""

from __future__ import annotations

import json


def _checkout(env, headers, **body):
    payload = {"email": "ada@example.com", **body}
    return env.client.post("/api/naijatutor/payments/checkout", json=payload, headers=headers)


def _me(env, headers):
    return env.client.get("/api/naijatutor/me", headers=headers).json()


def test_returning_from_checkout_without_paying_does_not_grant_premium(nt_env):
    h = nt_env.make_student()
    resp = _checkout(nt_env, h)
    assert resp.status_code == 200, resp.text
    ref = resp.json()["reference"]
    assert resp.json()["authorization_url"].startswith("https://checkout.paystack.com/")
    assert resp.json()["amount_kobo"] == 150000
    # The callback page calls verify; Paystack says it was not paid.
    v = nt_env.client.get(f"/api/naijatutor/payments/verify/{ref}", headers=h)
    assert v.status_code == 200
    assert v.json()["status"] == "abandoned"
    assert _me(nt_env, h)["plan"] == "demo"


def test_verified_payment_grants_lifetime_premium_on_every_device(nt_env):
    h = nt_env.make_student()
    ref = _checkout(nt_env, h).json()["reference"]
    nt_env.fake.pay(ref)
    v = nt_env.client.get(f"/api/naijatutor/payments/verify/{ref}", headers=h).json()
    assert v["status"] == "success"
    assert v["receipt_number"].startswith("NTR-")
    assert v["amount_display"] == "₦1,500"
    assert _me(nt_env, h)["plan"] == "premium"
    other_device = {**h, "X-NaijaTutor-Device": "a-different-phone-99"}
    assert _me(nt_env, other_device)["plan"] == "premium"
    # Receipt is printable and mentions the amount; it never includes card data.
    r = nt_env.client.get(f"/api/naijatutor/payments/{ref}/receipt", headers=h)
    assert r.status_code == 200 and "₦1,500" in r.text and ref in r.text
    # A second checkout is refused.
    assert _checkout(nt_env, h).status_code == 409


def test_amount_or_currency_or_account_mismatch_is_rejected(nt_env):
    h = nt_env.make_student()
    ref = _checkout(nt_env, h).json()["reference"]
    nt_env.fake.pay(ref, amount=1500)  # ₦15, not ₦1,500
    v = nt_env.client.get(f"/api/naijatutor/payments/verify/{ref}", headers=h).json()
    assert v["status"] == "failed"
    assert _me(nt_env, h)["plan"] == "demo"
    audit = nt_env.client.get("/api/naijatutor/admin/audit", headers=nt_env.admin_headers).json()
    assert any(
        a["action"] == "payment.rejected" and "amount mismatch" in a["reason"] for a in audit
    )

    h2 = nt_env.make_student("bola", device="dev-bola-0002")
    ref2 = _checkout(nt_env, h2, email="bola@example.com").json()["reference"]
    nt_env.fake.pay(ref2, currency="USD")
    assert (
        nt_env.client.get(f"/api/naijatutor/payments/verify/{ref2}", headers=h2).json()["status"]
        == "failed"
    )

    h3 = nt_env.make_student("chika", device="dev-chika-003")
    ref3 = _checkout(nt_env, h3, email="chika@example.com").json()["reference"]
    nt_env.fake.pay(ref3, metadata={"user_id": "someone-else"})
    assert (
        nt_env.client.get(f"/api/naijatutor/payments/verify/{ref3}", headers=h3).json()["status"]
        == "failed"
    )
    assert _me(nt_env, h3)["plan"] == "demo"


def test_student_cannot_verify_or_read_another_students_payment(nt_env):
    h1 = nt_env.make_student()
    h2 = nt_env.make_student("bola", device="dev-bola-0002")
    ref = _checkout(nt_env, h1).json()["reference"]
    nt_env.fake.pay(ref)
    assert (
        nt_env.client.get(f"/api/naijatutor/payments/verify/{ref}", headers=h2).status_code == 404
    )
    assert (
        nt_env.client.get(f"/api/naijatutor/payments/{ref}/receipt", headers=h2).status_code == 404
    )
    assert _me(nt_env, h2)["plan"] == "demo"


def test_verify_is_idempotent_and_does_not_duplicate_receipts(nt_env):
    h = nt_env.make_student()
    ref = _checkout(nt_env, h).json()["reference"]
    nt_env.fake.pay(ref)
    first = nt_env.client.get(f"/api/naijatutor/payments/verify/{ref}", headers=h).json()
    calls = nt_env.fake.verify_calls
    second = nt_env.client.get(f"/api/naijatutor/payments/verify/{ref}", headers=h).json()
    assert first["receipt_number"] == second["receipt_number"]
    assert nt_env.fake.verify_calls == calls  # already-successful payments are not re-queried
    overview = nt_env.client.get(
        "/api/naijatutor/admin/overview", headers=nt_env.admin_headers
    ).json()
    assert overview["premium_students"] == 1
    assert overview["revenue_kobo"] == 150000


def test_pending_checkout_is_reused(nt_env):
    h = nt_env.make_student()
    a = _checkout(nt_env, h).json()
    b = _checkout(nt_env, h).json()
    assert b["reused"] is True and b["reference"] == a["reference"]


def test_ios_app_cannot_start_checkout(nt_env):
    h = nt_env.make_student()
    resp = _checkout(nt_env, {**h, "X-NaijaTutor-Platform": "ios"})
    assert resp.status_code == 403
    cfg = nt_env.client.get(
        "/api/naijatutor/public/config", headers={"X-NaijaTutor-Platform": "ios"}
    ).json()
    assert cfg["purchase_allowed"] is False
    assert nt_env.client.get("/api/naijatutor/public/config").json()["purchase_allowed"] is True


def test_gateway_error_marks_payment_failed(nt_env):
    h = nt_env.make_student()
    nt_env.fake.fail_initialize = True
    resp = _checkout(nt_env, h)
    assert resp.status_code == 502
    pays = nt_env.client.get("/api/naijatutor/payments", headers=h).json()
    assert pays[0]["status"] == "failed"


def test_payments_not_configured(nt_env, monkeypatch):
    monkeypatch.setenv("PAYSTACK_SECRET_KEY", "")
    h = nt_env.make_student()
    assert _checkout(nt_env, h).status_code == 503


def test_webhook_requires_valid_signature_and_is_deduplicated(nt_env):
    h = nt_env.make_student()
    ref = _checkout(nt_env, h).json()["reference"]
    nt_env.fake.pay(ref)
    body = json.dumps(
        {"event": "charge.success", "data": {"reference": ref, "amount": 150000}}
    ).encode()

    bad = nt_env.client.post(
        "/api/naijatutor/public/paystack/webhook",
        content=body,
        headers={"x-paystack-signature": "0" * 128, "content-type": "application/json"},
    )
    assert bad.status_code == 401
    assert _me(nt_env, h)["plan"] == "demo"

    good = nt_env.client.post(
        "/api/naijatutor/public/paystack/webhook",
        content=body,
        headers={"x-paystack-signature": nt_env.sign(body), "content-type": "application/json"},
    )
    assert good.status_code == 200
    assert _me(nt_env, h)["plan"] == "premium"
    calls = nt_env.fake.verify_calls
    again = nt_env.client.post(
        "/api/naijatutor/public/paystack/webhook",
        content=body,
        headers={"x-paystack-signature": nt_env.sign(body), "content-type": "application/json"},
    )
    assert again.status_code == 200
    assert nt_env.fake.verify_calls == calls


def test_forged_webhook_with_valid_signature_still_needs_paystack_confirmation(nt_env):
    """Even a correctly signed event is re-checked against the verify API."""
    h = nt_env.make_student()
    ref = _checkout(nt_env, h).json()["reference"]  # never paid on Paystack's side
    body = json.dumps({"event": "charge.success", "data": {"reference": ref}}).encode()
    resp = nt_env.client.post(
        "/api/naijatutor/public/paystack/webhook",
        content=body,
        headers={"x-paystack-signature": nt_env.sign(body)},
    )
    assert resp.status_code == 200
    assert _me(nt_env, h)["plan"] == "demo"
