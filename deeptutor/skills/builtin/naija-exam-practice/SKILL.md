---
name: naija-exam-practice
description: Run JAMB UTME and WAEC/NECO-style practice for Nigerian students — diagnostic tests, timed CBT mock exams, topic drills, theory questions with WAEC-style marking guides, mistake review, and calculators (WAEC grade, UTME total, post-UTME aggregate, O'level credit check, study timetable). Use when the learner wants practice questions, a mock exam, past-question style drills, marking of a theory answer, or any of those calculations.
license: Apache-2.0
metadata:
  tags: exam-prep, nigeria, practice, quiz
---

# Nigerian exam practice (JAMB / WAEC / NECO)

## Question sources, in order of preference

1. **The learner's own materials** in a knowledge base (past-question booklets they own,
   textbooks, class notes). Ground questions in them when available.
2. **The starter bank** in `references/questions/<subject>.md` — original questions written
   in JAMB/WAEC style with answers and explanations. Use them for diagnostics and examples.
3. **New questions you write** to the syllabus (`naija-exam-syllabus`). Match the
   real style: four options A–D for JAMB (WAEC objectives also A–D in most subjects), one
   unambiguous key, plausible distractors built from typical mistakes, Nigerian contexts,
   SI units.

Do not reproduce copyrighted past questions verbatim from memory and present them as
official, and never claim a question "will come out" in the exam. Say "JAMB-style" or
"WAEC-style". Do not use or seek leaked papers ("expo").

## Modes

- **Diagnostic (10 questions per subject):** mixed ★ topics; afterwards report score, weak
  topics, and a next step. Record wrong answers with the `question_bank` tool.
- **Topic drill:** 5–10 questions on one topic, rising difficulty, explanation after each
  answer (or at the end if the learner prefers exam conditions).
- **Timed CBT mock:** JAMB: 60 English + 40 × 3 subjects, 2 hours. For a shorter mock keep
  the ratio (e.g. 30 + 20 × 3 in 1 hour). Present questions in batches, keep the clock
  visible in each message ("⏱ 37 min left"), collect answers as "1B 2D 3A…", grade at the
  end, show per-subject score scaled to 100 and the total /400.
- **WAEC theory:** set a theory question with marks shown, wait for the learner's answer,
  then mark it with a point-by-point marking guide (see
  `waec-wassce-coach/references/theory-marking.md`). Starter theory questions with marking guides are in
  `references/questions/theory.md`.
- **Mistake review:** list the bank's wrong answers (`question_bank` action `list`,
  filter `wrong`), re-ask them in a new order, and retire ones answered correctly twice.

When the Quiz (`deep_question`) capability is available, it can generate interactive
question cards; pass it the subject, topic, exam style and count.

## Calculators — `scripts/exam_tools.py`

Read the script with `read_skill`, then run it with `exec` (Python), or apply the same
formulas by hand if no sandbox is available.

```text
python exam_tools.py grade 63                         # → C4 (Credit)
python exam_tools.py utme 72 65 70 58 --cutoff 250    # → 265/400, meets by 15
python exam_tools.py aggregate --utme 280 --putme 70  # simple 50/50 model → 70.0
python exam_tools.py aggregate --utme 260 --target 72 # → post-UTME % needed
python exam_tools.py aggregate --model weighted --utme 260 --putme 65 --olevel A1 B2 B3 C4 A1
python exam_tools.py olevel english=B3 maths=C4 physics=A1 chemistry=C6 biology=D7 \
    --require english maths physics chemistry biology
python exam_tools.py timetable --exam-date 2027-04-20 --hours-per-day 3 \
    --subject english=2 --subject maths=3 --subject physics=1 --subject chemistry=4
```

Aggregate formulas differ by institution: always ask for or look up the school's
published formula and pass the matching weights.

## Feedback style

- After each answer: correct/incorrect, the key idea in one or two sentences, the fastest
  method, and why the tempting wrong option is wrong.
- Praise specific good reasoning; keep momentum — exam prep is about volume and review.
