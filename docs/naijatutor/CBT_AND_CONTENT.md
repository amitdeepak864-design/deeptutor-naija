# NaijaTutor AI — CBT and content guide

## Exams and modes

Exams: **JAMB UTME, WAEC WASSCE, NECO SSCE, Post-UTME, General practice**.
Questions tagged `GENERAL` appear under every exam.

| | Practice | Mock exam |
|---|---|---|
| Timer | 24-hour window (no pressure) | Countdown; default 40 s per question, or a set time limit |
| Answers | "Check answer" shows the answer and explanation, then locks it | Shown only after submitting |
| At zero | — | Submitted automatically by the server |

A full UTME mock (Premium) is 180 questions in 2 hours across English + 3
subjects, with each subject reported out of 100 (total out of 400), like the
real result slip.

## How the exam screen stays reliable on phones

- Every answer, flag and position is saved to the server about 0.7 s after a tap,
  **and** to the phone's storage at once.
- If the connection drops, the student keeps going. The header shows
  "Offline — kept on this device", and the app retries with back-off and on
  reconnect. Saves are idempotent, so a repeated save is harmless.
- Reloading, closing the tab or switching phones resumes at the same question
  with the same answers. Unsent answers on the phone are pushed first.
- The timer follows the server's clock, not the phone's, so changing the phone
  time does not add minutes. The server refuses saves after time is up (30 s grace)
  and auto-submits overdue attempts when they are next opened.
- Before submitting, the app waits until every answer has reached the server.

## Free demo vs Premium (defaults — change in Admin → Limits & features)

| | Free demo | Premium (₦1,500 once) |
|---|---|---|
| AI tutor questions | 10 a day (and 15 per device / 60 per network a day) | 150 a day (fair use) |
| CBT questions | 20 a day, 100 in total | 600 a day (fair use) |
| CBT attempts | 5 in total | Unlimited |
| Questions per test | 20 | 180 |
| Subjects | Those marked free (English, Maths, Physics, Biology, Economics in the seed bank) | All |
| Lessons | Those marked free | All |

Limits are counted on the server per **account**, so clearing browser data does
not reset them. Per-device and per-network caps (salted hashes, never raw IPs or
ids) stop one phone or one café network from farming many free accounts, and
sign-ups are limited per device and per network per day.

## AI coach in CBT

From any checked practice answer or any reviewed question, students can tap
**Explain**, **Simpler please** or **Similar questions**. From results they can
tap **Make me a revision plan**. Each opens the AI tutor with the question,
options, correct answer and the student's choice already written in the message
box. The student presses send, and it counts as one AI question.

## Adding questions

**Admin → Question bank** (one at a time, with live maths preview) or
**Bulk import** (CSV or JSON, up to 2,000 rows, checked before anything is saved;
use **Check (dry run)** first).

CSV columns:

```
exam,subject,topic,year,stem,option_a,option_b,option_c,option_d,option_e,answer,explanation,image_url,difficulty,is_demo,source,license_note,status
```

JSON:

```json
[
  {
    "exam": "JAMB", "subject": "Physics", "topic": "Motion",
    "stem": "A car accelerates uniformly from rest to $20\\,m/s$ in $5\\,s$. Find its acceleration.",
    "options": {"A": "$2\\,m/s^2$", "B": "$4\\,m/s^2$", "C": "$5\\,m/s^2$", "D": "$100\\,m/s^2$"},
    "answer": "B", "explanation": "$a = \\frac{v-u}{t} = \\frac{20-0}{5} = 4\\,m/s^2$",
    "difficulty": "easy", "is_demo": false, "source": "original"
  }
]
```

Rules the server enforces:

- 2–5 options lettered A, B, C… with no gaps; the answer must be one of them.
- Maths with `$…$` (KaTeX). Images/diagrams by `https://` URL or a `/path` under the web app's `public/` folder.
- **Copyright:** a `year` (past-paper question) is accepted only with source
  `licensed` or `authorised` **and** a licence note saying where permission comes
  from. Original questions have no year. Do not import leaked papers or
  past-question books without written permission.
- Questions already used in a student's attempt are archived instead of deleted,
  so old results still make sense.

## Lessons and exam calendar

- **Admin → Lessons**: Markdown with maths; tick "Free in demo" for open lessons.
- **Admin → Exam calendar**: exam dates, registration windows, cut-off marks.
  These change every year. Edit them here, mark them confirmed only after the
  official body publishes them, and give the official link. No code change or
  redeploy is needed.

## Seed content

The first start loads 110 **original** practice questions written for this
project (11 subjects, 4 options each, 50 free in the demo), 25 lessons drawn from
the built-in syllabus and strategy guides, and 5 calendar entries. These come
from the `naija-exam-*` skills in `deeptutor/skills/builtin/` and are not copies
of past papers.
