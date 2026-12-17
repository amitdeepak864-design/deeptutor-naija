# DeepTutor Naija — JAMB, WAEC & NECO edition

This fork of [DeepTutor](https://github.com/HKUDS/DeepTutor) adds an exam-preparation
layer for Nigerian secondary-school students and private candidates. It covers **JAMB
UTME**, **WAEC WASSCE**, **NECO SSCE**, post-UTME screening and university admission.
Everything else in DeepTutor (chat, quizzes, knowledge bases, Mastery Path, notebooks,
question bank, Reading) works as before. The new layer teaches all of them how JAMB and
WAEC work.

> **NaijaTutor AI.** This repository now also contains NaijaTutor AI: student
> accounts, a free demo with daily limits, a ₦1,500 one-time Premium paid through
> Paystack, a mobile CBT exam centre, student and admin dashboards, and Android, iOS
> and Windows app wrappers. Start with [docs/naijatutor/README.md](docs/naijatutor/README.md).

## What's included

| Piece | Where | What it does |
| --- | --- | --- |
| **Naija Exam Coach** persona | `deeptutor/services/persona/presets/naija-exam-coach/` | A warm, results-focused Nigerian exam coach voice: Nigerian examples, examiner-style marking, refuses "expo" |
| `jamb-utme-coach` skill | `deeptutor/skills/builtin/` | UTME format (180 Qs/2 h/400 marks), 2027 reading text (*Wounds to Wings*), registration, CAPS, CBT strategy |
| `waec-wassce-coach` skill | ″ | A1–F9 grading, paper structures, theory marking like an examiner, Chief Examiners' Report weaknesses, practicals |
| `naija-exam-syllabus` skill | ″ | Topic maps for 17 subjects with high-yield (★) topics, plus a vetted resource directory |
| `naija-exam-practice` skill | ″ | Diagnostics, timed CBT mocks, topic drills, 110 original objective questions + theory questions with marking guides |
| `naija-admission-planner` skill | ″ | Course ↔ UTME subject combinations, O'level rules, cut-offs, post-UTME aggregates, Direct Entry |
| Calculators | `deeptutor/skills/builtin/naija-exam-practice/scripts/exam_tools.py` | WAEC grade, UTME total vs cut-off, aggregate (and post-UTME score needed), O'level credit check, weighted study timetable |
| Knowledge-base builder | `scripts/naija/build_kb.sh` | Builds a `naija-exams` knowledge base from all of the above plus your own PDFs |

The skills are built in, so the tutor reads them on demand whenever a learner mentions
JAMB, WAEC, NECO, UTME, post-UTME, credits and so on. There is nothing to switch on.

## Getting started

1. Install and start DeepTutor (see the main [README](README.md)). From source:
   ```bash
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements/full.txt && pip install -e . --no-deps
   (cd web && npm ci --legacy-peer-deps)
   deeptutor init     # choose an LLM provider and paste your API key there
   deeptutor start
   ```
2. Open http://127.0.0.1:3782. In chat, pick the **naija-exam-coach** persona.
3. Try:
   - "I'm writing JAMB in April. My subjects are English, Physics, Chemistry, Biology and I want Medicine at UNILAG. Make me a plan."
   - "Give me a 10-question Physics diagnostic, JAMB style."
   - "Mark my WAEC essay like an examiner." (then paste your essay)
   - "I scored 262 in UTME. What post-UTME score do I need for an aggregate of 75?"
   - "Run a 1-hour CBT mock: 30 English, 20 each of Maths, Physics, Chemistry."
4. Optional: build the knowledge base so answers are grounded and cited (an embedding model must be configured first):
   ```bash
   scripts/naija/build_kb.sh ~/Documents/my-past-questions
   ```
   Add the official syllabus PDFs from **ibass.jamb.gov.ng** and **waecnigeria.org**, your
   textbooks and the past-question booklets you own.

## Cost-saving tips for Nigerian users

- A small, cheap model is enough for drills and marking. Use a bigger one for hard
  Physics/Maths explanations.
- DeepTutor can run on a local model via Ollama, LM Studio or llama.cpp (Settings →
  Providers) for offline study when data is expensive.
- The CLI (`deeptutor chat`) uses far less data than the web app.

## Keeping it current

Exam dates, fees, cut-offs and the UTME reading text change every year. The facts live
in plain Markdown files with an "as of" date:

- `deeptutor/skills/builtin/jamb-utme-coach/references/exam-facts.md`
- `deeptutor/skills/builtin/waec-wassce-coach/references/grading.md`
- `deeptutor/skills/builtin/naija-exam-syllabus/references/resources.md`

Edit them when JAMB or WAEC announce changes, and run
`pytest tests/services/skill/test_naija_exam_skills.py` to check the content still validates.

## Integrity

The tutor will not help with "expo", "runz", leaked papers or any form of exam
malpractice. The practice questions here are original JAMB/WAEC-*style* questions, not
copies of official past papers.
