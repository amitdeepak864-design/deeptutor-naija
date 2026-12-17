# Post-UTME screening, aggregates and JAMB CAPS

## Post-UTME / screening

After the UTME, institutions run their own screening: a CBT test, a document screening
(O'level grades + UTME score only), or both. Only candidates who scored at least the
institution's own cut-off and chose it as first choice (or applied for change) are
invited. Fees and dates are announced on each institution's portal.

## Aggregate score models

Every institution publishes its own formula. Common patterns (use the right one for the
school; ask the learner for the school's published formula):

1. **UTME + post-UTME, 50/50:** `aggregate = UTME/8 + post_UTME_percent/2` (out of 100).
   Example: UTME 280, post-UTME 70% → 35 + 35 = 70.
2. **UTME + post-UTME + O'level:** e.g. UTME 50%, post-UTME 30%, O'level 20%, with each O'level
   grade converted to points (a typical scale: A1=4, B2=3.6, B3=3.2, C4=2.8, C5=2.4, C6=2
   for the five relevant subjects — schools differ).
3. **UTME + O'level only** (no post-UTME test): e.g. UTME/8 (max 50) plus O'level points
   scaled to 50.

`naija-exam-practice/scripts/exam_tools.py aggregate` implements models 1–3 with
configurable weights and also solves for the post-UTME score needed for a target.

## JAMB CAPS (Central Admissions Processing System)

- Log in on the JAMB e-Facility portal → "Check Admission Status" → CAPS.
- Statuses include "Admission in progress", "Not admitted", and an offer to accept or
  reject. Accepting is final for that admission year.
- Make sure O'level results are uploaded and the biodata is correct (state of origin,
  date of birth) — errors delay admission.
- After acceptance, print the JAMB admission letter and do the institution's clearance.

## Direct Entry (DE)

Admission into 200 level with A-level/IJMB/JUPEB results, ND (upper credit or as
specified), NCE, or equivalent. DE candidates register through JAMB but do not write the
UTME. Requirements per course are in the JAMB brochure.
