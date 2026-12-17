# NaijaTutor AI — setup, deployment and go-live

NaijaTutor AI runs as **one hosted server** (FastAPI backend + Next.js web app,
both from this repository). Students use it in the browser, in the Android/iOS
app, or in the Windows app. All of those talk to the same server, so an account
and its Premium status are the same everywhere.

## 1. What you need

| Item | Why |
|---|---|
| A Linux server or VPS (2 vCPU / 4 GB RAM minimum) | Runs the backend and web app |
| A domain with HTTPS (e.g. `naijatutor.example.ng`) | Paystack callbacks, mobile apps and cookies require HTTPS |
| An AI model API key (OpenAI-compatible, Anthropic, etc.) | Powers the AI tutor. Set in **Settings → Models** after first login |
| A Paystack business account | Takes the ₦1,500 payment. Start with **test** keys |

## 2. Environment variables

Copy `.env.example` to `.env` and fill in the NaijaTutor section. **Never commit `.env`.**

`.env` is read **only by Docker** (`compose.yaml`). `deeptutor start` ignores
project `.env` files, so for a non-Docker start set these as real environment
variables (systemd `Environment=`, your process manager, or `set` in a Windows
batch file, as `NaijaTutor.bat` does). On a Windows PC, `NaijaTutor.bat` in the
repository root does the whole local setup: it installs the Python packages,
turns on logins and starts the app with `NAIJATUTOR_ENABLED=true`.

| Variable | Required | Meaning |
|---|---|---|
| `NAIJATUTOR_ENABLED` | yes | `true` turns on demo limits, Premium and the `/naija` app rules |
| `NAIJATUTOR_PUBLIC_URL` | yes | Public `https://` origin of the web app. Paystack sends students back to `<url>/naija/payment` |
| `PAYSTACK_SECRET_KEY` | for payments | `sk_test_…` then `sk_live_…`. Server-side only. Also used to check webhook signatures |
| `PAYSTACK_PUBLIC_KEY` | optional | Kept for future inline checkout; the current flow uses Paystack's hosted page |
| `PAYSTACK_BASE_URL` | no | Defaults to `https://api.paystack.co` |
| `NAIJATUTOR_PREMIUM_PRICE_KOBO` | no | Defaults to `150000` (₦1,500). Change only together with your terms |
| `NAIJATUTOR_HASH_SALT` | yes in production | Long random string used to hash device ids and IP networks |
| `NAIJATUTOR_TRUST_PROXY_HEADERS` | see §5 | `true` only behind a reverse proxy that overwrites `X-Forwarded-For` |
| `NAIJATUTOR_DB_PATH` | no | Where the NaijaTutor SQLite file lives. Default `data/system/naijatutor/naijatutor.db` |

Multi-user login must be on: `data/user/settings/auth.json` → `"enabled": true`
(or run `deeptutor start` with multi-user enabled in Settings). The JWT signing
secret is generated automatically on first start and stored in `data/system/auth/`.

## 3. Database and migrations

NaijaTutor keeps its business data (profiles, entitlements, payments, usage,
CBT questions/attempts, lessons, exam calendar, audit log) in one SQLite file.
Migrations live in `deeptutor/naijatutor/db.py` (`MIGRATIONS`, append-only) and
run automatically when the server starts. You can also run them by hand:

```bash
python -m deeptutor.naijatutor.db migrate
```

```bash
python -m deeptutor.naijatutor.db status
```

The first run seeds 110 original practice questions (50 marked free for the
demo), 25 lessons and the exam calendar. Seeding never overwrites edits made
in the admin dashboard.

**Backups:** back up the whole `data/` folder (accounts, grants and the
NaijaTutor database). For a consistent copy of the SQLite file while running:

```bash
sqlite3 data/system/naijatutor/naijatutor.db ".backup '/backups/naijatutor-$(date +%F).db'"
```

## 4. First start and the first administrator

1. Start the app (`deeptutor start`, Docker `compose.yaml`, or `start_deeptutor.bat` on Windows).
2. Open the site. The **first account** is created at `/register` and becomes the
   **administrator**. Student sign-up (`/signup`) is refused until this exists.
3. As admin, open **Settings → Models** and add your AI provider and model.
4. Students automatically use the model you selected. To give them a different one, open **/naija/admin → Limits & features → AI model for students** and enter
   the profile id and model id(s) students may use. New sign-ups get this grant
   automatically. (Existing students: **/admin/users** → grant the model.)
5. Review demo limits, premium fair-use limits and sign-up limits on the same page.
6. Review **Exam calendar** dates against the official JAMB/WAEC/NECO websites.
7. Fill in the bracketed business details in `deeptutor/naijatutor/legal.py`
   (operator name, RC number, address, support contact, refund policy) and have
   the terms reviewed by a Nigerian lawyer.

Students are created with the `student` role. They can never reach admin
routes: every `/api/naijatutor/admin/*` route requires the admin role on the
server, whatever the browser shows.

## 5. Reverse proxy (HTTPS) and real client IPs

Put nginx, Caddy or Cloudflare in front of the web app (port 3782). Example nginx:

```nginx
server {
    listen 443 ssl http2;
    server_name naijatutor.example.ng;
    # ssl_certificate ... (e.g. from certbot)
    client_max_body_size 50m;
    location / {
        proxy_pass http://127.0.0.1:3782;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;   # overwrite, never append
        proxy_set_header X-Forwarded-Proto https;
        proxy_read_timeout 3600s;
    }
}
```

With that in place set `NAIJATUTOR_TRUST_PROXY_HEADERS=true`. The Next.js server
then passes the real client IP to the backend in `X-NaijaTutor-Client-IP`, and the
backend accepts that header **only** from the trusted frontend address
(`AUTH_TRUSTED_FRONTEND_PROXY_IPS`, default `127.0.0.1,::1`). Without this, every
student appears to come from the proxy, and per-network sign-up and demo limits
would lump everyone together. Leave it `false` if nothing in front overwrites
`X-Forwarded-For`; otherwise anyone could spoof it.

Set `"cookie_secure": true` in `data/user/settings/auth.json` once you serve HTTPS, so login cookies are only sent over HTTPS.

## 6. Paystack setup

1. Paystack Dashboard → **Settings → API Keys & Webhooks**.
2. Copy the **test** secret key into `PAYSTACK_SECRET_KEY` and restart.
3. Set the **Webhook URL** to `https://<your-domain>/api/naijatutor/public/paystack/webhook`.
4. (Callback URL is sent with each transaction; you do not need to set it.)
5. Test with Paystack's test cards: a successful card, a declined card, and an
   abandoned checkout. Check **/naija/admin → Payments** for each.
6. Switch to `sk_live_…` only after the test run is clean.

How a payment is processed (all server-side):

1. `POST /api/naijatutor/payments/checkout` creates a unique reference `NT-…`,
   stores a **pending** payment, and asks Paystack for a checkout link (amount
   in kobo, currency NGN, `metadata.user_id`).
2. The student pays on Paystack's page. Card details never touch our server.
3. Paystack redirects to `/naija/payment?reference=…`. That page asks our server
   to verify. **Returning to the page grants nothing by itself.**
4. Our server calls Paystack `GET /transaction/verify/:reference` and grants
   Premium only if status is `success`, the reference matches, the amount is
   exactly the stored amount, the currency is NGN and the metadata names the same
   account. Mismatches are marked failed and recorded in the audit log.
5. The webhook (`charge.success`) is checked with the HMAC-SHA512
   `x-paystack-signature`, de-duplicated, and then **also** re-verified through
   the verify API before anything is granted.
6. Granting is idempotent: verifying the same reference twice never creates two
   receipts or two entitlements. Receipts are numbered `NTR-YYYY-000001`.

Admins can re-check any non-successful payment against Paystack
(**Payments → Re-check with Paystack**) and can grant or revoke Premium manually
with a required reason; every such action is in the audit log.

> **Status of the Paystack integration:** the code was tested against a mocked
> Paystack API (unit tests) and a local fake Paystack server (end-to-end). It has
> **not** been run against the real Paystack API from this development
> environment, which could not reach paystack.com. Do the test-mode run in step 5
> before going live. If Paystack has changed its webhook signature header since
> this was written, compare with their current documentation.

## 7. Running

Development / single machine:

```bash
deeptutor start
```

Docker (reads `.env`):

```bash
docker compose up -d
```

For production behind a process manager, the web build uses Next's standalone
output; run it with `node web/.next/standalone/server.js` (the `deeptutor start`
launcher and the Docker image already do this).

## 8. Go-live checklist

- [ ] HTTPS works; `NAIJATUTOR_PUBLIC_URL` is the https origin
- [ ] `NAIJATUTOR_HASH_SALT` set to a long random value
- [ ] Reverse proxy overwrites `X-Forwarded-For`; `NAIJATUTOR_TRUST_PROXY_HEADERS=true`
- [ ] Admin account created; strong password
- [ ] AI model configured and granted to students (Limits & features)
- [ ] Paystack test payments pass (success, declined, abandoned, webhook)
- [ ] Live keys set; webhook URL set in the live dashboard
- [ ] Terms/privacy details filled in and reviewed; refund policy stated
- [ ] Exam calendar checked against official sources
- [ ] Backups scheduled for `data/`
- [ ] Mobile/desktop apps point at the production URL
