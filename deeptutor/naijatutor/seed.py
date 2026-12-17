"""Seed starter content: original CBT questions, lessons and the exam calendar.

Idempotent: each seeded row carries a ``seed_key`` and is inserted with
``INSERT OR IGNORE``, so admins can edit or archive seeded rows and re-seeding
never overwrites their changes.

Sources are the built-in Nigerian exam skills shipped with the app:
original JAMB/WAEC-*style* questions (not copied past questions) and syllabus
maps written for this project.
"""

from __future__ import annotations

import json
from pathlib import Path
import re

from deeptutor.services.skill.service import BUILTIN_SKILLS_ROOT

from .db import utc_now

QUESTIONS_DIR = BUILTIN_SKILLS_ROOT / "naija-exam-practice" / "references" / "questions"
SYLLABUS_DIR = BUILTIN_SKILLS_ROOT / "naija-exam-syllabus" / "references"

SUBJECT_NAMES = {
    "use-of-english": "English Language",
    "mathematics": "Mathematics",
    "physics": "Physics",
    "chemistry": "Chemistry",
    "biology": "Biology",
    "economics": "Economics",
    "government": "Government",
    "literature-in-english": "Literature in English",
    "commerce": "Commerce",
    "geography": "Geography",
    "accounting": "Financial Accounting",
    "agricultural-science": "Agricultural Science",
    "further-mathematics": "Further Mathematics",
    "civic-education": "Civic Education",
    "crs-irs": "CRS / IRS",
    "history": "History",
    "computer-studies": "Computer Studies",
}
# Subjects whose seeded questions are open to demo accounts.
DEMO_SUBJECTS = {"English Language", "Mathematics", "Physics", "Biology", "Economics"}

_BLOCK_RE = re.compile(r"^### Q(\d+) · (.+)$", re.M)
_OPTION_RE = re.compile(r"(?:^|\s)([A-E])\. (.+?)(?=\s[A-E]\. |$)")
_ANSWER_RE = re.compile(r"^\*\*Answer:\*\* ([A-E])(?:\.| — (.*))?$", re.M)


def parse_question_file(path: Path) -> list[dict]:
    """Parse the skill's question markdown into structured questions."""
    text = path.read_text(encoding="utf-8")
    parts = _BLOCK_RE.split(text)
    out: list[dict] = []
    # split → [preamble, num, topic, body, num, topic, body, ...]
    for i in range(1, len(parts), 3):
        number, topic, body = parts[i], parts[i + 1].strip(), parts[i + 2]
        answer = _ANSWER_RE.search(body)
        if not answer:
            continue
        lines = [ln for ln in body[: answer.start()].strip().splitlines() if ln.strip()]
        option_line = next((ln for ln in reversed(lines) if ln.startswith("A. ")), "")
        options = {m.group(1): m.group(2).strip() for m in _OPTION_RE.finditer(option_line)}
        stem = "\n".join(ln for ln in lines if ln is not option_line).strip()
        if len(options) < 2 or not stem:
            continue
        out.append(
            {
                "number": int(number),
                "topic": topic,
                "stem": stem,
                "options": options,
                "answer": answer.group(1),
                "explanation": (answer.group(2) or "").strip(),
            }
        )
    return out


EXAM_EVENTS = [
    {
        "seed_key": "utme-2026",
        "exam": "JAMB",
        "title": "2026 UTME",
        "starts_on": "2026-04-16",
        "ends_on": "2026-04-25",
        "details": "Registration ran 26 Jan – 28 Feb 2026. Fee ₦7,200 (₦8,700 with optional mock).",
        "source_url": "https://www.jamb.gov.ng",
        "confirmed": 1,
    },
    {
        "seed_key": "utme-2027",
        "exam": "JAMB",
        "title": "2027 UTME (dates to be announced)",
        "starts_on": "",
        "ends_on": "",
        "details": "Prescribed reading text: 'Wounds to Wings' by Samuel Adekoya. Registration and exam "
        "dates were not yet confirmed by JAMB as of December 2026 — update here when announced.",
        "source_url": "https://www.jamb.gov.ng",
        "confirmed": 0,
    },
    {
        "seed_key": "cutoff-2026",
        "exam": "JAMB",
        "title": "2026/2027 national minimum UTME scores",
        "starts_on": "2026-05-11",
        "ends_on": "",
        "details": "150 for universities, 100 for polytechnics (policy meeting, 11 May 2026). Institutions set higher cut-offs.",
        "source_url": "https://www.jamb.gov.ng",
        "confirmed": 1,
    },
    {
        "seed_key": "wassce-2027",
        "exam": "WAEC",
        "title": "WASSCE for School Candidates 2027 (May/June)",
        "starts_on": "",
        "ends_on": "",
        "details": "Usually runs in May/June. Add the official timetable dates from waecnigeria.org when released.",
        "source_url": "https://www.waecnigeria.org",
        "confirmed": 0,
    },
    {
        "seed_key": "neco-2027",
        "exam": "NECO",
        "title": "NECO SSCE Internal 2027 (June/July)",
        "starts_on": "",
        "ends_on": "",
        "details": "Usually runs in June/July. Add the official dates from neco.gov.ng when released.",
        "source_url": "https://neco.gov.ng",
        "confirmed": 0,
    },
]

GUIDE_LESSONS = [
    (
        "jamb-utme-coach/references/exam-facts.md",
        "JAMB",
        "Use of English",
        "JAMB UTME: facts, fees and registration",
        True,
    ),
    (
        "jamb-utme-coach/references/cbt-strategy.md",
        "JAMB",
        "Exam skills",
        "UTME CBT strategy: time, order and option elimination",
        True,
    ),
    (
        "waec-wassce-coach/references/grading.md",
        "WAEC",
        "Exam skills",
        "WASSCE/SSCE grades, credits and results",
        True,
    ),
    (
        "waec-wassce-coach/references/paper-structure.md",
        "WAEC",
        "Exam skills",
        "WASSCE paper structures by subject",
        False,
    ),
    (
        "waec-wassce-coach/references/theory-marking.md",
        "WAEC",
        "Exam skills",
        "How examiners mark theory answers",
        False,
    ),
    (
        "waec-wassce-coach/references/practicals.md",
        "WAEC",
        "Exam skills",
        "Science practicals and alternative to practical",
        False,
    ),
    (
        "naija-admission-planner/references/subject-combinations.md",
        "JAMB",
        "Admission",
        "Course requirements and UTME subject combinations",
        True,
    ),
    (
        "naija-admission-planner/references/aggregate-and-caps.md",
        "POST_UTME",
        "Admission",
        "Post-UTME, aggregates and JAMB CAPS",
        False,
    ),
]


def seed_defaults() -> None:
    """Insert starter content once. Safe to call on every start."""
    from .db import connect

    now = utc_now()
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            if QUESTIONS_DIR.is_dir():
                for path in sorted(QUESTIONS_DIR.glob("*.md")):
                    if path.stem not in SUBJECT_NAMES:
                        continue
                    subject = SUBJECT_NAMES[path.stem]
                    for q in parse_question_file(path):
                        conn.execute(
                            "INSERT OR IGNORE INTO nt_questions(exam, subject, topic, year, stem, image_url, options, "
                            "answer, explanation, difficulty, is_demo, status, source, license_note, seed_key, "
                            "created_by, created_at, updated_at) VALUES ('GENERAL', ?, ?, NULL, ?, '', ?, ?, ?, 2, ?, "
                            "'published', 'original', 'Original NaijaTutor AI question (Apache-2.0)', ?, 'seed', ?, ?)",
                            (
                                subject,
                                q["topic"],
                                q["stem"],
                                json.dumps(q["options"]),
                                q["answer"],
                                q["explanation"],
                                int(subject in DEMO_SUBJECTS),
                                f"q:{path.stem}:{q['number']}",
                                now,
                                now,
                            ),
                        )
            for rel, exam, subject, title, demo in GUIDE_LESSONS:
                src = BUILTIN_SKILLS_ROOT / rel
                if src.is_file():
                    conn.execute(
                        "INSERT OR IGNORE INTO nt_lessons(subject, topic, title, body, exam, is_demo, status, seed_key, "
                        "created_by, created_at, updated_at) VALUES (?, '', ?, ?, ?, ?, 'published', ?, 'seed', ?, ?)",
                        (
                            subject,
                            title,
                            src.read_text(encoding="utf-8"),
                            exam,
                            int(demo),
                            f"lesson:{rel}",
                            now,
                            now,
                        ),
                    )
            if SYLLABUS_DIR.is_dir():
                for path in sorted(SYLLABUS_DIR.glob("*.md")):
                    if path.stem not in SUBJECT_NAMES:
                        continue
                    subject = SUBJECT_NAMES[path.stem]
                    conn.execute(
                        "INSERT OR IGNORE INTO nt_lessons(subject, topic, title, body, exam, is_demo, status, seed_key, "
                        "created_by, created_at, updated_at) VALUES (?, 'Syllabus', ?, ?, 'GENERAL', ?, 'published', ?, 'seed', ?, ?)",
                        (
                            subject,
                            f"{subject}: syllabus map and high-yield topics",
                            path.read_text(encoding="utf-8"),
                            int(subject in {"English Language", "Mathematics"}),
                            f"syllabus:{path.stem}",
                            now,
                            now,
                        ),
                    )
            for ev in EXAM_EVENTS:
                conn.execute(
                    "INSERT OR IGNORE INTO nt_exam_events(exam, title, starts_on, ends_on, details, source_url, "
                    "confirmed, seed_key, updated_by, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'seed', ?)",
                    (
                        ev["exam"],
                        ev["title"],
                        ev["starts_on"],
                        ev["ends_on"],
                        ev["details"],
                        ev["source_url"],
                        ev["confirmed"],
                        ev["seed_key"],
                        now,
                    ),
                )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
