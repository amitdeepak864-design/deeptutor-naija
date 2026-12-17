"""NaijaTutor AI HTTP API.

Three routers, mounted from the ``server`` module manifest with the matching
DeepTutor auth policy:

* ``public_router``  → ``/api/naijatutor/public``  (no login: sign-up, plans,
  exam calendar, Paystack webhook)
* ``student_router`` → ``/api/naijatutor``         (any logged-in account)
* ``admin_router``   → ``/api/naijatutor/admin``   (admins only)

Business rules live in :mod:`deeptutor.naijatutor`; this module only adapts
HTTP. Clients identify their install with ``X-NaijaTutor-Device`` (random id)
and platform with ``X-NaijaTutor-Platform`` (web/android/ios/windows).
"""

from __future__ import annotations

from collections import defaultdict, deque
import logging
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from deeptutor.api.routers.auth import require_admin, require_auth
from deeptutor.naijatutor import PRODUCT_NAME, clientinfo
from deeptutor.naijatutor import cbt as cbt_service
from deeptutor.naijatutor import content as content_service
from deeptutor.naijatutor import payments as payment_service
from deeptutor.naijatutor import students as student_service
from deeptutor.naijatutor.access import (
    Caller,
    device_fingerprint,
    network_fingerprint,
    usage_status,
)
from deeptutor.naijatutor.paystack import PaystackError
from deeptutor.naijatutor.settings import (
    enabled,
    load_admin_settings,
    payments_configured,
    premium_price_kobo,
    save_admin_settings,
)

logger = logging.getLogger(__name__)

public_router = APIRouter()
student_router = APIRouter()
admin_router = APIRouter()

PURCHASE_BLOCKED_PLATFORMS = {"ios"}


# ── helpers ───────────────────────────────────────────────────────────────


def client_ip(request: Request) -> str:
    from deeptutor.api.routers.auth import TRUSTED_FRONTEND_PROXY_IPS

    return clientinfo.client_ip(request, TRUSTED_FRONTEND_PROXY_IPS)


def platform_of(request: Request) -> str:
    value = request.headers.get("x-naijatutor-platform", "web").strip().lower()
    return value if value in {"web", "android", "ios", "windows"} else "web"


def caller_from(request: Request, payload: Any) -> Caller:
    from deeptutor.multi_user.context import user_from_token_payload

    user = user_from_token_payload(payload)
    return Caller(
        user_id=user.id,
        username=user.username,
        is_admin=user.is_admin,
        device=device_fingerprint(request.headers.get("x-naijatutor-device")),
        network=network_fingerprint(client_ip(request)),
    )


def _fail(exc: Exception) -> HTTPException:
    return HTTPException(status_code=getattr(exc, "status_code", 400), detail=str(exc))


_HANDLED = (
    student_service.StudentError,
    cbt_service.CBTError,
    content_service.ContentError,
    payment_service.PaymentError,
)


class _RateLimiter:
    """Small in-process sliding-window limiter (per key)."""

    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window = window_seconds
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            raise HTTPException(
                status_code=429, detail="Too many requests. Please wait a minute and try again."
            )
        q.append(now)


_signup_limiter = _RateLimiter(10, 3600)
_checkout_limiter = _RateLimiter(10, 600)
_verify_limiter = _RateLimiter(30, 60)
_cbt_save_limiter = _RateLimiter(240, 60)


# ── public ────────────────────────────────────────────────────────────────


class SignupBody(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=20)
    exam_category: str = Field(default="JAMB", max_length=20)
    subjects: list[str] = Field(default_factory=list, max_length=12)
    exam_date: str = Field(default="", max_length=10)
    under_16: bool = False
    guardian_name: str = Field(default="", max_length=120)
    guardian_email: str = Field(default="", max_length=254)
    guardian_phone: str = Field(default="", max_length=20)
    accept_terms: bool = False


@public_router.get("/config")
async def public_config(request: Request) -> dict[str, Any]:
    platform = platform_of(request)
    settings = load_admin_settings()
    return {
        "product": PRODUCT_NAME,
        "enabled": enabled(),
        "premium_price_kobo": premium_price_kobo(),
        "currency": "NGN",
        "payments_configured": payments_configured(),
        "purchase_allowed": platform not in PURCHASE_BLOCKED_PLATFORMS,
        "signup_open": bool(settings["signup"]["open"]),
        "demo": settings["demo"],
        "features": settings["features"],
        "exams": cbt_service.EXAMS,
    }


@public_router.post("/signup", status_code=201)
async def signup(body: SignupBody, request: Request) -> dict[str, Any]:
    ip = client_ip(request)
    _signup_limiter.check(f"ip:{ip}")
    try:
        return student_service.signup(
            body.model_dump(),
            network=network_fingerprint(ip),
            device=device_fingerprint(request.headers.get("x-naijatutor-device")),
        )
    except student_service.StudentError as exc:
        raise _fail(exc) from exc


@public_router.get("/terms")
async def terms() -> dict[str, str]:
    from deeptutor.naijatutor.legal import PRIVACY_MARKDOWN, TERMS_MARKDOWN, TERMS_VERSION

    return {"version": TERMS_VERSION, "terms": TERMS_MARKDOWN, "privacy": PRIVACY_MARKDOWN}


@public_router.get("/exam-calendar")
async def exam_calendar() -> list[dict[str, Any]]:
    return content_service.exam_calendar()


@public_router.post("/paystack/webhook")
async def paystack_webhook(request: Request) -> dict[str, Any]:
    raw = await request.body()
    if len(raw) > 256_000:
        raise HTTPException(status_code=413, detail="Payload too large")
    result = await payment_service.handle_webhook(raw, request.headers.get("x-paystack-signature"))
    if not result.get("accepted"):
        raise HTTPException(status_code=401, detail="Invalid signature")
    return {"ok": True}


# ── student ───────────────────────────────────────────────────────────────


class ProfileBody(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=20)
    exam_category: str | None = Field(default=None, max_length=20)
    subjects: list[str] | None = Field(default=None, max_length=12)
    exam_date: str | None = Field(default=None, max_length=10)
    target_course: str | None = Field(default=None, max_length=120)
    guardian_name: str | None = Field(default=None, max_length=120)
    guardian_email: str | None = Field(default=None, max_length=254)
    guardian_phone: str | None = Field(default=None, max_length=20)


class CheckoutBody(BaseModel):
    email: str = Field(max_length=254)
    paid_by: str = Field(default="student", pattern="^(student|guardian)$")
    guardian_name: str = Field(default="", max_length=120)


class StartCBTBody(BaseModel):
    exam: str = Field(max_length=12)
    subjects: list[str] = Field(min_length=1, max_length=4)
    mode: str = Field(pattern="^(practice|exam)$")
    count: int = Field(ge=1, le=400)
    topic: str = Field(default="", max_length=120)
    year: int | None = Field(default=None, ge=1970, le=2100)
    duration_minutes: int | None = Field(default=None, ge=1, le=300)


class SaveCBTBody(BaseModel):
    answers: dict[str, str | None] | None = None
    flags: list[int] | None = Field(default=None, max_length=400)
    current_index: int | None = Field(default=None, ge=0, le=400)


class SavedBody(BaseModel):
    saved: bool


@student_router.get("/me")
async def me(request: Request, payload=Depends(require_auth)) -> dict[str, Any]:
    caller = caller_from(request, payload)
    if not caller.is_admin:
        try:  # students who joined before the AI model was set up get it now
            student_service.ensure_student_model_grant(caller.user_id)
        except Exception:
            logger.warning("Could not apply the default student model grant", exc_info=True)
    status = usage_status(caller)
    return {
        "user_id": caller.user_id,
        "username": caller.username,
        "is_admin": caller.is_admin,
        "plan": status["plan"],
        "usage": status,
        "purchase_allowed": platform_of(request) not in PURCHASE_BLOCKED_PLATFORMS,
        "profile": student_service.ensure_profile(caller),
    }


@student_router.get("/dashboard")
async def dashboard(request: Request, payload=Depends(require_auth)) -> dict[str, Any]:
    return student_service.dashboard(caller_from(request, payload))


@student_router.put("/profile")
async def update_profile(
    body: ProfileBody, request: Request, payload=Depends(require_auth)
) -> dict[str, Any]:
    try:
        return student_service.update_profile(
            caller_from(request, payload), body.model_dump(exclude_none=True)
        )
    except student_service.StudentError as exc:
        raise _fail(exc) from exc


@student_router.get("/study-plan")
async def study_plan(request: Request, payload=Depends(require_auth)) -> dict[str, Any]:
    return student_service.study_plan(caller_from(request, payload))


@student_router.get("/performance")
async def performance(request: Request, payload=Depends(require_auth)) -> dict[str, Any]:
    return cbt_service.performance(caller_from(request, payload).user_id)


# payments


@student_router.post("/payments/checkout")
async def checkout(
    body: CheckoutBody, request: Request, payload=Depends(require_auth)
) -> dict[str, Any]:
    caller = caller_from(request, payload)
    if platform_of(request) in PURCHASE_BLOCKED_PLATFORMS:
        raise HTTPException(status_code=403, detail="Premium cannot be purchased inside this app.")
    _checkout_limiter.check(caller.user_id)
    try:
        return await payment_service.start_checkout(
            payment_service.CheckoutRequest(
                user_id=caller.user_id,
                username=caller.username,
                email=body.email,
                paid_by=body.paid_by,
                guardian_name=body.guardian_name,
                platform=platform_of(request),
            )
        )
    except payment_service.PaymentError as exc:
        raise _fail(exc) from exc


@student_router.get("/payments/verify/{reference}")
async def verify_payment(
    reference: str, request: Request, payload=Depends(require_auth)
) -> dict[str, Any]:
    caller = caller_from(request, payload)
    _verify_limiter.check(caller.user_id)
    try:
        return await payment_service.verify_and_fulfil(
            reference, expected_user_id=caller.user_id, trigger="client"
        )
    except payment_service.PaymentError as exc:
        raise _fail(exc) from exc
    except PaystackError as exc:
        raise HTTPException(
            status_code=502, detail="Could not confirm with Paystack right now. Try again shortly."
        ) from exc


@student_router.get("/payments")
async def my_payments(request: Request, payload=Depends(require_auth)) -> list[dict[str, Any]]:
    return payment_service.list_payments(caller_from(request, payload).user_id)


@student_router.get("/payments/{reference}/receipt", response_class=HTMLResponse)
async def receipt(reference: str, request: Request, payload=Depends(require_auth)) -> HTMLResponse:
    caller = caller_from(request, payload)
    try:
        html = payment_service.receipt_html(caller.user_id, reference, is_admin=caller.is_admin)
    except payment_service.PaymentError as exc:
        raise _fail(exc) from exc
    return HTMLResponse(
        html,
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'",
        },
    )


# CBT


@student_router.get("/cbt/catalog")
async def cbt_catalog(request: Request, payload=Depends(require_auth)) -> dict[str, Any]:
    return cbt_service.catalog(caller_from(request, payload))


@student_router.post("/cbt/attempts", status_code=201)
async def cbt_start(
    body: StartCBTBody, request: Request, payload=Depends(require_auth)
) -> dict[str, Any]:
    try:
        return cbt_service.start_attempt(caller_from(request, payload), **body.model_dump())
    except cbt_service.CBTError as exc:
        raise _fail(exc) from exc


@student_router.get("/cbt/attempts")
async def cbt_history(request: Request, payload=Depends(require_auth)) -> list[dict[str, Any]]:
    return cbt_service.history(caller_from(request, payload), 50)


@student_router.get("/cbt/attempts/{attempt_id}")
async def cbt_get(
    attempt_id: str, request: Request, payload=Depends(require_auth)
) -> dict[str, Any]:
    try:
        return cbt_service.get_attempt(caller_from(request, payload), attempt_id)
    except cbt_service.CBTError as exc:
        raise _fail(exc) from exc


@student_router.patch("/cbt/attempts/{attempt_id}")
async def cbt_save(
    attempt_id: str, body: SaveCBTBody, request: Request, payload=Depends(require_auth)
) -> dict[str, Any]:
    caller = caller_from(request, payload)
    _cbt_save_limiter.check(caller.user_id)
    try:
        return cbt_service.save_progress(
            caller,
            attempt_id,
            answers=body.answers,
            flags=body.flags,
            current_index=body.current_index,
        )
    except cbt_service.CBTError as exc:
        raise _fail(exc) from exc


@student_router.post("/cbt/attempts/{attempt_id}/check/{question_id}")
async def cbt_check(
    attempt_id: str, question_id: int, request: Request, payload=Depends(require_auth)
) -> dict[str, Any]:
    try:
        return cbt_service.check_answer(caller_from(request, payload), attempt_id, question_id)
    except cbt_service.CBTError as exc:
        raise _fail(exc) from exc


@student_router.post("/cbt/attempts/{attempt_id}/submit")
async def cbt_submit(
    attempt_id: str, request: Request, payload=Depends(require_auth)
) -> dict[str, Any]:
    try:
        return cbt_service.submit_attempt(caller_from(request, payload), attempt_id)
    except cbt_service.CBTError as exc:
        raise _fail(exc) from exc


@student_router.put("/cbt/saved/{question_id}")
async def cbt_toggle_saved(
    question_id: int, body: SavedBody, request: Request, payload=Depends(require_auth)
) -> dict[str, Any]:
    try:
        return cbt_service.toggle_saved(caller_from(request, payload), question_id, body.saved)
    except cbt_service.CBTError as exc:
        raise _fail(exc) from exc


@student_router.get("/cbt/saved")
async def cbt_saved(request: Request, payload=Depends(require_auth)) -> list[dict[str, Any]]:
    return cbt_service.saved_questions(caller_from(request, payload))


# lessons


@student_router.get("/lessons")
async def lessons(
    request: Request, subject: str = Query(default="", max_length=80), payload=Depends(require_auth)
) -> list[dict[str, Any]]:
    return content_service.list_lessons(caller_from(request, payload), subject)


@student_router.get("/lessons/{lesson_id}")
async def lesson(lesson_id: int, request: Request, payload=Depends(require_auth)) -> dict[str, Any]:
    try:
        return content_service.get_lesson(caller_from(request, payload), lesson_id)
    except content_service.ContentError as exc:
        raise _fail(exc) from exc


# ── admin ─────────────────────────────────────────────────────────────────


def _admin(request: Request, payload: Any) -> Caller:
    caller = caller_from(request, payload)
    if not caller.is_admin:  # defence in depth; the route policy already requires admin
        raise HTTPException(status_code=403, detail="Admin only")
    return caller


class PremiumBody(BaseModel):
    active: bool
    reason: str = Field(min_length=5, max_length=500)


class ImportBody(BaseModel):
    format: str = Field(pattern="^(json|csv)$")
    content: str = Field(max_length=5_000_000)
    dry_run: bool = False


@admin_router.get("/overview")
async def admin_overview(request: Request, payload=Depends(require_admin)) -> dict[str, Any]:
    _admin(request, payload)
    return student_service.admin_overview()


@admin_router.get("/students")
async def admin_students(
    request: Request,
    q: str = "",
    plan: str = Query(default="", pattern="^(|demo|premium)$"),
    page: int = Query(default=1, ge=1),
    payload=Depends(require_admin),
) -> dict[str, Any]:
    _admin(request, payload)
    return student_service.admin_students(q, plan, page)


@admin_router.get("/students/{user_id}")
async def admin_student(
    user_id: str, request: Request, payload=Depends(require_admin)
) -> dict[str, Any]:
    _admin(request, payload)
    try:
        return student_service.admin_student_detail(user_id)
    except student_service.StudentError as exc:
        raise _fail(exc) from exc


@admin_router.post("/students/{user_id}/premium")
async def admin_premium(
    user_id: str, body: PremiumBody, request: Request, payload=Depends(require_admin)
) -> dict[str, Any]:
    actor = _admin(request, payload)
    try:
        return student_service.admin_set_premium(
            actor, user_id, active=body.active, reason=body.reason
        )
    except student_service.StudentError as exc:
        raise _fail(exc) from exc


@admin_router.get("/payments")
async def admin_payments(
    request: Request,
    status: str = Query(default="", pattern="^(|pending|success|failed|abandoned)$"),
    q: str = "",
    page: int = Query(default=1, ge=1),
    payload=Depends(require_admin),
) -> dict[str, Any]:
    _admin(request, payload)
    return student_service.admin_payments(status, q, page)


@admin_router.post("/payments/{reference}/reverify")
async def admin_reverify(
    reference: str, request: Request, payload=Depends(require_admin)
) -> dict[str, Any]:
    _admin(request, payload)
    try:
        return await payment_service.verify_and_fulfil(reference, trigger="admin")
    except payment_service.PaymentError as exc:
        raise _fail(exc) from exc
    except PaystackError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@admin_router.get("/settings")
async def admin_get_settings(request: Request, payload=Depends(require_admin)) -> dict[str, Any]:
    _admin(request, payload)
    return {
        "settings": load_admin_settings(),
        "payments_configured": payments_configured(),
        "premium_price_kobo": premium_price_kobo(),
        "enabled": enabled(),
    }


@admin_router.put("/settings")
async def admin_put_settings(
    body: dict[str, Any], request: Request, payload=Depends(require_admin)
) -> dict[str, Any]:
    actor = _admin(request, payload)
    try:
        saved = save_admin_settings(body, actor=actor.username)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    from deeptutor.naijatutor.access import audit
    from deeptutor.naijatutor.db import transaction

    with transaction() as conn:
        audit(
            conn,
            actor_id=actor.user_id,
            actor_name=actor.username,
            action="settings.updated",
            details={"keys": sorted(body)},
        )
    return {"settings": saved}


@admin_router.get("/questions")
async def admin_questions(
    request: Request,
    exam: str = "",
    subject: str = "",
    topic: str = "",
    q: str = "",
    status: str = "",
    page: int = Query(default=1, ge=1),
    payload=Depends(require_admin),
) -> dict[str, Any]:
    _admin(request, payload)
    return content_service.admin_list_questions(
        exam=exam, subject=subject, topic=topic, q=q, status=status, page=page
    )


@admin_router.post("/questions", status_code=201)
async def admin_create_question(
    body: dict[str, Any], request: Request, payload=Depends(require_admin)
) -> dict[str, Any]:
    actor = _admin(request, payload)
    try:
        return content_service.admin_save_question(actor, body)
    except content_service.ContentError as exc:
        raise _fail(exc) from exc


@admin_router.put("/questions/{question_id}")
async def admin_update_question(
    question_id: int, body: dict[str, Any], request: Request, payload=Depends(require_admin)
) -> dict[str, Any]:
    actor = _admin(request, payload)
    try:
        return content_service.admin_save_question(actor, body, question_id)
    except content_service.ContentError as exc:
        raise _fail(exc) from exc


@admin_router.delete("/questions/{question_id}")
async def admin_delete_question(
    question_id: int, request: Request, payload=Depends(require_admin)
) -> dict[str, Any]:
    actor = _admin(request, payload)
    try:
        return content_service.admin_delete_question(actor, question_id)
    except content_service.ContentError as exc:
        raise _fail(exc) from exc


@admin_router.post("/questions/import")
async def admin_import(
    body: ImportBody, request: Request, payload=Depends(require_admin)
) -> dict[str, Any]:
    actor = _admin(request, payload)
    try:
        return content_service.admin_import_questions(
            actor, content=body.content, fmt=body.format, dry_run=body.dry_run
        )
    except content_service.ContentError as exc:
        raise _fail(exc) from exc


@admin_router.post("/lessons", status_code=201)
async def admin_create_lesson(
    body: dict[str, Any], request: Request, payload=Depends(require_admin)
) -> dict[str, Any]:
    actor = _admin(request, payload)
    try:
        return content_service.save_lesson(actor, body)
    except content_service.ContentError as exc:
        raise _fail(exc) from exc


@admin_router.put("/lessons/{lesson_id}")
async def admin_update_lesson(
    lesson_id: int, body: dict[str, Any], request: Request, payload=Depends(require_admin)
) -> dict[str, Any]:
    actor = _admin(request, payload)
    try:
        return content_service.save_lesson(actor, body, lesson_id)
    except content_service.ContentError as exc:
        raise _fail(exc) from exc


@admin_router.post("/exam-events", status_code=201)
async def admin_create_event(
    body: dict[str, Any], request: Request, payload=Depends(require_admin)
) -> dict[str, Any]:
    actor = _admin(request, payload)
    try:
        return content_service.save_exam_event(actor, body)
    except content_service.ContentError as exc:
        raise _fail(exc) from exc


@admin_router.put("/exam-events/{event_id}")
async def admin_update_event(
    event_id: int, body: dict[str, Any], request: Request, payload=Depends(require_admin)
) -> dict[str, Any]:
    actor = _admin(request, payload)
    try:
        return content_service.save_exam_event(actor, body, event_id)
    except content_service.ContentError as exc:
        raise _fail(exc) from exc


@admin_router.delete("/exam-events/{event_id}")
async def admin_delete_event(
    event_id: int, request: Request, payload=Depends(require_admin)
) -> dict[str, Any]:
    content_service.delete_exam_event(_admin(request, payload), event_id)
    return {"ok": True}


@admin_router.get("/audit")
async def admin_audit(request: Request, payload=Depends(require_admin)) -> list[dict[str, Any]]:
    _admin(request, payload)
    return student_service.admin_audit()


@admin_router.get("/ai-usage")
async def admin_ai_usage(request: Request, payload=Depends(require_admin)) -> dict[str, Any]:
    _admin(request, payload)
    return student_service.admin_ai_usage()
