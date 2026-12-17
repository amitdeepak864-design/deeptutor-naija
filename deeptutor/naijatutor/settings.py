"""NaijaTutor configuration.

Two layers:

* **Environment** (secrets and deployment facts, never editable from the UI):
  ``NAIJATUTOR_ENABLED``, ``PAYSTACK_SECRET_KEY``, ``PAYSTACK_PUBLIC_KEY``,
  ``NAIJATUTOR_PUBLIC_URL``, ``NAIJATUTOR_HASH_SALT`` … See ``.env.example``.
* **Admin settings** stored in ``nt_settings`` (demo limits, fair-use limits,
  feature switches, the student model grant), editable at ``/naija/admin``.

The premium price is fixed by environment (default ₦1,500) so a compromised
admin session cannot change what Paystack charges without a redeploy.
"""

from __future__ import annotations

from copy import deepcopy
import json
import os
from typing import Any

from .db import connect, transaction, utc_now

PREMIUM_PLAN = "premium_lifetime"
CURRENCY = "NGN"


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def enabled() -> bool:
    """NaijaTutor business rules (quotas, premium) apply only when enabled."""
    return _env_bool("NAIJATUTOR_ENABLED", False)


def premium_price_kobo() -> int:
    raw = os.environ.get("NAIJATUTOR_PREMIUM_PRICE_KOBO", "150000").strip()
    try:
        value = int(raw)
    except ValueError:
        value = 150000
    return value if value > 0 else 150000


def paystack_secret_key() -> str:
    return os.environ.get("PAYSTACK_SECRET_KEY", "").strip()


def paystack_public_key() -> str:
    return os.environ.get("PAYSTACK_PUBLIC_KEY", "").strip()


def paystack_base_url() -> str:
    return os.environ.get("PAYSTACK_BASE_URL", "https://api.paystack.co").rstrip("/")


def public_url() -> str:
    """Public origin of the web app, used for the Paystack callback URL."""
    return os.environ.get("NAIJATUTOR_PUBLIC_URL", "http://localhost:3782").rstrip("/")


def hash_salt() -> str:
    """Salt for hashing IPs/device ids; stored values are never raw identifiers."""
    salt = os.environ.get("NAIJATUTOR_HASH_SALT", "").strip()
    if salt:
        return salt
    from deeptutor.services.auth import AUTH_SECRET  # reuse the JWT secret

    return str(AUTH_SECRET or "naijatutor-dev-salt")


def payments_configured() -> bool:
    return bool(paystack_secret_key())


DEFAULT_ADMIN_SETTINGS: dict[str, Any] = {
    "demo": {
        # Daily allowances for free accounts.
        "ai_questions_per_day": 10,
        "cbt_questions_per_day": 20,
        # Lifetime cap on free CBT questions, so a demo is a demo.
        "cbt_questions_total": 100,
        # Demo CBT: total number of mock attempts and questions per attempt.
        "cbt_attempts_total": 5,
        "cbt_max_questions_per_attempt": 20,
        # Shared daily cap for all accounts on one device / one network.
        "device_ai_questions_per_day": 15,
        "network_ai_questions_per_day": 60,
    },
    "premium": {
        # Fair-use safeguards for paid accounts (AI calls cost money).
        "ai_questions_per_day": 150,
        "cbt_questions_per_day": 600,
        "cbt_max_questions_per_attempt": 180,
    },
    "signup": {
        "open": True,
        "max_per_network_per_day": 5,
        "max_per_device_per_day": 2,
    },
    "features": {
        "premium_lessons": True,
        "theory_marking": True,
        "study_plan": True,
        "admission_guidance": True,
    },
    # Grant applied to every new student so they can use the tutor at once:
    # {"profile_id": "...", "model_ids": ["..."]} from Settings → Models.
    "student_model_grant": {"profile_id": "", "model_ids": []},
}


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(base)
    for key, value in override.items():
        if key in out and isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = _merge(out[key], value)
        elif key in out:
            out[key] = value
    return out


def load_admin_settings() -> dict[str, Any]:
    with connect() as conn:
        row = conn.execute("SELECT value FROM nt_settings WHERE key = 'admin'").fetchone()
    stored = json.loads(row["value"]) if row else {}
    return _merge(DEFAULT_ADMIN_SETTINGS, stored if isinstance(stored, dict) else {})


def _validate(settings: dict[str, Any]) -> None:
    for section in ("demo", "premium", "signup"):
        for key, value in settings[section].items():
            if key == "open":
                if not isinstance(value, bool):
                    raise ValueError("signup.open must be true or false")
                continue
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100000:
                raise ValueError(f"{section}.{key} must be a whole number from 0 to 100000")
    for key, value in settings["features"].items():
        if not isinstance(value, bool):
            raise ValueError(f"features.{key} must be true or false")
    grant = settings["student_model_grant"]
    if not isinstance(grant, dict) or not isinstance(grant.get("profile_id", ""), str):
        raise ValueError("student_model_grant.profile_id must be text")
    ids = grant.get("model_ids", [])
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        raise ValueError("student_model_grant.model_ids must be a list of text")


def save_admin_settings(patch: dict[str, Any], *, actor: str) -> dict[str, Any]:
    merged = _merge(load_admin_settings(), patch)
    _validate(merged)
    with transaction() as conn:
        conn.execute(
            "INSERT INTO nt_settings(key, value, updated_at, updated_by) VALUES ('admin', ?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
            "updated_at = excluded.updated_at, updated_by = excluded.updated_by",
            (json.dumps(merged), utc_now(), actor),
        )
    return merged
