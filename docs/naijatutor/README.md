# NaijaTutor AI — documentation

NaijaTutor AI is DeepTutor adapted for Nigerian JAMB, WAEC, NECO and Post-UTME
candidates: a free demo, a ₦1,500 one-time lifetime Premium paid through
Paystack, a mobile-first CBT examination experience, student and admin
dashboards, and Android/iOS/Windows apps. It keeps DeepTutor's AI tutor and is
distributed under DeepTutor's Apache-2.0 licence (see `LICENSE` and
`THIRD_PARTY_NOTICES.md`).

| Document | What it covers |
|---|---|
| [ARCHITECTURE_AUDIT.md](ARCHITECTURE_AUDIT.md) | What existed, what was missing, design decisions |
| [SETUP_AND_DEPLOYMENT.md](SETUP_AND_DEPLOYMENT.md) | Environment variables, migrations, first admin, reverse proxy, Paystack, go-live checklist |
| [CBT_AND_CONTENT.md](CBT_AND_CONTENT.md) | CBT modes, reliability, demo vs Premium, question import format, copyright rules |
| [MOBILE_AND_DESKTOP.md](MOBILE_AND_DESKTOP.md) | Android APK/AAB, iOS (and Apple's payment rules), Windows installer |
| [TESTING.md](TESTING.md) | What was tested, how, and what could not be tested here |

## Where things are

| Area | Location |
|---|---|
| Business logic (accounts, limits, Premium, payments, CBT, content) | `deeptutor/naijatutor/` |
| HTTP API (`/api/naijatutor/...`) | `deeptutor/api/routers/naijatutor.py`, registered in `deeptutor/modules/manifests/server.json` |
| AI-question limit on every chat turn | `_charge_naijatutor_ai_question` in `deeptutor/services/session/turns/request_preparer.py` |
| Web app pages | `web/app/(naija)/naija/*`, `web/app/(auth)/signup` |
| Web components / client | `web/components/naija/`, `web/lib/naija/` |
| Android + iOS | `apps/mobile/` (Capacitor) |
| Windows | `apps/windows/` (Electron) |
| App builds in CI (manual) | `.github/workflows/naijatutor-apps.yml` |
| Tests | `tests/naijatutor/`, `web/tests/naija-client.test.ts`, `web/tests/proxy-policy.test.ts`, `apps/windows/test/` |

## API overview

Public (no login): `GET /public/config`, `GET /public/terms`, `GET /public/exam-calendar`,
`POST /public/signup`, `POST /public/paystack/webhook`.

Student (login): `GET /me`, `GET /dashboard`, `PUT /profile`, `GET /study-plan`,
`GET /performance`, `POST /payments/checkout`, `GET /payments/verify/{ref}`,
`GET /payments`, `GET /payments/{ref}/receipt`, `GET /cbt/catalog`,
`POST|GET /cbt/attempts`, `GET|PATCH /cbt/attempts/{id}`,
`POST /cbt/attempts/{id}/check/{qid}`, `POST /cbt/attempts/{id}/submit`,
`PUT /cbt/saved/{qid}`, `GET /cbt/saved`, `GET /lessons`, `GET /lessons/{id}`.

Admin (admin role only): `GET /admin/overview`, `GET /admin/students[/{id}]`,
`POST /admin/students/{id}/premium`, `GET /admin/payments`,
`POST /admin/payments/{ref}/reverify`, `GET|PUT /admin/settings`,
`GET|POST /admin/questions`, `PUT|DELETE /admin/questions/{id}`,
`POST /admin/questions/import`, `POST|PUT /admin/lessons[/{id}]`,
`POST|PUT|DELETE /admin/exam-events[/{id}]`, `GET /admin/audit`, `GET /admin/ai-usage`.

All paths are under `/api/naijatutor`.

## Things you must configure yourself

1. A domain with HTTPS, and `NAIJATUTOR_PUBLIC_URL`.
2. Paystack test, then live, secret key, and the webhook URL in the Paystack dashboard.
3. `NAIJATUTOR_HASH_SALT` (long random value).
4. Reverse proxy that overwrites `X-Forwarded-For`, then `NAIJATUTOR_TRUST_PROXY_HEADERS=true`.
5. The first admin account, an AI model, and the student model grant.
6. Business details and refund policy in `deeptutor/naijatutor/legal.py`, reviewed by a lawyer.
7. Exam calendar dates, checked against official sources.
8. App store accounts (Google Play, Apple Developer), an Android signing key, and
   optionally a Windows code-signing certificate.
9. Replace the generated "NT" icons with designed artwork if you have it.
