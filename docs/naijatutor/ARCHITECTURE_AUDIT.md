# NaijaTutor AI — architecture audit and development plan

Audit of the repository as of DeepTutor v1.7.7 plus the Naija exam layer (commit `aac0000`),
December 2026.

## 1. What already exists

| Area | Existing implementation | Notes for NaijaTutor |
| --- | --- | --- |
| Backend | FastAPI app (`deeptutor/api/main.py`); routes declared in module manifests (`deeptutor/modules/manifests/*.json`, mounted by `deeptutor/api/module_routes.py`) with a per-route auth policy: `public`, `authenticated`, `learning`, `admin` | New routes are added through the `server` manifest so they get the same policy machinery |
| Accounts | Optional multi-user mode (`data/user/settings/auth.json` → `enabled: true`). Users in `data/system/auth/users.json`, bcrypt hashes, JWT cookie/bearer auth, roles `admin`/`teacher`/`student`/`user`, presets, avatars, password change, device credentials, session hand-off between devices | Reused as-is. **Public self-registration did not exist**: `/api/auth/register` only creates the first admin. NaijaTutor adds a separate, rate-limited student sign-up |
| Authorization | `require_auth`, `require_admin`, `require_learning_surface` dependencies; only `admin` elevates | Reused for all new endpoints |
| Model access | Non-admin users only reach LLMs an admin granted them (`deeptutor/multi_user/grants.py`, `model_access.py`) | Sign-up applies an admin-configured "student grant template" so new students can chat immediately |
| Guardians | Guardian ↔ learner relationships (`multi_user/guardians.py`) | Kept; sign-up and checkout also record an optional parent/guardian contact, and the guardian's email can receive the Paystack receipt |
| Audit | JSONL usage/admin log (`multi_user/audit.py`) | NaijaTutor's premium grants/revokes also write to a queryable `nt_audit` table |
| AI turns | Every chat/quiz/solve turn enters `TurnRequestPreparer.start_turn` (`services/session/turns/request_preparer.py`) | One server-side hook here enforces AI quotas for every client |
| Question bank / practice | `notebook_entries` (graded questions the learner answered), practice router | Kept. NaijaTutor's timed CBT uses its own question table so content can be curated and graded server-side |
| Nigerian exam content | Built-in skills `jamb-utme-coach`, `waec-wassce-coach`, `naija-exam-syllabus`, `naija-exam-practice`, `naija-admission-planner`; `naija-exam-coach` persona; 110 original questions | Kept; the questions seed the CBT bank; changing exam facts move to an admin-editable exam calendar |
| Web frontend | Next.js 16 app (`web/`), client components, `apiFetch`, i18n via i18next, Tailwind + CSS variables, existing admin page `/admin/users` | New pages: `/naija` dashboard, `/naija/upgrade`, `/naija/cbt`, `/naija/admin`, `/signup`; branding strings switched to NaijaTutor AI |
| Desktop | `apps/desktop`: Electron app that bundles Python + Node and runs the **whole backend locally** | Not suitable for paid accounts (each install would have its own user database). NaijaTutor desktop/mobile apps are thin clients of one hosted server |
| Storage | JSON files + per-user SQLite session DBs | NaijaTutor billing/usage/CBT data live in one SQLite DB with versioned migrations (`deeptutor/naijatutor/db.py`) |

## 2. What was missing

Public student sign-up; demo limits and abuse controls; premium entitlement; payments;
receipts; a student dashboard; a business admin dashboard (revenue, payments,
entitlements, content); server-graded timed CBT with history and weak-topic analysis;
admin-editable exam calendar; mobile app shells; a NaijaTutor-branded Windows client.

## 3. Key design decisions

1. **One hosted server is the source of truth.** Premium is attached to the account id on
   the server, so it follows the student to any device. Mobile and desktop apps load the
   hosted web app; they do not run their own backend.
2. **Server-side enforcement only.** Demo limits are counted in the database per account
   *and* per device/network fingerprint; clearing browser storage or opening a new account
   on the same device does not reset them. Sign-ups are rate-limited per network.
3. **Payments are granted only after server-side verification** with Paystack's verify API
   (status `success`, amount 150000 kobo, currency NGN, matching reference and user). The
   browser redirect and the webhook both just *trigger* verification. A unique reference
   and a conditional update make processing idempotent.
4. **SQLite with migrations** for NaijaTutor tables (no new server dependency). For large
   deployments the same schema ports to PostgreSQL; note that DeepTutor's own user store is
   a single JSON file designed for single-process deployments (see its multi-user README).
5. **iOS purchases.** Apple's guideline 3.1.1 generally requires In-App Purchase for
   unlocking digital content outside the US storefront. The iOS app therefore hides the
   Paystack checkout (`purchase_allowed: false` for the `ios` platform) and only signs in
   accounts. App Review may still require an IAP option — see `MOBILE_AND_DESKTOP.md`.

## 4. Plan (implemented in this order)

1. Backend package `deeptutor/naijatutor/` — DB + migrations, settings, access/quota
   service, Paystack client, payment service, CBT service, content service.
2. API router `deeptutor/api/routers/naijatutor.py` (public / student / admin routers).
3. Hook AI quota into `start_turn`.
4. Frontend: sign-up, student dashboard, upgrade + payment status, receipts, CBT, admin.
5. Branding.
6. Capacitor projects for Android/iOS; Electron thin client for Windows.
7. Tests, docs, push.
