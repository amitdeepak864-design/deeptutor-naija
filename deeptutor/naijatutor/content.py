"""Lessons, the admin question bank (CRUD + bulk import) and the exam calendar."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from .access import Caller, audit, record_activity
from .cbt import EXAMS, _premium
from .db import connect, transaction, utc_now
from .settings import load_admin_settings

LETTERS = ("A", "B", "C", "D", "E")
SOURCES = ("original", "licensed", "authorised")
MAX_IMPORT = 2000


class ContentError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


# ── lessons ───────────────────────────────────────────────────────────────


def list_lessons(caller: Caller, subject: str = "") -> list[dict[str, Any]]:
    with connect() as conn:
        premium = _premium(conn, caller)
        sql = "SELECT id, subject, topic, title, exam, is_demo, length(body) AS size FROM nt_lessons WHERE status = 'published'"
        params: list[Any] = []
        if subject:
            sql += " AND subject = ?"
            params.append(subject)
        rows = conn.execute(sql + " ORDER BY subject, title", params).fetchall()
        viewed = {
            r["lesson_id"]
            for r in conn.execute(
                "SELECT lesson_id FROM nt_lesson_views WHERE user_id = ?", (caller.user_id,)
            )
        }
    gate = load_admin_settings()["features"]["premium_lessons"]
    return [
        {
            **dict(r),
            "is_demo": bool(r["is_demo"]),
            "viewed": r["id"] in viewed,
            "locked": bool(gate and not premium and not r["is_demo"]),
        }
        for r in rows
    ]


def get_lesson(caller: Caller, lesson_id: int) -> dict[str, Any]:
    with connect() as conn:
        premium = _premium(conn, caller)
        row = conn.execute(
            "SELECT * FROM nt_lessons WHERE id = ? AND status = 'published'", (lesson_id,)
        ).fetchone()
    if row is None:
        raise ContentError("Lesson not found.", 404)
    if load_admin_settings()["features"]["premium_lessons"] and not premium and not row["is_demo"]:
        raise ContentError(
            "This lesson is part of Premium. Upgrade once for ₦1,500 to unlock every lesson.", 402
        )
    with transaction() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO nt_lesson_views(user_id, lesson_id, viewed_at) VALUES (?, ?, ?)",
            (caller.user_id, lesson_id, utc_now()),
        )
    record_activity(caller.user_id, "lesson", f"Studied: {row['title']}")
    return {**dict(row), "is_demo": bool(row["is_demo"])}


def save_lesson(
    actor: Caller, payload: dict[str, Any], lesson_id: int | None = None
) -> dict[str, Any]:
    title = str(payload.get("title") or "").strip()
    body = str(payload.get("body") or "").strip()
    subject = str(payload.get("subject") or "").strip()
    if not title or not body or not subject:
        raise ContentError("Subject, title and body are required.")
    exam = str(payload.get("exam") or "GENERAL").upper()
    if exam not in EXAMS:
        raise ContentError("Unknown exam.")
    status = str(payload.get("status") or "published")
    if status not in {"draft", "published", "archived"}:
        raise ContentError("Unknown status.")
    values = (
        subject[:80],
        str(payload.get("topic") or "")[:120],
        title[:200],
        body[:200000],
        exam,
        int(bool(payload.get("is_demo"))),
        status,
    )
    now = utc_now()
    with transaction() as conn:
        if lesson_id is None:
            cur = conn.execute(
                "INSERT INTO nt_lessons(subject, topic, title, body, exam, is_demo, status, created_by, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (*values, actor.username, now, now),
            )
            lesson_id = int(cur.lastrowid)
            action = "lesson.created"
        else:
            cur = conn.execute(
                "UPDATE nt_lessons SET subject=?, topic=?, title=?, body=?, exam=?, is_demo=?, status=?, updated_at=? WHERE id=?",
                (*values, now, lesson_id),
            )
            if cur.rowcount == 0:
                raise ContentError("Lesson not found.", 404)
            action = "lesson.updated"
        audit(
            conn,
            actor_id=actor.user_id,
            actor_name=actor.username,
            action=action,
            details={"lesson_id": lesson_id, "title": title},
        )
        row = conn.execute("SELECT * FROM nt_lessons WHERE id = ?", (lesson_id,)).fetchone()
    return dict(row)


# ── question bank ─────────────────────────────────────────────────────────


def _clean_question(payload: dict[str, Any]) -> dict[str, Any]:
    stem = str(payload.get("stem") or "").strip()
    subject = str(payload.get("subject") or "").strip()
    if not stem or not subject:
        raise ContentError("Question text and subject are required.")
    exam = str(payload.get("exam") or "GENERAL").upper().replace("-", "_").replace(" ", "_")
    if exam == "POSTUTME":
        exam = "POST_UTME"
    if exam not in EXAMS:
        raise ContentError(f"Exam must be one of {', '.join(EXAMS)}.")
    raw = payload.get("options")
    if isinstance(raw, list):
        raw = {LETTERS[i]: v for i, v in enumerate(raw[: len(LETTERS)])}
    if not isinstance(raw, dict):
        raw = {letter: payload.get(f"option_{letter.lower()}") for letter in LETTERS}
    options = {
        k.upper(): str(v).strip()
        for k, v in raw.items()
        if str(k).upper() in LETTERS and v is not None and str(v).strip()
    }
    letters = sorted(options)
    if len(options) < 2 or letters != list(LETTERS[: len(letters)]):
        raise ContentError("Give at least two options, lettered A, B, C … without gaps.")
    answer = str(payload.get("answer") or "").strip().upper()
    if answer not in options:
        raise ContentError("The correct answer must be one of the option letters.")
    year_raw = payload.get("year")
    year = None
    if year_raw not in (None, ""):
        try:
            year = int(year_raw)
        except (TypeError, ValueError) as exc:
            raise ContentError("Year must be a number like 2024.") from exc
        if not 1970 <= year <= 2100:
            raise ContentError("Year must be between 1970 and 2100.")
    source = str(payload.get("source") or "original").lower()
    if source not in SOURCES:
        raise ContentError("Source must be original, licensed or authorised.")
    license_note = str(payload.get("license_note") or "").strip()
    if source != "original" and not license_note:
        raise ContentError(
            "Licensed or authorised questions need a licence note (who granted permission)."
        )
    if year is not None and source == "original":
        raise ContentError(
            "A year marks an official past question. Set source to 'licensed' or 'authorised' with a "
            "licence note, or leave the year empty for original questions."
        )
    image_url = str(payload.get("image_url") or "").strip()
    if image_url and not (image_url.startswith("https://") or image_url.startswith("/")):
        raise ContentError("Image URL must start with https:// or /.")
    try:
        difficulty = int(payload.get("difficulty") or 2)
    except (TypeError, ValueError):
        difficulty = 2
    status = str(payload.get("status") or "published")
    if status not in {"draft", "published", "archived"}:
        raise ContentError("Status must be draft, published or archived.")
    return {
        "exam": exam,
        "subject": subject[:80],
        "topic": str(payload.get("topic") or "").strip()[:120],
        "year": year,
        "stem": stem[:8000],
        "image_url": image_url[:500],
        "options": json.dumps(options),
        "answer": answer,
        "explanation": str(payload.get("explanation") or "").strip()[:8000],
        "difficulty": max(1, min(difficulty, 5)),
        "is_demo": int(bool(payload.get("is_demo"))),
        "status": status,
        "source": source,
        "license_note": license_note[:500],
    }


_Q_COLS = (
    "exam",
    "subject",
    "topic",
    "year",
    "stem",
    "image_url",
    "options",
    "answer",
    "explanation",
    "difficulty",
    "is_demo",
    "status",
    "source",
    "license_note",
)


def admin_list_questions(
    *,
    exam: str = "",
    subject: str = "",
    topic: str = "",
    q: str = "",
    status: str = "",
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    clauses, params = ["1=1"], []
    for col, val in (
        ("exam", exam.upper()),
        ("subject", subject),
        ("topic", topic),
        ("status", status),
    ):
        if val:
            clauses.append(f"{col} = ?")
            params.append(val)
    if q:
        clauses.append("stem LIKE ?")
        params.append(f"%{q}%")
    where = " AND ".join(clauses)
    page_size = max(1, min(page_size, 200))
    with connect() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS n FROM nt_questions WHERE {where}", params
        ).fetchone()["n"]
        rows = conn.execute(
            f"SELECT * FROM nt_questions WHERE {where} ORDER BY id DESC LIMIT ? OFFSET ?",
            [*params, page_size, (max(page, 1) - 1) * page_size],
        ).fetchall()
    return {
        "total": total,
        "page": page,
        "items": [
            {**dict(r), "options": json.loads(r["options"]), "is_demo": bool(r["is_demo"])}
            for r in rows
        ],
    }


def admin_save_question(
    actor: Caller, payload: dict[str, Any], question_id: int | None = None
) -> dict[str, Any]:
    clean = _clean_question(payload)
    now = utc_now()
    with transaction() as conn:
        if question_id is None:
            cur = conn.execute(
                f"INSERT INTO nt_questions({', '.join(_Q_COLS)}, created_by, created_at, updated_at) "
                f"VALUES ({', '.join('?' * len(_Q_COLS))}, ?, ?, ?)",
                (*[clean[c] for c in _Q_COLS], actor.username, now, now),
            )
            question_id = int(cur.lastrowid)
            action = "question.created"
        else:
            cur = conn.execute(
                f"UPDATE nt_questions SET {', '.join(f'{c} = ?' for c in _Q_COLS)}, updated_at = ? WHERE id = ?",
                (*[clean[c] for c in _Q_COLS], now, question_id),
            )
            if cur.rowcount == 0:
                raise ContentError("Question not found.", 404)
            action = "question.updated"
        audit(
            conn,
            actor_id=actor.user_id,
            actor_name=actor.username,
            action=action,
            details={"question_id": question_id},
        )
        row = conn.execute("SELECT * FROM nt_questions WHERE id = ?", (question_id,)).fetchone()
    return {**dict(row), "options": json.loads(row["options"]), "is_demo": bool(row["is_demo"])}


def admin_delete_question(actor: Caller, question_id: int) -> dict[str, Any]:
    """Questions used in attempts are archived (history stays reviewable); others are deleted."""
    with transaction() as conn:
        if not conn.execute("SELECT 1 FROM nt_questions WHERE id = ?", (question_id,)).fetchone():
            raise ContentError("Question not found.", 404)
        used = any(
            question_id in json.loads(r["question_ids"])
            for r in conn.execute("SELECT question_ids FROM nt_cbt_attempts")
        )
        if used:
            conn.execute(
                "UPDATE nt_questions SET status = 'archived', updated_at = ? WHERE id = ?",
                (utc_now(), question_id),
            )
            outcome = "archived"
        else:
            conn.execute("DELETE FROM nt_saved_questions WHERE question_id = ?", (question_id,))
            conn.execute("DELETE FROM nt_questions WHERE id = ?", (question_id,))
            outcome = "deleted"
        audit(
            conn,
            actor_id=actor.user_id,
            actor_name=actor.username,
            action=f"question.{outcome}",
            details={"question_id": question_id},
        )
    return {"id": question_id, "outcome": outcome}


def admin_import_questions(
    actor: Caller, *, content: str, fmt: str, dry_run: bool = False
) -> dict[str, Any]:
    """Bulk import from JSON (list of objects) or CSV.

    CSV columns: exam, subject, topic, year, stem, option_a … option_e, answer,
    explanation, image_url, difficulty, is_demo, source, license_note, status.
    All rows are validated first; nothing is written if any row is invalid.
    """
    fmt = fmt.lower()
    try:
        if fmt == "json":
            rows = json.loads(content)
            if isinstance(rows, dict):
                rows = rows.get("questions", [])
        elif fmt == "csv":
            rows = list(csv.DictReader(io.StringIO(content)))
            for r in rows:
                r["is_demo"] = str(r.get("is_demo") or "").strip().lower() in {"1", "true", "yes"}
        else:
            raise ContentError("Format must be json or csv.")
    except (json.JSONDecodeError, csv.Error) as exc:
        raise ContentError(f"Could not read the file: {exc}") from exc
    if not isinstance(rows, list) or not rows:
        raise ContentError("No questions found in the file.")
    if len(rows) > MAX_IMPORT:
        raise ContentError(f"Import at most {MAX_IMPORT} questions at a time.")
    cleaned, errors = [], []
    for i, row in enumerate(rows, start=1):
        try:
            if not isinstance(row, dict):
                raise ContentError("each item must be an object")
            cleaned.append(_clean_question(row))
        except ContentError as exc:
            errors.append({"row": i, "error": str(exc)})
    if errors:
        return {"imported": 0, "valid": len(cleaned), "errors": errors[:100], "dry_run": dry_run}
    if dry_run:
        return {"imported": 0, "valid": len(cleaned), "errors": [], "dry_run": True}
    now = utc_now()
    with transaction() as conn:
        for clean in cleaned:
            conn.execute(
                f"INSERT INTO nt_questions({', '.join(_Q_COLS)}, created_by, created_at, updated_at) "
                f"VALUES ({', '.join('?' * len(_Q_COLS))}, ?, ?, ?)",
                (*[clean[c] for c in _Q_COLS], actor.username, now, now),
            )
        audit(
            conn,
            actor_id=actor.user_id,
            actor_name=actor.username,
            action="question.imported",
            details={"count": len(cleaned), "format": fmt},
        )
    return {"imported": len(cleaned), "valid": len(cleaned), "errors": [], "dry_run": False}


# ── exam calendar ─────────────────────────────────────────────────────────


def exam_calendar() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, exam, title, starts_on, ends_on, details, source_url, confirmed, updated_at "
            "FROM nt_exam_events ORDER BY CASE WHEN starts_on = '' THEN 1 ELSE 0 END, starts_on DESC"
        ).fetchall()
    return [{**dict(r), "confirmed": bool(r["confirmed"])} for r in rows]


def save_exam_event(
    actor: Caller, payload: dict[str, Any], event_id: int | None = None
) -> dict[str, Any]:
    title = str(payload.get("title") or "").strip()
    exam = str(payload.get("exam") or "").upper()
    if not title or exam not in EXAMS:
        raise ContentError("Exam and title are required.")
    for key in ("starts_on", "ends_on"):
        value = str(payload.get(key) or "")
        if value and not (len(value) == 10 and value[4] == "-" and value[7] == "-"):
            raise ContentError(f"{key} must be a date like 2027-04-20.")
    source_url = str(payload.get("source_url") or "").strip()
    if source_url and not source_url.startswith("https://"):
        raise ContentError("Source link must start with https://")
    values = (
        exam,
        title[:200],
        str(payload.get("starts_on") or ""),
        str(payload.get("ends_on") or ""),
        str(payload.get("details") or "")[:2000],
        source_url[:300],
        int(bool(payload.get("confirmed"))),
        actor.username,
        utc_now(),
    )
    with transaction() as conn:
        if event_id is None:
            cur = conn.execute(
                "INSERT INTO nt_exam_events(exam, title, starts_on, ends_on, details, source_url, confirmed, "
                "updated_by, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                values,
            )
            event_id = int(cur.lastrowid)
        else:
            cur = conn.execute(
                "UPDATE nt_exam_events SET exam=?, title=?, starts_on=?, ends_on=?, details=?, source_url=?, "
                "confirmed=?, updated_by=?, updated_at=? WHERE id=?",
                (*values, event_id),
            )
            if cur.rowcount == 0:
                raise ContentError("Event not found.", 404)
        audit(
            conn,
            actor_id=actor.user_id,
            actor_name=actor.username,
            action="exam_event.saved",
            details={"event_id": event_id, "title": title},
        )
    return {"id": event_id}


def delete_exam_event(actor: Caller, event_id: int) -> None:
    with transaction() as conn:
        conn.execute("DELETE FROM nt_exam_events WHERE id = ?", (event_id,))
        audit(
            conn,
            actor_id=actor.user_id,
            actor_name=actor.username,
            action="exam_event.deleted",
            details={"event_id": event_id},
        )
