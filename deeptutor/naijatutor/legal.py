"""Plain-language terms, service-continuity (what "lifetime" means) and privacy text.

The operator should have these reviewed by a Nigerian lawyer before launch and
fill in the bracketed business details. Served at /api/naijatutor/public/terms.
"""

from __future__ import annotations

TERMS_VERSION = "2026-12-17"

TERMS_MARKDOWN = """\
# NaijaTutor AI — Terms of Service

*Version {version}. Replace the bracketed details before launch.*

**Operator:** [Business name], [RC/BN number], [address], [support email/phone].

## 1. What NaijaTutor AI is
NaijaTutor AI is a study aid for JAMB UTME, WAEC WASSCE, NECO SSCE and
Post-UTME candidates. It gives AI explanations, practice CBT questions,
lessons and study plans. It is **not** affiliated with, endorsed by, or acting
for JAMB, WAEC, NECO or any university. We do not sell or supply real or leaked
examination questions. AI answers can be wrong: check important facts with your
teacher, your textbooks and the official syllabus.

## 2. Accounts
- One account per person. Keep your password private.
- Students under 16 must sign up with a parent or guardian's knowledge, and we
  record the guardian's contact details.
- We may suspend accounts used to cheat the free demo (for example, many
  accounts from one device), to abuse the service or to break the law.

## 3. Free demo
The free demo gives a limited number of AI questions per day, selected lessons
and a limited number of CBT questions. The limits are shown in the app and may
change.

## 4. Premium — ₦1,500 one-time
- Premium costs **₦1,500**, paid once through Paystack. There is no subscription
  and no automatic renewal.
- Premium is attached to **your account**, not to a phone or browser. Sign in on
  any device to use it.
- We grant Premium only after Paystack confirms the payment to our server.
  If you were charged but Premium is not active after 30 minutes, contact
  support with your payment reference.
- We never see or store your card details; Paystack handles them.

## 5. What "lifetime" means (service continuity)
"Lifetime" means **for as long as NaijaTutor AI is operated as a service**, not
the lifetime of a person. Specifically:
- Premium does not expire while the service runs, and we will not charge you
  again for the features included at the time you paid.
- Premium includes a **fair-use** allowance (for example a daily number of AI
  questions) so that the service stays affordable and available to everyone.
  Current allowances are shown in the app.
- We may change, add or remove features, subjects and content over time.
- If we decide to close the service, we will give at least **90 days' notice**
  in the app and by email where we have it, and we will keep your progress and
  receipts downloadable during that period. [State any refund policy for
  closure here, e.g. a pro-rata refund for purchases made in the 12 months
  before the notice.]
- If the service is transferred to another operator, Premium accounts transfer
  with it.

## 6. Refunds
[State your refund policy, e.g. "A refund may be requested within 7 days of
payment if Premium was not used." Duplicate charges are always refunded.]

## 7. Acceptable use
Do not use NaijaTutor AI to cheat in a live examination, to upload content you
have no right to share, or to attack or overload the service.

## 8. Liability
We work hard to make the content accurate, but we cannot guarantee examination
results or admission. To the extent the law allows, our total liability is
limited to the amount you paid us.

## 9. Changes and governing law
We may update these terms; we will show the new version in the app. These terms
are governed by the laws of the Federal Republic of Nigeria.
""".replace("{version}", TERMS_VERSION)

PRIVACY_MARKDOWN = """\
# NaijaTutor AI — Privacy Notice

*Version {version}. Written to follow the Nigeria Data Protection Act 2023.*

**Data controller:** [Business name, address, contact email].

## What we collect
- **Account:** username, password (stored only as a secure hash), name, exam
  category, subjects and, optionally, email, phone and target course.
- **Guardian details** for students under 16.
- **Learning data:** CBT attempts, answers, scores, saved items, AI chats and
  lesson views, so we can show your progress.
- **Payments:** Paystack reference, amount, status, date and payer email. We
  **never** receive or store card numbers or bank PINs.
- **Anti-abuse signals:** a random id stored by your app/browser and a coarse
  network identifier, both kept only as one-way hashes.

## Why we use it
To run your account and Premium, show your progress, prevent demo abuse and
fraud, answer support requests and meet legal duties. AI questions are sent to
our AI model provider to produce answers; do not include personal details in
questions.

## Sharing
Paystack (payments), our hosting and AI model providers (processing on our
behalf). We do not sell personal data.

## Your rights
You may ask to access, correct, export or delete your data, or object to its
use, by contacting [support email]. Payment records may be kept as long as tax
and accounting law requires.

## Retention and security
Data is kept while your account is active and deleted or anonymised within 12
months of a deletion request or account closure, except records the law requires
us to keep. Access is restricted to authorised staff and all admin actions on
accounts are logged.
""".replace("{version}", TERMS_VERSION)
