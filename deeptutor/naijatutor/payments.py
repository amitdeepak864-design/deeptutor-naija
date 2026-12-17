"""Premium checkout, verification, webhooks and receipts.

Rules:

1. Every checkout gets a new unique reference and a ``pending`` row.
2. Premium is granted **only** by :func:`verify_and_fulfil`, which asks
   Paystack's verify endpoint and checks status, amount, currency, reference
   and the user id in the metadata. Returning from the payment page or
   receiving a webhook only *triggers* this check.
3. Fulfilment is idempotent: the payment row moves to ``success`` with a
   conditional ``UPDATE … WHERE status <> 'success'`` inside one transaction,
   so concurrent verify + webhook calls grant once and issue one receipt.
4. No card data is ever received or stored; Paystack hosts the checkout.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import html
import json
import re
import secrets
import time
from typing import Any
import uuid

from . import paystack
from .access import audit, grant_premium, record_activity
from .db import connect, transaction, utc_now
from .settings import CURRENCY, premium_price_kobo, public_url

REFERENCE_RE = re.compile(r"^NT-[A-Z0-9]{6,40}$")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,24}$")


class PaymentError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class CheckoutRequest:
    user_id: str
    username: str
    email: str
    paid_by: str = "student"  # or "guardian"
    guardian_name: str = ""
    platform: str = "web"


def new_reference() -> str:
    stamp = format(int(time.time()), "X")
    return f"NT-{stamp}{secrets.token_hex(6).upper()}"


def format_naira(kobo: int) -> str:
    naira, rem = divmod(int(kobo), 100)
    return f"₦{naira:,}" + (f".{rem:02d}" if rem else "")


async def start_checkout(req: CheckoutRequest) -> dict[str, Any]:
    email = req.email.strip()
    if not EMAIL_RE.match(email):
        raise PaymentError("Enter a valid email address for the Paystack receipt.")
    if req.paid_by not in {"student", "guardian"}:
        raise PaymentError("paid_by must be 'student' or 'guardian'.")
    if req.paid_by == "guardian" and not req.guardian_name.strip():
        raise PaymentError("Enter the parent or guardian's name.")
    with connect() as conn:
        if conn.execute(
            "SELECT 1 FROM nt_entitlements WHERE user_id = ? AND status = 'active'", (req.user_id,)
        ).fetchone():
            raise PaymentError("This account already has Premium. No payment is needed.", 409)
        recent = conn.execute(
            "SELECT reference, authorization_url FROM nt_payments WHERE user_id = ? AND status = 'pending' "
            "AND authorization_url <> '' AND created_at >= datetime('now', '-30 minutes') "
            "ORDER BY id DESC LIMIT 1",
            (req.user_id,),
        ).fetchone()
    if recent:
        # Re-use a fresh pending checkout instead of opening parallel ones.
        return {
            "reference": recent["reference"],
            "authorization_url": recent["authorization_url"],
            "reused": True,
        }

    amount = premium_price_kobo()
    reference = new_reference()
    now = utc_now()
    with transaction() as conn:
        conn.execute(
            "INSERT INTO nt_payments(reference, user_id, amount_kobo, currency, status, payer_email, paid_by, "
            "guardian_name, created_at, updated_at) VALUES (?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?)",
            (
                reference,
                req.user_id,
                amount,
                CURRENCY,
                email,
                req.paid_by,
                req.guardian_name.strip()[:120],
                now,
                now,
            ),
        )
    try:
        data = await paystack.initialize_transaction(
            email=email,
            amount_kobo=amount,
            reference=reference,
            callback_url=f"{public_url()}/naija/payment?reference={reference}",
            metadata={
                "user_id": req.user_id,
                "username": req.username,
                "plan": "premium_lifetime",
                "paid_by": req.paid_by,
                "platform": req.platform,
                "custom_fields": [
                    {
                        "display_name": "NaijaTutor account",
                        "variable_name": "account",
                        "value": req.username,
                    },
                ],
            },
        )
    except paystack.PaystackError as exc:
        with transaction() as conn:
            conn.execute(
                "UPDATE nt_payments SET status = 'failed', gateway_response = ?, updated_at = ? "
                "WHERE reference = ? AND status = 'pending'",
                (str(exc)[:300], utc_now(), reference),
            )
        status = 503 if isinstance(exc, paystack.PaystackNotConfigured) else 502
        raise PaymentError(str(exc), status) from exc
    url = str(data.get("authorization_url") or "")
    if not url.startswith("https://"):
        raise PaymentError("Paystack did not return a checkout link.", 502)
    with transaction() as conn:
        conn.execute(
            "UPDATE nt_payments SET authorization_url = ?, access_code = ?, updated_at = ? WHERE reference = ?",
            (url, str(data.get("access_code") or ""), utc_now(), reference),
        )
    return {
        "reference": reference,
        "authorization_url": url,
        "amount_kobo": amount,
        "reused": False,
    }


def _receipt_number(conn) -> str:
    count = conn.execute(
        "SELECT COUNT(*) AS n FROM nt_payments WHERE receipt_number IS NOT NULL"
    ).fetchone()["n"]
    return f"NTR-{utc_now()[:4]}-{int(count) + 1:06d}"


async def verify_and_fulfil(
    reference: str, *, expected_user_id: str | None = None, trigger: str = "client"
) -> dict[str, Any]:
    """Ask Paystack about ``reference`` and grant premium if, and only if, it checks out."""
    if not REFERENCE_RE.match(reference or ""):
        raise PaymentError("Unknown payment reference.", 404)
    with connect() as conn:
        row = conn.execute("SELECT * FROM nt_payments WHERE reference = ?", (reference,)).fetchone()
    if row is None:
        raise PaymentError("Unknown payment reference.", 404)
    if expected_user_id is not None and row["user_id"] != expected_user_id:
        raise PaymentError("Unknown payment reference.", 404)
    if row["status"] == "success":
        return _public_payment(dict(row))

    data = await paystack.verify_transaction(reference)
    gateway_status = str(data.get("status") or "")
    problems: list[str] = []
    if gateway_status != "success":
        problems.append(f"status={gateway_status or 'unknown'}")
    if str(data.get("reference") or "") != reference:
        problems.append("reference mismatch")
    if int(data.get("amount") or -1) != int(row["amount_kobo"]):
        problems.append("amount mismatch")
    if str(data.get("currency") or "").upper() != CURRENCY:
        problems.append("currency mismatch")
    metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    if str(metadata.get("user_id") or "") != row["user_id"]:
        problems.append("account mismatch")

    now = utc_now()
    with transaction() as conn:
        current = conn.execute(
            "SELECT * FROM nt_payments WHERE reference = ?", (reference,)
        ).fetchone()
        if current["status"] == "success":
            return _public_payment(dict(current))
        if not problems:
            receipt = _receipt_number(conn)
            cur = conn.execute(
                "UPDATE nt_payments SET status = 'success', gateway_transaction_id = ?, gateway_response = ?, "
                "channel = ?, paid_at = ?, verified_at = ?, receipt_number = ?, updated_at = ? "
                "WHERE reference = ? AND status <> 'success'",
                (
                    str(data.get("id") or ""),
                    str(data.get("gateway_response") or "")[:300],
                    str(data.get("channel") or ""),
                    str(data.get("paid_at") or now),
                    now,
                    receipt,
                    now,
                    reference,
                ),
            )
            if cur.rowcount == 1:
                grant_premium(conn, row["user_id"], source="paystack", payment_reference=reference)
                audit(
                    conn,
                    actor_id="system",
                    actor_name=f"paystack:{trigger}",
                    action="premium.granted",
                    target_user_id=row["user_id"],
                    reason="Verified Paystack payment",
                    details={"reference": reference, "amount_kobo": row["amount_kobo"]},
                )
        else:
            terminal = gateway_status in {"failed", "abandoned", "reversed"}
            new_status = (
                "abandoned"
                if gateway_status == "abandoned"
                else ("failed" if terminal or gateway_status == "success" else "pending")
            )
            # A "success" with mismatched amount/currency/account is treated as failed and flagged.
            note = "; ".join(problems)
            conn.execute(
                "UPDATE nt_payments SET status = ?, gateway_response = ?, updated_at = ? "
                "WHERE reference = ? AND status <> 'success'",
                (
                    new_status,
                    (str(data.get("gateway_response") or "") + f" [{note}]")[:300],
                    now,
                    reference,
                ),
            )
            if gateway_status == "success":
                audit(
                    conn,
                    actor_id="system",
                    actor_name=f"paystack:{trigger}",
                    action="payment.rejected",
                    target_user_id=row["user_id"],
                    reason=note,
                    details={"reference": reference},
                )
        final = conn.execute(
            "SELECT * FROM nt_payments WHERE reference = ?", (reference,)
        ).fetchone()
    if final["status"] == "success" and not problems:
        record_activity(
            final["user_id"], "payment", f"Premium activated ({format_naira(final['amount_kobo'])})"
        )
    return _public_payment(dict(final))


def _public_payment(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "reference": row["reference"],
        "status": row["status"],
        "amount_kobo": row["amount_kobo"],
        "amount_display": format_naira(row["amount_kobo"]),
        "currency": row["currency"],
        "paid_by": row["paid_by"],
        "payer_email": row["payer_email"],
        "channel": row["channel"],
        "paid_at": row["paid_at"],
        "receipt_number": row["receipt_number"],
        "created_at": row["created_at"],
        "message": {
            "success": "Payment confirmed. Premium is now active on your account on every device.",
            "pending": "We have not received confirmation from Paystack yet. If you paid, this page will update shortly.",
            "failed": "This payment did not go through. You have not been charged for Premium; you can try again.",
            "abandoned": "This checkout was not completed. You can start a new payment at any time.",
        }[row["status"]],
    }


def list_payments(user_id: str) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM nt_payments WHERE user_id = ? ORDER BY id DESC LIMIT 50", (user_id,)
        ).fetchall()
    return [_public_payment(dict(r)) for r in rows]


async def handle_webhook(raw_body: bytes, signature: str | None) -> dict[str, Any]:
    valid = paystack.valid_webhook_signature(raw_body, signature)
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        payload = {}
    event = str(payload.get("event") or "")
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    reference = str(data.get("reference") or "")
    # Only genuine deliveries take part in de-duplication: a forged copy sent
    # first must not make the real event look like a repeat.
    key = hashlib.sha256(raw_body).hexdigest() if valid else f"invalid:{uuid.uuid4().hex}"
    with transaction() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO nt_webhook_events(event_key, event, reference, signature_valid, outcome, received_at) "
            "VALUES (?, ?, ?, ?, '', ?)",
            (key, event[:80], reference[:80], int(valid), utc_now()),
        )
        duplicate = cur.rowcount == 0
    if not valid:
        return {"accepted": False, "reason": "invalid signature"}
    if duplicate:
        return {"accepted": True, "duplicate": True}
    outcome = "ignored"
    if event == "charge.success" and REFERENCE_RE.match(reference):
        try:
            result = await verify_and_fulfil(reference, trigger="webhook")
            outcome = result["status"]
        except PaymentError as exc:
            outcome = f"error: {exc}"
        except paystack.PaystackError as exc:
            outcome = f"gateway error: {exc}"
    with transaction() as conn:
        conn.execute(
            "UPDATE nt_webhook_events SET outcome = ? WHERE event_key = ?", (outcome[:200], key)
        )
    return {"accepted": True, "outcome": outcome}


def receipt_html(user_id: str, reference: str, *, is_admin: bool = False) -> str:
    with connect() as conn:
        row = conn.execute("SELECT * FROM nt_payments WHERE reference = ?", (reference,)).fetchone()
        profile = None
        if row is not None:
            profile = conn.execute(
                "SELECT * FROM nt_profiles WHERE user_id = ?", (row["user_id"],)
            ).fetchone()
    if row is None or (row["user_id"] != user_id and not is_admin) or row["status"] != "success":
        raise PaymentError("Receipt not found.", 404)
    e = html.escape
    name = (
        profile["full_name"]
        if profile and profile["full_name"]
        else (profile["username"] if profile else "")
    )
    paid_by = (
        "Parent/guardian: " + e(row["guardian_name"]) if row["paid_by"] == "guardian" else "Student"
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Receipt {e(row["receipt_number"] or "")} — NaijaTutor AI</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#0f172a;max-width:640px;margin:32px auto;padding:0 16px}}
h1{{color:#047857;font-size:22px;margin:0}} .muted{{color:#475569}} table{{width:100%;border-collapse:collapse;margin:24px 0}}
td{{padding:10px 0;border-bottom:1px solid #e2e8f0;vertical-align:top}} td:first-child{{color:#475569;width:42%}}
.total{{font-size:20px;font-weight:700}} .badge{{display:inline-block;background:#d1fae5;color:#065f46;border-radius:999px;padding:2px 10px;font-size:13px}}
button{{background:#047857;color:#fff;border:0;border-radius:8px;padding:10px 16px;font-size:15px;cursor:pointer}}
@media print{{button{{display:none}}}}
</style></head><body>
<h1>NaijaTutor AI</h1><p class="muted">Payment receipt</p>
<table>
<tr><td>Receipt number</td><td>{e(row["receipt_number"] or "")}</td></tr>
<tr><td>Student</td><td>{e(name)}</td></tr>
<tr><td>Paid by</td><td>{paid_by}</td></tr>
<tr><td>Item</td><td>NaijaTutor AI Premium — lifetime access (one-time payment)</td></tr>
<tr><td>Amount</td><td class="total">{e(format_naira(row["amount_kobo"]))}</td></tr>
<tr><td>Status</td><td><span class="badge">Paid</span></td></tr>
<tr><td>Payment date</td><td>{e(row["paid_at"] or row["verified_at"])}</td></tr>
<tr><td>Payment method</td><td>Paystack ({e(row["channel"] or "online")})</td></tr>
<tr><td>Transaction reference</td><td>{e(row["reference"])}</td></tr>
<tr><td>Receipt email</td><td>{e(row["payer_email"])}</td></tr>
</table>
<p class="muted">Lifetime access means access for as long as NaijaTutor AI operates the service; see the Terms and service-continuity policy.
No card details are stored by NaijaTutor AI; payments are processed by Paystack.</p>
<button onclick="window.print()">Print or save as PDF</button>
</body></html>"""
