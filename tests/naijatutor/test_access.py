"""Sign-up, demo quotas, anti-bypass caps, admin RBAC and manual premium."""

from __future__ import annotations

import pytest


def test_signup_creates_student_not_admin(nt_env):
    h = nt_env.make_student()
    me = nt_env.client.get("/api/naijatutor/me", headers=h).json()
    assert me["is_admin"] is False and me["plan"] == "demo"
    from deeptutor.multi_user.identity import load_users

    assert load_users()["ada"]["role"] == "student"


def test_signup_validation(nt_env):
    c = nt_env.client
    base = {
        "username": "kemi",
        "password": "Str0ng-pass!",
        "full_name": "Kemi A",
        "accept_terms": True,
    }
    assert (
        c.post("/api/naijatutor/public/signup", json={**base, "accept_terms": False}).status_code
        == 400
    )
    assert c.post(
        "/api/naijatutor/public/signup", json={**base, "password": "12121212"}
    ).status_code in (400, 422)
    r = c.post("/api/naijatutor/public/signup", json={**base, "under_16": True})
    assert r.status_code == 400 and "guardian" in r.json()["detail"]
    assert (
        c.post("/api/naijatutor/public/signup", json={**base, "username": "root"}).status_code
        == 409
    )
    assert (
        c.post("/api/naijatutor/public/signup", json={**base, "username": "ROOT"}).status_code
        == 409
    )


def test_signup_device_limit_blocks_account_farming(nt_env):
    nt_env.make_student("sss1", device="same-phone-123")
    nt_env.make_student("sss2", device="same-phone-123")
    body = {
        "username": "sss3",
        "password": "Str0ng-pass!",
        "full_name": "S Three",
        "accept_terms": True,
    }
    r = nt_env.client.post(
        "/api/naijatutor/public/signup",
        json=body,
        headers={"X-NaijaTutor-Device": "same-phone-123"},
    )
    assert r.status_code == 429


def test_demo_ai_quota_and_device_cap(nt_env):
    from deeptutor.naijatutor.access import Caller, QuotaExceeded, consume, device_fingerprint

    h = nt_env.make_student()
    me = nt_env.client.get("/api/naijatutor/me", headers=h).json()
    caller = Caller(user_id=me["user_id"], username="ada", device=device_fingerprint("phone-1"))
    for _ in range(10):
        consume(caller, "ai_question")
    with pytest.raises(QuotaExceeded) as exc:
        consume(caller, "ai_question")
    assert exc.value.upgrade is True and "₦1,500" in str(exc.value)
    usage = nt_env.client.get("/api/naijatutor/me", headers=h).json()["usage"]["usage"][
        "ai_question"
    ]
    assert usage["remaining_today"] == 0 and usage["daily_limit"] == 10

    # A fresh account on the same phone shares the device cap (15/day).
    h2 = nt_env.make_student("bola", device="dev-bola-0002")
    me2 = nt_env.client.get("/api/naijatutor/me", headers=h2).json()
    other = Caller(user_id=me2["user_id"], username="bola", device=device_fingerprint("phone-1"))
    for _ in range(5):
        consume(other, "ai_question")
    with pytest.raises(QuotaExceeded) as exc2:
        consume(other, "ai_question")
    assert "device" in str(exc2.value)


def test_premium_has_fair_use_without_device_caps(nt_env):
    from deeptutor.naijatutor.access import Caller, consume, device_fingerprint

    h = nt_env.make_student()
    uid = nt_env.client.get("/api/naijatutor/me", headers=h).json()["user_id"]
    assert (
        nt_env.client.post(
            f"/api/naijatutor/admin/students/{uid}/premium",
            json={"active": True, "reason": "Scholarship winner"},
            headers=nt_env.admin_headers,
        ).status_code
        == 200
    )
    caller = Caller(user_id=uid, username="ada", device=device_fingerprint("phone-1"))
    for _ in range(40):
        consume(caller, "ai_question")
    assert nt_env.client.get("/api/naijatutor/me", headers=h).json()["plan"] == "premium"


def test_students_cannot_reach_admin_routes(nt_env):
    h = nt_env.make_student()
    for method, path in [
        ("get", "/api/naijatutor/admin/overview"),
        ("get", "/api/naijatutor/admin/students"),
        ("get", "/api/naijatutor/admin/payments"),
        ("get", "/api/naijatutor/admin/settings"),
        ("put", "/api/naijatutor/admin/settings"),
        ("get", "/api/naijatutor/admin/audit"),
    ]:
        resp = getattr(nt_env.client, method)(
            path, headers=h, **({"json": {}} if method == "put" else {})
        )
        assert resp.status_code == 403, (path, resp.status_code)
    me = nt_env.client.get("/api/naijatutor/me", headers=h).json()
    r = nt_env.client.post(
        f"/api/naijatutor/admin/students/{me['user_id']}/premium",
        json={"active": True, "reason": "self grant attempt"},
        headers=h,
    )
    assert r.status_code == 403
    assert nt_env.client.get("/api/naijatutor/me", headers=h).json()["plan"] == "demo"
    assert nt_env.client.get("/api/naijatutor/me").status_code == 401


def test_admin_grant_and_revoke_are_audited(nt_env):
    h = nt_env.make_student()
    uid = nt_env.client.get("/api/naijatutor/me", headers=h).json()["user_id"]
    a = nt_env.admin_headers
    assert (
        nt_env.client.post(
            f"/api/naijatutor/admin/students/{uid}/premium",
            json={"active": True, "reason": "no"},
            headers=a,
        ).status_code
        == 422
    )
    nt_env.client.post(
        f"/api/naijatutor/admin/students/{uid}/premium",
        json={"active": True, "reason": "Paid cash at school office"},
        headers=a,
    )
    nt_env.client.post(
        f"/api/naijatutor/admin/students/{uid}/premium",
        json={"active": False, "reason": "Chargeback reported"},
        headers=a,
    )
    assert nt_env.client.get("/api/naijatutor/me", headers=h).json()["plan"] == "demo"
    actions = [
        x["action"] for x in nt_env.client.get("/api/naijatutor/admin/audit", headers=a).json()
    ]
    assert "premium.granted_manually" in actions and "premium.revoked" in actions


def test_admin_settings_change_demo_limits(nt_env):
    a = nt_env.admin_headers
    r = nt_env.client.put(
        "/api/naijatutor/admin/settings", json={"demo": {"ai_questions_per_day": 3}}, headers=a
    )
    assert r.status_code == 200, r.text
    h = nt_env.make_student()
    usage = nt_env.client.get("/api/naijatutor/me", headers=h).json()["usage"]["usage"][
        "ai_question"
    ]
    assert usage["daily_limit"] == 3
    bad = nt_env.client.put(
        "/api/naijatutor/admin/settings", json={"demo": {"ai_questions_per_day": -1}}, headers=a
    )
    assert bad.status_code == 400


def test_chat_turn_hook_refuses_when_quota_used(nt_env, monkeypatch):
    from deeptutor.multi_user.context import reset_current_user, set_current_user
    from deeptutor.multi_user.models import CurrentUser, UserScope
    from deeptutor.services.session.turns.request_preparer import _charge_naijatutor_ai_question

    h = nt_env.make_student()
    uid = nt_env.client.get("/api/naijatutor/me", headers=h).json()["user_id"]
    nt_env.client.put(
        "/api/naijatutor/admin/settings",
        json={"demo": {"ai_questions_per_day": 2}},
        headers=nt_env.admin_headers,
    )
    token = set_current_user(
        CurrentUser(
            id=uid,
            username="ada",
            role="student",
            scope=UserScope(kind="user", user_id=uid, root=__import__("pathlib").Path("/tmp/x")),
        )
    )
    try:
        _charge_naijatutor_ai_question()
        _charge_naijatutor_ai_question()
        with pytest.raises(RuntimeError, match="Upgrade to Premium"):
            _charge_naijatutor_ai_question()
    finally:
        reset_current_user(token)
    usage = nt_env.client.get("/api/naijatutor/me", headers=h).json()["usage"]["usage"][
        "ai_question"
    ]
    assert usage["used_today"] == 2


def test_client_ip_header_only_trusted_from_frontend_proxy():
    from types import SimpleNamespace

    from deeptutor.naijatutor.clientinfo import client_ip

    trusted = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"), headers={"x-naijatutor-client-ip": "102.89.1.7"}
    )
    spoofed = SimpleNamespace(
        client=SimpleNamespace(host="41.58.3.3"), headers={"x-naijatutor-client-ip": "1.1.1.1"}
    )
    proxies = frozenset({"127.0.0.1"})
    assert client_ip(trusted, proxies) == "102.89.1.7"
    assert client_ip(spoofed, proxies) == "41.58.3.3"


def _catalog(active_profile="p-gemini", active_model="m-flash"):
    return {
        "services": {
            "llm": {
                "active_profile_id": active_profile,
                "active_model_id": active_model,
                "profiles": [
                    {"id": "p-codex", "owner_bound": True, "models": [{"id": "m-codex"}]},
                    {
                        "id": "p-gemini",
                        "models": [{"id": "m-pro"}, {"id": "m-flash"}],
                    },
                ],
            }
        }
    }


def test_students_get_the_active_ai_model_automatically(nt_env, monkeypatch):
    from deeptutor.multi_user import model_access
    from deeptutor.multi_user.grants import load_grant

    # No model set up yet: the student is created without one.
    monkeypatch.setattr(model_access, "admin_catalog", lambda: {"services": {}})
    h = nt_env.make_student("early", "dev-early-0001")
    uid = nt_env.client.get("/api/naijatutor/me", headers=h).json()["user_id"]
    assert load_grant(uid)["models"]["llm"] == []

    # The admin sets up a model; the student's next visit picks it up.
    monkeypatch.setattr(model_access, "admin_catalog", _catalog)
    nt_env.client.get("/api/naijatutor/me", headers=h)
    grant = load_grant(uid)
    assert grant["models"]["llm"] == [{"profile_id": "p-gemini", "model_ids": ["m-flash"]}]
    assert grant["exec_enabled"] is False

    # New sign-ups get it immediately; an explicit admin choice wins over the default.
    h2 = nt_env.make_student("later", "dev-later-0002")
    uid2 = nt_env.client.get("/api/naijatutor/me", headers=h2).json()["user_id"]
    assert load_grant(uid2)["models"]["llm"][0]["model_ids"] == ["m-flash"]


def test_explicit_student_model_choice_and_account_bound_profiles(nt_env, monkeypatch):
    from deeptutor.multi_user import model_access
    from deeptutor.naijatutor import students
    from deeptutor.naijatutor.settings import save_admin_settings

    # An account-bound profile (a personal sign-in) is never shared with students.
    monkeypatch.setattr(model_access, "admin_catalog", lambda: _catalog("p-codex", "m-codex"))
    assert students.default_student_model() == ("p-gemini", ["m-pro"])

    save_admin_settings(
        {"student_model_grant": {"profile_id": "p-x", "model_ids": ["m-y"]}}, actor="admin"
    )
    assert students.default_student_model() == ("p-x", ["m-y"])
