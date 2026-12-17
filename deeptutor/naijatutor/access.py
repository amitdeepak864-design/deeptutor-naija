"""Demo/premium access: entitlements, quotas and usage, all server-side.

Quotas are counted per account and, for demo accounts, also per device and
per network fingerprint (salted hashes, never raw IPs). Creating a second
account on the same phone or clearing browser storage therefore does not
reset the demo allowance. Counting happens in one ``BEGIN IMMEDIATE``
transaction, so concurrent requests cannot overspend.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import hashlib
import hmac
import ipaddress
import json
from typing import Any, Literal

from .db import connect, transaction, utc_now
from .settings import PREMIUM_PLAN, hash_salt, load_admin_settings

Kind = Literal["ai_question", "cbt_question"]
KINDS: tuple[str, ...] = ("ai_question", "cbt_question")

# Nigerian time (WAT, UTC+1, no DST): daily allowances reset at local midnight.
WAT = timezone(timedelta(hours=1))


class QuotaExceeded(Exception):
    """Raised when a request would exceed the caller's allowance."""

    def __init__(self, kind: str, message: str, *, upgrade: bool) -> None:
        super().__init__(message)
        self.kind = kind
        self.upgrade = upgrade


def today() -> str:
    return datetime.now(WAT).date().isoformat()


# ── fingerprints ──────────────────────────────────────────────────────────


def _digest(value: str) -> str:
    return hmac.new(hash_salt().encode(), value.encode(), hashlib.sha256).hexdigest()[:32]


def network_fingerprint(ip: str | None) -> str:
    """Hash of the client's network: /24 for IPv4, /56 for IPv6.

    A whole prefix, not the exact address, so the cap still holds when a mobile
    carrier rotates the last octet. Empty when the IP is unknown.
    """
    if not ip:
        return ""
    try:
        addr = ipaddress.ip_address(ip.strip())
    except ValueError:
        return ""
    prefix = 24 if addr.version == 4 else 56
    network = ipaddress.ip_network(f"{addr}/{prefix}", strict=False)
    return _digest(f"net:{network.network_address}")


def device_fingerprint(device_id: str | None) -> str:
    """Hash of the client-generated install id (``X-NaijaTutor-Device``)."""
    value = (device_id or "").strip()
    if not value or len(value) > 128:
        return ""
    return _digest(f"dev:{value}")


@dataclass(frozen=True)
class Caller:
    user_id: str
    username: str
    is_admin: bool = False
    device: str = ""  # hashed
    network: str = ""  # hashed


# ── entitlements ──────────────────────────────────────────────────────────


def is_premium(user_id: str) -> bool:
    with connect() as conn:
        row = conn.execute(
            "SELECT status FROM nt_entitlements WHERE user_id = ?", (user_id,)
        ).fetchone()
    return bool(row and row["status"] == "active")


def entitlement(user_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM nt_entitlements WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def grant_premium(
    conn,
    user_id: str,
    *,
    source: str,
    payment_reference: str = "",
) -> bool:
    """Activate premium inside the caller's transaction. Returns True if changed."""
    now = utc_now()
    row = conn.execute(
        "SELECT status FROM nt_entitlements WHERE user_id = ?", (user_id,)
    ).fetchone()
    if row and row["status"] == "active":
        return False
    conn.execute(
        "INSERT INTO nt_entitlements(user_id, plan, status, source, payment_reference, granted_at, revoked_at, updated_at) "
        "VALUES (?, ?, 'active', ?, ?, ?, '', ?) "
        "ON CONFLICT(user_id) DO UPDATE SET status = 'active', source = excluded.source, "
        "payment_reference = excluded.payment_reference, granted_at = excluded.granted_at, "
        "revoked_at = '', updated_at = excluded.updated_at",
        (user_id, PREMIUM_PLAN, source, payment_reference, now, now),
    )
    return True


def revoke_premium(conn, user_id: str) -> bool:
    now = utc_now()
    cur = conn.execute(
        "UPDATE nt_entitlements SET status = 'revoked', revoked_at = ?, updated_at = ? "
        "WHERE user_id = ? AND status = 'active'",
        (now, now, user_id),
    )
    return cur.rowcount > 0


# ── usage ─────────────────────────────────────────────────────────────────


def _count(conn, subject_kind: str, subject_id: str, kind: str, day: str | None) -> int:
    if not subject_id:
        return 0
    if day is None:
        row = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS n FROM nt_usage WHERE subject_kind = ? AND subject_id = ? AND kind = ?",
            (subject_kind, subject_id, kind),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT count AS n FROM nt_usage WHERE subject_kind = ? AND subject_id = ? AND day = ? AND kind = ?",
            (subject_kind, subject_id, day, kind),
        ).fetchone()
    return int(row["n"]) if row else 0


def _bump(conn, subject_kind: str, subject_id: str, kind: str, day: str, amount: int) -> None:
    if not subject_id:
        return
    conn.execute(
        "INSERT INTO nt_usage(subject_kind, subject_id, day, kind, count) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT(subject_kind, subject_id, day, kind) DO UPDATE SET count = count + excluded.count",
        (subject_kind, subject_id, day, kind, amount),
    )


def _limits(premium: bool, settings: dict[str, Any]) -> dict[str, int | None]:
    if premium:
        p = settings["premium"]
        return {
            "ai_question_daily": p["ai_questions_per_day"],
            "cbt_question_daily": p["cbt_questions_per_day"],
            "cbt_question_total": None,
            "device_ai_daily": None,
            "network_ai_daily": None,
        }
    d = settings["demo"]
    return {
        "ai_question_daily": d["ai_questions_per_day"],
        "cbt_question_daily": d["cbt_questions_per_day"],
        "cbt_question_total": d["cbt_questions_total"],
        "device_ai_daily": d["device_ai_questions_per_day"],
        "network_ai_daily": d["network_ai_questions_per_day"],
    }


def consume(caller: Caller, kind: Kind, amount: int = 1) -> dict[str, Any]:
    """Spend ``amount`` units of ``kind`` or raise :class:`QuotaExceeded`.

    Admins are never limited. Returns the updated usage status.
    """
    if kind not in KINDS:
        raise ValueError(f"unknown usage kind {kind!r}")
    if amount < 1:
        raise ValueError("amount must be positive")
    if caller.is_admin:
        return usage_status(caller)
    settings = load_admin_settings()
    day = today()
    with transaction() as conn:
        premium = bool(
            conn.execute(
                "SELECT 1 FROM nt_entitlements WHERE user_id = ? AND status = 'active'",
                (caller.user_id,),
            ).fetchone()
        )
        limits = _limits(premium, settings)
        upgrade = not premium
        label = "AI tutor questions" if kind == "ai_question" else "CBT practice questions"
        daily = limits[f"{kind}_daily"]
        used = _count(conn, "user", caller.user_id, kind, day)
        if daily is not None and used + amount > daily:
            if premium:
                msg = (
                    f"You have reached today's fair-use limit of {daily} {label}. "
                    "It resets at midnight (Nigerian time)."
                )
            else:
                msg = (
                    f"You have used all {daily} free {label} for today. "
                    "Upgrade to Premium (₦1,500, one-time) for full access, or come back tomorrow."
                )
            raise QuotaExceeded(kind, msg, upgrade=upgrade)
        if kind == "cbt_question" and limits["cbt_question_total"] is not None:
            total = _count(conn, "user", caller.user_id, kind, None)
            if total + amount > limits["cbt_question_total"]:
                raise QuotaExceeded(
                    kind,
                    f"Your free demo includes {limits['cbt_question_total']} CBT questions in total, "
                    "and you have used them. Upgrade to Premium (₦1,500, one-time) to keep practising.",
                    upgrade=True,
                )
        if kind == "ai_question" and not premium:
            for subject_kind, subject_id, cap in (
                ("device", caller.device, limits["device_ai_daily"]),
                ("network", caller.network, limits["network_ai_daily"]),
            ):
                if subject_id and cap is not None:
                    if _count(conn, subject_kind, subject_id, kind, day) + amount > cap:
                        raise QuotaExceeded(
                            kind,
                            "The free daily allowance for this "
                            f"{'device' if subject_kind == 'device' else 'network'} has been used up. "
                            "Upgrade to Premium (₦1,500, one-time) for full access.",
                            upgrade=True,
                        )
        _bump(conn, "user", caller.user_id, kind, day, amount)
        if not premium:
            _bump(conn, "device", caller.device, kind, day, amount)
            _bump(conn, "network", caller.network, kind, day, amount)
    return usage_status(caller)


def usage_status(caller: Caller) -> dict[str, Any]:
    settings = load_admin_settings()
    day = today()
    with connect() as conn:
        premium = caller.is_admin or bool(
            conn.execute(
                "SELECT 1 FROM nt_entitlements WHERE user_id = ? AND status = 'active'",
                (caller.user_id,),
            ).fetchone()
        )
        limits = _limits(premium, settings)
        out: dict[str, Any] = {}
        for kind in KINDS:
            used = _count(conn, "user", caller.user_id, kind, day)
            daily = None if caller.is_admin else limits[f"{kind}_daily"]
            entry: dict[str, Any] = {
                "used_today": used,
                "daily_limit": daily,
                "remaining_today": None if daily is None else max(daily - used, 0),
            }
            if (
                kind == "cbt_question"
                and limits["cbt_question_total"] is not None
                and not caller.is_admin
            ):
                total = _count(conn, "user", caller.user_id, kind, None)
                entry["used_total"] = total
                entry["total_limit"] = limits["cbt_question_total"]
                entry["remaining_total"] = max(limits["cbt_question_total"] - total, 0)
            out[kind] = entry
    return {
        "plan": "admin" if caller.is_admin else ("premium" if premium else "demo"),
        "resets_at": (
            datetime.combine(date.fromisoformat(day) + timedelta(days=1), datetime.min.time(), WAT)
        ).isoformat(),
        "usage": out,
    }


# ── activity and audit ────────────────────────────────────────────────────


def record_activity(user_id: str, kind: str, summary: str) -> None:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO nt_activity(user_id, kind, summary, created_at) VALUES (?, ?, ?, ?)",
            (user_id, kind, summary[:300], utc_now()),
        )


def audit(
    conn,
    *,
    actor_id: str,
    actor_name: str,
    action: str,
    target_user_id: str = "",
    reason: str = "",
    details: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        "INSERT INTO nt_audit(actor_id, actor_name, action, target_user_id, reason, details, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            actor_id,
            actor_name,
            action,
            target_user_id,
            reason[:500],
            json.dumps(details or {}),
            utc_now(),
        ),
    )
