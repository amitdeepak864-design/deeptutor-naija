"""Student sign-up, profiles, dashboards and admin account management."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import re
import threading
from typing import Any

from .access import Caller, audit, entitlement, grant_premium, revoke_premium, usage_status
from .cbt import EXAMS, history, performance
from .db import connect, transaction, utc_now
from .payments import EMAIL_RE, list_payments
from .settings import load_admin_settings, premium_price_kobo

_SIGNUP_LOCK = threading.Lock()
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{3,40}$")
PHONE_RE = re.compile(r"^\+?[0-9 ]{7,16}$")
EXAM_CATEGORIES = ("JAMB", "WAEC", "NECO", "POST_UTME", "OTHER")


class StudentError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _clean_profile(payload: dict[str, Any], *, partial: bool) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "full_name" in payload or not partial:
        name = str(payload.get("full_name") or "").strip()
        if not partial and len(name) < 2:
            raise StudentError("Enter your full name.")
        out["full_name"] = name[:120]
    if "email" in payload:
        email = str(payload.get("email") or "").strip().lower()
        if email and not EMAIL_RE.match(email):
            raise StudentError("Enter a valid email address.")
        out["email"] = email
    if "phone" in payload:
        phone = str(payload.get("phone") or "").strip()
        if phone and not PHONE_RE.match(phone):
            raise StudentError("Enter a valid phone number.")
        out["phone"] = phone
    if "exam_category" in payload:
        exam = str(payload.get("exam_category") or "JAMB").upper()
        if exam not in EXAM_CATEGORIES:
            raise StudentError("Exam must be JAMB, WAEC, NECO, POST_UTME or OTHER.")
        out["exam_category"] = exam
    if "subjects" in payload:
        subjects = payload.get("subjects") or []
        if not isinstance(subjects, list) or len(subjects) > 12:
            raise StudentError("Choose up to 12 subjects.")
        out["subjects"] = json.dumps([str(s).strip()[:60] for s in subjects if str(s).strip()])
    if "exam_date" in payload:
        exam_date = str(payload.get("exam_date") or "")
        if exam_date:
            try:
                datetime.strptime(exam_date, "%Y-%m-%d")
            except ValueError as exc:
                raise StudentError("Exam date must look like 2027-04-20.") from exc
        out["exam_date"] = exam_date
    for key, limit in (("target_course", 120), ("guardian_name", 120)):
        if key in payload:
            out[key] = str(payload.get(key) or "").strip()[:limit]
    if "guardian_email" in payload:
        g = str(payload.get("guardian_email") or "").strip().lower()
        if g and not EMAIL_RE.match(g):
            raise StudentError("Enter a valid parent/guardian email.")
        out["guardian_email"] = g
    if "guardian_phone" in payload:
        g = str(payload.get("guardian_phone") or "").strip()
        if g and not PHONE_RE.match(g):
            raise StudentError("Enter a valid parent/guardian phone number.")
        out["guardian_phone"] = g
    return out


def default_student_model() -> tuple[str, list[str]] | None:
    """Which AI model students may use: the admin's explicit choice, else the active model.

    With no explicit choice in /naija/admin, students get the model the admin set
    up and selected in Settings (e.g. through Quick setup), so a new server needs
    no ids typed by hand. Account-bound profiles (personal sign-ins) are never shared.
    """
    cfg = load_admin_settings()["student_model_grant"]
    if cfg.get("profile_id") and cfg.get("model_ids"):
        return str(cfg["profile_id"]), [str(m) for m in cfg["model_ids"]]
    from deeptutor.multi_user.model_access import admin_catalog, is_owner_bound

    llm = (admin_catalog().get("services") or {}).get("llm") or {}
    usable = [
        p
        for p in llm.get("profiles") or []
        if isinstance(p, dict)
        and p.get("id")
        and p.get("models")
        and not p.get("provider_only")
        and not is_owner_bound(p)
    ]
    profile = next((p for p in usable if p["id"] == llm.get("active_profile_id")), None)
    profile = profile or (usable[0] if usable else None)
    if profile is None:
        return None
    models = [m for m in profile["models"] if isinstance(m, dict) and m.get("id")]
    model = next((m for m in models if m["id"] == llm.get("active_model_id")), None)
    model = model or (models[0] if models else None)
    if model is None:
        return None
    return str(profile["id"]), [str(model["id"])]


def ensure_student_model_grant(user_id: str) -> bool:
    """Give a student with no AI model the default one. Returns True if a grant was written."""
    from deeptutor.multi_user.grants import load_grant, save_grant
    from deeptutor.multi_user.identity import load_users

    record = next((r for r in load_users().values() if str(r.get("id")) == user_id), None)
    if not record or record.get("role") != "student":
        return False
    grant = load_grant(user_id)
    if (grant.get("models") or {}).get("llm"):
        return False  # already has a model (set at signup or by an admin): leave it alone
    choice = default_student_model()
    if choice is None:
        return False
    profile_id, model_ids = choice
    grant["models"] = {"llm": [{"profile_id": profile_id, "model_ids": model_ids}]}
    grant["mcp_tools"] = []
    grant["cli_apps"] = []
    grant["exec_enabled"] = False
    save_grant(user_id, grant)
    return True


def signup(payload: dict[str, Any], *, network: str, device: str) -> dict[str, Any]:
    """Create a demo student account. The caller logs in via /api/auth/login."""
    from deeptutor.multi_user.identity import load_users
    from deeptutor.services.auth import AUTH_ENABLED, POCKETBASE_ENABLED, add_user, is_first_user

    if not AUTH_ENABLED or POCKETBASE_ENABLED:
        raise StudentError(
            "Student accounts need DeepTutor's built-in multi-user mode (auth enabled).", 503
        )
    if is_first_user():
        # The first account would become admin; that must be created deliberately.
        raise StudentError(
            "This server is not set up yet. The administrator must create the first account.", 503
        )
    settings = load_admin_settings()
    if not settings["signup"]["open"]:
        raise StudentError("New sign-ups are closed at the moment.", 403)
    username = str(payload.get("username") or "").strip()
    password = str(payload.get("password") or "")
    if not USERNAME_RE.match(username):
        raise StudentError("Username: 3–40 letters, numbers, dots, dashes or underscores.")
    if (
        len(password) < 8
        or password.lower() == username.lower()
        or password.isdigit()
        and len(set(password)) < 3
    ):
        raise StudentError("Choose a stronger password (at least 8 characters, not your username).")
    if not payload.get("accept_terms"):
        raise StudentError("Please accept the Terms of Service and Privacy Policy.")
    profile = _clean_profile(
        {**payload, "exam_category": payload.get("exam_category") or "JAMB"}, partial=False
    )
    under_16 = bool(payload.get("under_16"))
    if under_16 and not (
        payload.get("guardian_name")
        and (payload.get("guardian_email") or payload.get("guardian_phone"))
    ):
        raise StudentError("Students under 16 need a parent or guardian's name and email or phone.")

    since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
    with connect() as conn:
        if (
            network
            and conn.execute(
                "SELECT COUNT(*) AS n FROM nt_signups WHERE network = ? AND created_at >= ?",
                (network, since),
            ).fetchone()["n"]
            >= settings["signup"]["max_per_network_per_day"]
        ):
            raise StudentError(
                "Too many accounts were created from this network today. Try again tomorrow.", 429
            )
        if (
            device
            and conn.execute(
                "SELECT COUNT(*) AS n FROM nt_signups WHERE device = ? AND created_at >= ?",
                (device, since),
            ).fetchone()["n"]
            >= settings["signup"]["max_per_device_per_day"]
        ):
            raise StudentError(
                "Too many accounts were created on this device today. Try again tomorrow.", 429
            )
        if (
            profile.get("email")
            and conn.execute(
                "SELECT 1 FROM nt_profiles WHERE email = ?", (profile["email"],)
            ).fetchone()
        ):
            raise StudentError("An account with this email already exists. Log in instead.", 409)

    with _SIGNUP_LOCK:
        if username in load_users() or username.lower() in {u.lower() for u in load_users()}:
            raise StudentError("That username is taken. Try another.", 409)
        add_user(username, password, role="student", preset="standard")
        record = load_users().get(username) or {}
    user_id = str(record.get("id") or "")
    if not user_id or record.get("role") != "student":
        raise StudentError("Account could not be created.", 500)

    model_ready = ensure_student_model_grant(user_id)

    now = utc_now()
    with transaction() as conn:
        conn.execute(
            "INSERT INTO nt_profiles(user_id, username, full_name, email, phone, exam_category, subjects, exam_date, "
            "target_course, guardian_name, guardian_email, guardian_phone, signup_network, signup_device, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_id,
                username,
                profile.get("full_name", ""),
                profile.get("email", ""),
                profile.get("phone", ""),
                profile.get("exam_category", "JAMB"),
                profile.get("subjects", "[]"),
                profile.get("exam_date", ""),
                profile.get("target_course", ""),
                profile.get("guardian_name", ""),
                profile.get("guardian_email", ""),
                profile.get("guardian_phone", ""),
                network,
                device,
                now,
                now,
            ),
        )
        conn.execute(
            "INSERT INTO nt_signups(network, device, user_id, created_at) VALUES (?, ?, ?, ?)",
            (network, device, user_id, now),
        )
        conn.execute(
            "INSERT INTO nt_activity(user_id, kind, summary, created_at) VALUES (?, 'signup', ?, ?)",
            (user_id, "Joined NaijaTutor AI (free demo)", now),
        )
    return {
        "ok": True,
        "user_id": user_id,
        "username": username,
        "plan": "demo",
        "model_ready": model_ready,
    }


def ensure_profile(caller: Caller) -> dict[str, Any]:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM nt_profiles WHERE user_id = ?", (caller.user_id,)
        ).fetchone()
    if row is None:
        now = utc_now()
        with transaction() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO nt_profiles(user_id, username, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (caller.user_id, caller.username, now, now),
            )
        with connect() as conn:
            row = conn.execute(
                "SELECT * FROM nt_profiles WHERE user_id = ?", (caller.user_id,)
            ).fetchone()
    data = dict(row)
    data["subjects"] = json.loads(data.get("subjects") or "[]")
    data.pop("signup_network", None)
    data.pop("signup_device", None)
    return data


def update_profile(caller: Caller, payload: dict[str, Any]) -> dict[str, Any]:
    ensure_profile(caller)
    clean = _clean_profile(payload, partial=True)
    if not clean:
        return ensure_profile(caller)
    if clean.get("email"):
        with connect() as conn:
            if conn.execute(
                "SELECT 1 FROM nt_profiles WHERE email = ? AND user_id <> ?",
                (clean["email"], caller.user_id),
            ).fetchone():
                raise StudentError("Another account already uses this email.", 409)
    with transaction() as conn:
        conn.execute(
            f"UPDATE nt_profiles SET {', '.join(f'{k} = ?' for k in clean)}, updated_at = ? WHERE user_id = ?",
            (*clean.values(), utc_now(), caller.user_id),
        )
    return ensure_profile(caller)


def _countdown(exam_date: str) -> int | None:
    if not exam_date:
        return None
    try:
        delta = (
            datetime.strptime(exam_date, "%Y-%m-%d").date()
            - datetime.now(timezone(timedelta(hours=1))).date()
        )
    except ValueError:
        return None
    return delta.days


def dashboard(caller: Caller) -> dict[str, Any]:
    profile = ensure_profile(caller)
    status = usage_status(caller)
    ent = entitlement(caller.user_id)
    with connect() as conn:
        activity = [
            dict(r)
            for r in conn.execute(
                "SELECT kind, summary, created_at FROM nt_activity WHERE user_id = ? ORDER BY id DESC LIMIT 15",
                (caller.user_id,),
            )
        ]
        lessons_viewed = conn.execute(
            "SELECT COUNT(*) AS n FROM nt_lesson_views WHERE user_id = ?", (caller.user_id,)
        ).fetchone()["n"]
        saved = conn.execute(
            "SELECT COUNT(*) AS n FROM nt_saved_questions WHERE user_id = ?", (caller.user_id,)
        ).fetchone()["n"]
        stats = conn.execute(
            "SELECT COUNT(*) AS attempts, COALESCE(SUM(total), 0) AS questions, COALESCE(SUM(correct), 0) AS correct, "
            "COALESCE(MAX(score_percent), 0) AS best FROM nt_cbt_attempts WHERE user_id = ? AND status = 'submitted'",
            (caller.user_id,),
        ).fetchone()
    perf = performance(caller.user_id)
    return {
        "profile": profile,
        "plan": status["plan"],
        "premium": {
            "active": status["plan"] in {"premium", "admin"},
            "since": ent["granted_at"] if ent and ent["status"] == "active" else None,
            "source": ent["source"] if ent else None,
            "price_kobo": premium_price_kobo(),
        },
        "usage": status,
        "exam_countdown_days": _countdown(profile.get("exam_date") or ""),
        "cbt": {
            "attempts": stats["attempts"],
            "questions": stats["questions"],
            "correct": stats["correct"],
            "accuracy": round(100 * stats["correct"] / stats["questions"], 1)
            if stats["questions"]
            else 0,
            "best_percent": stats["best"],
            "recent": history(caller, 8),
        },
        "performance": perf,
        "lessons_viewed": lessons_viewed,
        "saved_questions": saved,
        "recent_activity": activity,
        "payments": list_payments(caller.user_id),
    }


def study_plan(caller: Caller) -> dict[str, Any]:
    """Weekly plan weighted towards weak subjects, using the shipped exam_tools timetable."""
    import importlib.util
    import sys

    from deeptutor.services.skill.service import BUILTIN_SKILLS_ROOT

    profile = ensure_profile(caller)
    perf = performance(caller.user_id)
    subjects = (
        profile["subjects"]
        or [s["subject"] for s in perf["subjects"]]
        or ["English Language", "Mathematics"]
    )
    accuracy = {s["subject"]: s["accuracy"] for s in perf["subjects"]}
    confidence = {
        s: (
            1
            if accuracy.get(s, 50) < 40
            else 2
            if accuracy.get(s, 50) < 55
            else 3
            if accuracy.get(s, 50) < 70
            else 4
            if accuracy.get(s, 50) < 85
            else 5
        )
        for s in subjects
    }
    exam_date = profile.get("exam_date") or ""
    script = BUILTIN_SKILLS_ROOT / "naija-exam-practice" / "scripts" / "exam_tools.py"
    spec = importlib.util.spec_from_file_location("naija_exam_tools_runtime", script)
    tools = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    sys.modules[spec.name] = tools  # type: ignore[union-attr]
    spec.loader.exec_module(tools)  # type: ignore[union-attr]
    today = datetime.now(timezone(timedelta(hours=1))).date()
    target = (
        datetime.strptime(exam_date, "%Y-%m-%d").date()
        if exam_date
        else today + timedelta(weeks=12)
    )
    if target <= today:
        target = today + timedelta(weeks=4)
    plan = tools.timetable(exam_date=target, hours_per_day=3, subjects=confidence, today=today)
    plan["weeks_shown"] = min(len(plan["plan"]), 12)
    plan["plan"] = plan["plan"][:12]
    plan["weak_topics"] = perf["weak_topics"][:6]
    plan["exam_date"] = target.isoformat()
    plan["exam_date_is_estimate"] = not bool(exam_date)
    return plan


# ── admin ─────────────────────────────────────────────────────────────────


def admin_overview() -> dict[str, Any]:
    from deeptutor.multi_user.identity import load_users

    users = load_users()
    students = {r.get("id"): name for name, r in users.items() if r.get("role") != "admin"}
    with connect() as conn:
        premium = conn.execute(
            "SELECT COUNT(*) AS n FROM nt_entitlements WHERE status = 'active'"
        ).fetchone()["n"]
        pay = conn.execute(
            "SELECT status, COUNT(*) AS n, COALESCE(SUM(amount_kobo), 0) AS kobo FROM nt_payments GROUP BY status"
        ).fetchall()
        signups_7d = conn.execute(
            "SELECT COUNT(*) AS n FROM nt_signups WHERE created_at >= ?",
            ((datetime.now(timezone.utc) - timedelta(days=7)).isoformat(timespec="seconds"),),
        ).fetchone()["n"]
        ai_today = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS n FROM nt_usage WHERE subject_kind = 'user' AND kind = 'ai_question' AND day = ?",
            (_today(),),
        ).fetchone()["n"]
        cbt_today = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS n FROM nt_usage WHERE subject_kind = 'user' AND kind = 'cbt_question' AND day = ?",
            (_today(),),
        ).fetchone()["n"]
        attempts = conn.execute("SELECT COUNT(*) AS n FROM nt_cbt_attempts").fetchone()["n"]
        questions = conn.execute(
            "SELECT COUNT(*) AS n FROM nt_questions WHERE status = 'published'"
        ).fetchone()["n"]
        revenue_by_day = [
            dict(r)
            for r in conn.execute(
                "SELECT substr(verified_at, 1, 10) AS day, COUNT(*) AS payments, SUM(amount_kobo) AS kobo "
                "FROM nt_payments WHERE status = 'success' GROUP BY day ORDER BY day DESC LIMIT 30"
            )
        ]
    by_status = {r["status"]: {"count": r["n"], "kobo": r["kobo"]} for r in pay}
    return {
        "students_total": len(students),
        "premium_students": premium,
        "demo_students": max(len(students) - premium, 0),
        "signups_last_7_days": signups_7d,
        "payments": by_status,
        "revenue_kobo": by_status.get("success", {}).get("kobo", 0),
        "ai_questions_today": ai_today,
        "cbt_questions_today": cbt_today,
        "cbt_attempts_total": attempts,
        "published_questions": questions,
        "revenue_by_day": revenue_by_day,
    }


def _today() -> str:
    from .access import today

    return today()


def admin_students(
    query: str = "", plan: str = "", page: int = 1, page_size: int = 50
) -> dict[str, Any]:
    from deeptutor.multi_user.identity import load_users

    users = load_users()
    with connect() as conn:
        profiles = {r["user_id"]: dict(r) for r in conn.execute("SELECT * FROM nt_profiles")}
        ents = {r["user_id"]: dict(r) for r in conn.execute("SELECT * FROM nt_entitlements")}
        ai_today = {
            r["subject_id"]: r["count"]
            for r in conn.execute(
                "SELECT subject_id, count FROM nt_usage WHERE subject_kind='user' AND kind='ai_question' AND day=?",
                (_today(),),
            )
        }
    rows = []
    q = query.strip().lower()
    for username, rec in users.items():
        if rec.get("role") == "admin":
            continue
        uid = rec.get("id", "")
        prof = profiles.get(uid, {})
        ent = ents.get(uid)
        is_premium = bool(ent and ent["status"] == "active")
        if plan == "premium" and not is_premium or plan == "demo" and is_premium:
            continue
        hay = " ".join(
            [username, prof.get("full_name", ""), prof.get("email", ""), prof.get("phone", "")]
        ).lower()
        if q and q not in hay:
            continue
        rows.append(
            {
                "user_id": uid,
                "username": username,
                "role": rec.get("role"),
                "disabled": bool(rec.get("disabled")),
                "full_name": prof.get("full_name", ""),
                "email": prof.get("email", ""),
                "phone": prof.get("phone", ""),
                "exam_category": prof.get("exam_category", ""),
                "created_at": rec.get("created_at", ""),
                "plan": "premium" if is_premium else "demo",
                "premium_source": ent["source"] if ent else None,
                "premium_status": ent["status"] if ent else None,
                "ai_questions_today": ai_today.get(uid, 0),
            }
        )
    rows.sort(key=lambda r: r["created_at"], reverse=True)
    page_size = max(1, min(page_size, 200))
    start = (max(page, 1) - 1) * page_size
    return {"total": len(rows), "page": page, "items": rows[start : start + page_size]}


def admin_student_detail(user_id: str) -> dict[str, Any]:
    from deeptutor.multi_user.identity import get_user_by_id

    found = get_user_by_id(user_id)
    if not found:
        raise StudentError("Student not found.", 404)
    username, rec = found
    caller = Caller(user_id=user_id, username=username, is_admin=rec.get("role") == "admin")
    with connect() as conn:
        audit_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM nt_audit WHERE target_user_id = ? ORDER BY id DESC LIMIT 50",
                (user_id,),
            )
        ]
    return {
        "user": {
            "user_id": user_id,
            "username": username,
            "role": rec.get("role"),
            "created_at": rec.get("created_at"),
        },
        "profile": ensure_profile(caller),
        "entitlement": entitlement(user_id),
        "usage": usage_status(caller),
        "payments": list_payments(user_id),
        "cbt": history(caller, 20),
        "performance": performance(user_id),
        "audit": audit_rows,
    }


def admin_set_premium(actor: Caller, user_id: str, *, active: bool, reason: str) -> dict[str, Any]:
    from deeptutor.multi_user.identity import get_user_by_id

    reason = reason.strip()
    if len(reason) < 5:
        raise StudentError("Give a reason (at least 5 characters); it is kept in the audit trail.")
    found = get_user_by_id(user_id)
    if not found:
        raise StudentError("Student not found.", 404)
    with transaction() as conn:
        changed = (
            grant_premium(conn, user_id, source="admin")
            if active
            else revoke_premium(conn, user_id)
        )
        audit(
            conn,
            actor_id=actor.user_id,
            actor_name=actor.username,
            action="premium.granted_manually" if active else "premium.revoked",
            target_user_id=user_id,
            reason=reason,
            details={"changed": changed},
        )
    return {"user_id": user_id, "premium": active, "changed": changed}


def admin_payments(
    status: str = "", query: str = "", page: int = 1, page_size: int = 50
) -> dict[str, Any]:
    clauses, params = ["1=1"], []
    if status:
        clauses.append("p.status = ?")
        params.append(status)
    if query:
        clauses.append("(p.reference LIKE ? OR p.payer_email LIKE ? OR pr.username LIKE ?)")
        params += [f"%{query}%"] * 3
    where = " AND ".join(clauses)
    page_size = max(1, min(page_size, 200))
    with connect() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS n FROM nt_payments p LEFT JOIN nt_profiles pr ON pr.user_id = p.user_id WHERE {where}",
            params,
        ).fetchone()["n"]
        rows = conn.execute(
            f"SELECT p.*, pr.username, pr.full_name FROM nt_payments p LEFT JOIN nt_profiles pr ON pr.user_id = p.user_id "
            f"WHERE {where} ORDER BY p.id DESC LIMIT ? OFFSET ?",
            [*params, page_size, (max(page, 1) - 1) * page_size],
        ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        d.pop("access_code", None)
        d.pop("authorization_url", None)
        items.append(d)
    return {"total": total, "page": page, "items": items}


def admin_audit(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        return [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM nt_audit ORDER BY id DESC LIMIT ?", (min(limit, 1000),)
            )
        ]


def admin_ai_usage(days: int = 14) -> dict[str, Any]:
    since = (datetime.now(timezone(timedelta(hours=1))).date() - timedelta(days=days)).isoformat()
    with connect() as conn:
        by_day = [
            dict(r)
            for r in conn.execute(
                "SELECT day, kind, SUM(count) AS total FROM nt_usage WHERE subject_kind = 'user' AND day >= ? "
                "GROUP BY day, kind ORDER BY day",
                (since,),
            )
        ]
        top = [
            dict(r)
            for r in conn.execute(
                "SELECT u.subject_id AS user_id, pr.username, SUM(u.count) AS total FROM nt_usage u "
                "LEFT JOIN nt_profiles pr ON pr.user_id = u.subject_id WHERE u.subject_kind = 'user' "
                "AND u.kind = 'ai_question' AND u.day >= ? GROUP BY u.subject_id ORDER BY total DESC LIMIT 20",
                (since,),
            )
        ]
    return {"since": since, "by_day": by_day, "top_users": top}


def exam_names() -> dict[str, str]:
    return dict(EXAMS)
