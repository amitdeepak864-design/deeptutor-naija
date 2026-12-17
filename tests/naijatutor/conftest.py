"""Fixtures for NaijaTutor AI: isolated auth store, isolated SQLite DB, fake Paystack."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

import httpx
import pytest

from tests.multi_user.conftest import mu_isolated_root, seed_user  # noqa: F401  (re-exported fixtures)

SECRET = "sk_test_fixture_secret"


class FakePaystack:
    """In-memory stand-in for api.paystack.co (initialize + verify)."""

    def __init__(self) -> None:
        self.transactions: dict[str, dict[str, Any]] = {}
        self.verify_calls = 0
        self.fail_initialize = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == f"Bearer {SECRET}"
        if request.url.path == "/transaction/initialize":
            if self.fail_initialize:
                return httpx.Response(500, json={"status": False, "message": "boom"})
            body = json.loads(request.content)
            ref = body["reference"]
            self.transactions[ref] = {
                "status": "abandoned",
                "reference": ref,
                "amount": body["amount"],
                "currency": body.get("currency", "NGN"),
                "metadata": body.get("metadata") or {},
                "customer": {"email": body["email"]},
                "channel": "card",
                "gateway_response": "",
                "paid_at": None,
                "id": len(self.transactions) + 1,
            }
            return httpx.Response(
                200,
                json={
                    "status": True,
                    "data": {
                        "authorization_url": f"https://checkout.paystack.com/{ref}",
                        "access_code": "ac_" + ref,
                        "reference": ref,
                    },
                },
            )
        if request.url.path.startswith("/transaction/verify/"):
            self.verify_calls += 1
            ref = request.url.path.rsplit("/", 1)[-1]
            tx = self.transactions.get(ref)
            if tx is None:
                return httpx.Response(
                    404, json={"status": False, "message": "Transaction reference not found"}
                )
            return httpx.Response(200, json={"status": True, "data": tx})
        return httpx.Response(404, json={"status": False})

    def pay(self, ref: str, **overrides: Any) -> None:
        self.transactions[ref].update(
            {
                "status": "success",
                "paid_at": "2026-12-17T10:00:00.000Z",
                "gateway_response": "Successful",
                **overrides,
            }
        )


def sign(body: bytes) -> str:
    return hmac.new(SECRET.encode(), body, hashlib.sha512).hexdigest()


@pytest.fixture
def nt_env(mu_isolated_root, seed_user, monkeypatch, tmp_path):  # noqa: F811
    import deeptutor.api.routers.auth as auth_router
    from deeptutor.naijatutor import paystack
    from deeptutor.services import auth as auth_service

    monkeypatch.setenv("NAIJATUTOR_DB_PATH", str(tmp_path / "nt" / "naijatutor.db"))
    monkeypatch.setenv("NAIJATUTOR_ENABLED", "true")
    monkeypatch.setenv("PAYSTACK_SECRET_KEY", SECRET)
    monkeypatch.setenv("PAYSTACK_BASE_URL", "https://api.paystack.co")
    monkeypatch.setenv("NAIJATUTOR_PUBLIC_URL", "https://naija.example.test")
    monkeypatch.setenv("NAIJATUTOR_HASH_SALT", "test-salt")
    monkeypatch.setattr(auth_service, "AUTH_ENABLED", True)
    monkeypatch.setattr(auth_service, "POCKETBASE_ENABLED", False)
    monkeypatch.setattr(auth_router, "AUTH_ENABLED", True)
    monkeypatch.setattr(auth_router, "POCKETBASE_ENABLED", False)

    fake = FakePaystack()
    monkeypatch.setattr(paystack, "_transport", httpx.MockTransport(fake.handler))

    admin = seed_user("root", role="admin")
    tokens: dict[str, Any] = {
        "admin-token": auth_service.TokenPayload(username="root", role="admin", user_id=admin["id"])
    }
    monkeypatch.setattr(auth_router, "decode_token", lambda token: tokens.get(token))

    # Fresh in-process rate limiters for each test.
    from deeptutor.api.routers import naijatutor as router

    for name in ("_signup_limiter", "_checkout_limiter", "_verify_limiter", "_cbt_save_limiter"):
        limiter = getattr(router, name)
        monkeypatch.setattr(router, name, router._RateLimiter(limiter.limit, limiter.window))

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(router.public_router, prefix="/api/naijatutor/public")
    app.include_router(
        router.admin_router,
        prefix="/api/naijatutor/admin",
        dependencies=[__import__("fastapi").Depends(auth_router.require_admin)],
    )
    app.include_router(
        router.student_router,
        prefix="/api/naijatutor",
        dependencies=[__import__("fastapi").Depends(auth_router.require_auth)],
    )
    client = TestClient(app)

    class Env:
        pass

    env = Env()
    env.client = client
    env.fake = fake
    env.tokens = tokens
    env.admin_headers = {"Authorization": "Bearer admin-token"}

    def make_student(
        username: str = "ada", device: str = "dev-ada-0001", **extra: Any
    ) -> dict[str, str]:
        body = {
            "username": username,
            "password": "Str0ng-pass!",
            "full_name": "Ada Obi",
            "exam_category": "JAMB",
            "subjects": ["English Language", "Mathematics"],
            "accept_terms": True,
            **extra,
        }
        resp = client.post(
            "/api/naijatutor/public/signup", json=body, headers={"X-NaijaTutor-Device": device}
        )
        assert resp.status_code == 201, resp.text
        uid = resp.json()["user_id"]
        tokens[f"tok-{username}"] = auth_service.TokenPayload(
            username=username, role="student", user_id=uid
        )
        return {"Authorization": f"Bearer tok-{username}", "X-NaijaTutor-Device": device}

    env.make_student = make_student
    env.sign = sign
    return env
