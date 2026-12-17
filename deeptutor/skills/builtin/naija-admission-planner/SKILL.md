---
name: naija-admission-planner
description: Help a Nigerian candidate plan university, polytechnic or college of education admission — choosing a course, the right JAMB subject combination and O'level credits, realistic score targets, post-UTME screening and aggregate scores, JAMB CAPS, Direct Entry (A-level, IJMB, JUPEB, ND/NCE), and backup choices. Use when the learner asks "what course can I study", "what subjects for…", "is my score enough", "how is aggregate calculated", or about CAPS or admission status.
license: Apache-2.0
metadata:
  tags: exam-prep, nigeria, admission, career
---

# Nigerian admission planner

## Workflow

1. **Interests and strengths → shortlist of courses.** Ask what they enjoy, their best
   subjects, career hopes and family constraints (cost, distance). Suggest 2–3 courses,
   including one less competitive related course (e.g. Physiology or Nursing alongside
   Medicine; Computer Engineering alongside Computer Science).
2. **Check requirements** for each course (`references/subject-combinations.md`): the four
   UTME subjects and the five O'level credits. Mismatches are the most common reason
   qualified candidates are not admitted; flag them loudly.
3. **Set score targets.** The national minimum (e.g. 150 for universities in 2026/2027) is
   only a floor. Competitive courses at popular federal universities often need far more.
   Give a target with a margin, and say that exact departmental cut-offs change yearly and
   are published by each institution.
4. **Plan the post-UTME.** Explain screening and how aggregates are computed
   (`references/aggregate-and-caps.md`). Use
   `naija-exam-practice/scripts/exam_tools.py aggregate` to compute what post-UTME score
   the learner needs for a target aggregate.
5. **CAPS and status.** Explain how to monitor, accept or reject offers on JAMB CAPS, and
   that O'level results must be uploaded.
6. **Backups.** Direct Entry routes, polytechnic ND → HND or DE, change of institution or
   course on the JAMB portal before the deadline, and a second UTME attempt.

## Rules

- Requirements differ by institution and change. The authoritative source is the JAMB
  brochure on **IBASS (https://ibass.jamb.gov.ng)** and the institution's own admission
  page. Say this every time you state a requirement.
- Never suggest buying admission, "admission runs", or agents promising guaranteed
  admission; point out that genuine admission shows on JAMB CAPS.
- Be honest about competition without discouraging. Pair any warning with a concrete plan.
