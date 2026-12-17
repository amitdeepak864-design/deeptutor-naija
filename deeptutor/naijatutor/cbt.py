"""CBT engine: start, autosave, practice-mode checking, grading, review, analytics.

All grading is server-side; correct answers never reach the client for an
exam-mode attempt until it is submitted. The server owns the clock: each
attempt has a ``deadline_at`` and late saves are rejected; an attempt read
after its deadline is submitted automatically.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import random
import secrets
from typing import Any

from .access import Caller, QuotaExceeded, consume, record_activity
from .db import connect, transaction, utc_now
from .settings import load_admin_settings

EXAMS = {
    "JAMB": "JAMB UTME",
    "WAEC": "WAEC WASSCE",
    "NECO": "NECO SSCE",
    "POST_UTME": "Post-UTME",
    "GENERAL": "General practice",
}
MODES = ("practice", "exam")
SAVE_GRACE_SECONDS = 30
PRACTICE_WINDOW_HOURS = 24
# Default exam-mode time per question: the UTME gives ~40 s (180 questions / 2 h).
SECONDS_PER_QUESTION = 40


class CBTError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def _premium(conn, caller: Caller) -> bool:
    if caller.is_admin:
        return True
    return bool(
        conn.execute(
            "SELECT 1 FROM nt_entitlements WHERE user_id = ? AND status = 'active'",
            (caller.user_id,),
        ).fetchone()
    )


def _exam_filter(exam: str) -> tuple[str, list[Any]]:
    # Questions tagged GENERAL follow the shared SS curriculum and appear under every exam.
    if exam == "GENERAL":
        return "1=1", []
    return "exam IN (?, 'GENERAL')", [exam]


# ── catalogue ─────────────────────────────────────────────────────────────


def catalog(caller: Caller) -> dict[str, Any]:
    with connect() as conn:
        premium = _premium(conn, caller)
        demo_clause = "" if premium else " AND is_demo = 1"
        rows = conn.execute(
            "SELECT exam, subject, topic, year, is_demo, COUNT(*) AS n FROM nt_questions "
            "WHERE status = 'published' GROUP BY exam, subject, topic, year, is_demo"
        ).fetchall()
    exams: dict[str, dict[str, Any]] = {
        code: {"code": code, "name": name, "subjects": {}} for code, name in EXAMS.items()
    }
    for r in rows:
        targets = list(EXAMS) if r["exam"] == "GENERAL" else [r["exam"]]
        for code in targets:
            subj = exams[code]["subjects"].setdefault(
                r["subject"],
                {"name": r["subject"], "total": 0, "available": 0, "topics": {}, "years": set()},
            )
            subj["total"] += r["n"]
            available = r["n"] if (premium or r["is_demo"]) else 0
            subj["available"] += available
            if r["topic"]:
                t = subj["topics"].setdefault(
                    r["topic"], {"name": r["topic"], "total": 0, "available": 0}
                )
                t["total"] += r["n"]
                t["available"] += available
            if r["year"]:
                subj["years"].add(int(r["year"]))
    out = []
    for exam in exams.values():
        subjects = []
        for s in sorted(exam["subjects"].values(), key=lambda x: x["name"]):
            subjects.append(
                {
                    "name": s["name"],
                    "total": s["total"],
                    "available": s["available"],
                    "locked": s["available"] == 0,
                    "topics": sorted(s["topics"].values(), key=lambda x: x["name"]),
                    "years": sorted(s["years"], reverse=True),
                }
            )
        out.append({"code": exam["code"], "name": exam["name"], "subjects": subjects})
    settings = load_admin_settings()
    limits = settings["premium" if premium else "demo"]
    return {
        "plan": "premium" if premium else "demo",
        "exams": out,
        "modes": list(MODES),
        "max_questions_per_attempt": limits["cbt_max_questions_per_attempt"],
        "seconds_per_question": SECONDS_PER_QUESTION,
    }


# ── attempts ──────────────────────────────────────────────────────────────


def start_attempt(
    caller: Caller,
    *,
    exam: str,
    subjects: list[str],
    mode: str,
    count: int,
    topic: str = "",
    year: int | None = None,
    duration_minutes: int | None = None,
) -> dict[str, Any]:
    exam = exam.upper()
    if exam not in EXAMS:
        raise CBTError("Choose an examination: JAMB, WAEC, NECO, POST_UTME or GENERAL.")
    if mode not in MODES:
        raise CBTError("Mode must be 'practice' or 'exam'.")
    subjects = [s.strip() for s in subjects if s and s.strip()][:4]
    if not subjects:
        raise CBTError("Choose at least one subject (up to four).")
    if topic and len(subjects) != 1:
        raise CBTError("A topic can only be chosen with a single subject.")
    settings = load_admin_settings()
    with connect() as conn:
        premium = _premium(conn, caller)
        limits = settings["premium" if premium else "demo"]
        max_q = int(limits["cbt_max_questions_per_attempt"])
        if not 1 <= count <= max_q:
            raise CBTError(
                f"Choose between 1 and {max_q} questions."
                + ("" if premium else " Premium allows full-length mocks of up to 180 questions."),
                402 if not premium and count > max_q else 400,
            )
        if not premium:
            attempts = conn.execute(
                "SELECT COUNT(*) AS n FROM nt_cbt_attempts WHERE user_id = ?", (caller.user_id,)
            ).fetchone()["n"]
            if attempts >= settings["demo"]["cbt_attempts_total"]:
                raise CBTError(
                    f"Your free demo includes {settings['demo']['cbt_attempts_total']} CBT attempts and you have "
                    "used them. Upgrade to Premium (₦1,500, one-time) for unlimited mock exams.",
                    402,
                )
        where, params = _exam_filter(exam)
        base = f"SELECT id, subject FROM nt_questions WHERE status = 'published' AND {where}"
        if not premium:
            base += " AND is_demo = 1"
        if topic:
            base += " AND topic = ?"
            params = [*params, topic]
        if year is not None:
            base += " AND year = ?"
            params = [*params, int(year)]
        pools: dict[str, list[int]] = {}
        for subject in subjects:
            rows = conn.execute(base + " AND subject = ?", [*params, subject]).fetchall()
            pools[subject] = [int(r["id"]) for r in rows]
    if not any(pools.values()):
        raise CBTError(
            "No questions are available for that selection yet."
            + ("" if premium else " Demo accounts can practise the subjects marked 'Free'."),
            404,
        )
    rng = random.SystemRandom()
    for pool in pools.values():
        rng.shuffle(pool)
    # Share questions evenly across subjects, then top up from subjects with spare questions.
    chosen: list[int] = []
    per = max(count // len(subjects), 1)
    for subject in subjects:
        chosen.extend(pools[subject][:per])
        pools[subject] = pools[subject][per:]
    spare = [qid for pool in pools.values() for qid in pool]
    rng.shuffle(spare)
    chosen.extend(spare[: max(count - len(chosen), 0)])
    chosen = chosen[:count]
    # Keep subjects together, the way the UTME presents them.
    order = {s: i for i, s in enumerate(subjects)}
    with connect() as conn:
        subj_of = {
            int(r["id"]): r["subject"]
            for r in conn.execute(
                f"SELECT id, subject FROM nt_questions WHERE id IN ({','.join('?' * len(chosen))})",
                chosen,
            )
        }
    chosen.sort(key=lambda q: order.get(subj_of[q], 99))

    try:
        consume(caller, "cbt_question", len(chosen))
    except QuotaExceeded as exc:
        raise CBTError(str(exc), 402 if exc.upgrade else 429) from exc

    now = _now()
    if mode == "exam":
        minutes = duration_minutes or max(1, round(len(chosen) * SECONDS_PER_QUESTION / 60))
        if not 1 <= minutes <= 300:
            raise CBTError("Duration must be between 1 and 300 minutes.")
        duration = minutes * 60
    else:
        duration = PRACTICE_WINDOW_HOURS * 3600
    attempt_id = f"cbt_{secrets.token_hex(10)}"
    with transaction() as conn:
        conn.execute(
            "INSERT INTO nt_cbt_attempts(id, user_id, exam, mode, status, subjects, topic, year, question_ids, "
            "answers, flags, current_index, duration_seconds, started_at, deadline_at, total) "
            "VALUES (?, ?, ?, ?, 'in_progress', ?, ?, ?, ?, '{}', '[]', 0, ?, ?, ?, ?)",
            (
                attempt_id,
                caller.user_id,
                exam,
                mode,
                json.dumps(subjects),
                topic,
                year,
                json.dumps(chosen),
                duration,
                _iso(now),
                _iso(now + timedelta(seconds=duration)),
                len(chosen),
            ),
        )
    record_activity(
        caller.user_id,
        "cbt_started",
        f"Started {EXAMS[exam]} {mode} — {', '.join(subjects)} ({len(chosen)} questions)",
    )
    return get_attempt(caller, attempt_id)


def _load_attempt(conn, caller: Caller, attempt_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM nt_cbt_attempts WHERE id = ?", (attempt_id,)).fetchone()
    if row is None or (row["user_id"] != caller.user_id and not caller.is_admin):
        raise CBTError("Attempt not found.", 404)
    return dict(row)


def _questions(conn, ids: list[int]) -> dict[int, dict[str, Any]]:
    if not ids:
        return {}
    rows = conn.execute(
        f"SELECT * FROM nt_questions WHERE id IN ({','.join('?' * len(ids))})", ids
    ).fetchall()
    return {int(r["id"]): dict(r) for r in rows}


def _public_question(q: dict[str, Any], number: int, *, reveal: bool) -> dict[str, Any]:
    item = {
        "id": q["id"],
        "number": number,
        "subject": q["subject"],
        "topic": q["topic"],
        "year": q["year"],
        "stem": q["stem"],
        "image_url": q["image_url"],
        "options": json.loads(q["options"]),
    }
    if reveal:
        item["answer"] = q["answer"]
        item["explanation"] = q["explanation"]
    return item


def get_attempt(caller: Caller, attempt_id: str) -> dict[str, Any]:
    with connect() as conn:
        att = _load_attempt(conn, caller, attempt_id)
    if att["status"] == "in_progress" and _now() > _parse(att["deadline_at"]) + timedelta(
        seconds=SAVE_GRACE_SECONDS
    ):
        return submit_attempt(caller, attempt_id, auto=True)
    with connect() as conn:
        ids = json.loads(att["question_ids"])
        qs = _questions(conn, ids)
    result = json.loads(att["result"] or "{}")
    checked = set(result.get("checked", []))
    submitted = att["status"] == "submitted"
    questions = [
        _public_question(qs[qid], i + 1, reveal=submitted or qid in checked)
        for i, qid in enumerate(ids)
        if qid in qs
    ]
    return {
        "id": att["id"],
        "exam": att["exam"],
        "exam_name": EXAMS.get(att["exam"], att["exam"]),
        "mode": att["mode"],
        "status": att["status"],
        "subjects": json.loads(att["subjects"]),
        "topic": att["topic"],
        "year": att["year"],
        "started_at": att["started_at"],
        "deadline_at": att["deadline_at"],
        "server_time": _iso(_now()),
        "remaining_seconds": max(int((_parse(att["deadline_at"]) - _now()).total_seconds()), 0),
        "total": att["total"],
        "answers": json.loads(att["answers"]),
        "flags": json.loads(att["flags"]),
        "checked": sorted(checked),
        "current_index": att["current_index"],
        "questions": questions,
        "result": _result_summary(att, result) if submitted else None,
    }


def save_progress(
    caller: Caller,
    attempt_id: str,
    *,
    answers: dict[str, str] | None = None,
    flags: list[int] | None = None,
    current_index: int | None = None,
) -> dict[str, Any]:
    """Merge answers/flags. Idempotent, so a client can safely resend after a network drop."""
    with transaction() as conn:
        att = _load_attempt(conn, caller, attempt_id)
        if att["status"] != "in_progress":
            raise CBTError("This attempt has already been submitted.", 409)
        if _now() > _parse(att["deadline_at"]) + timedelta(seconds=SAVE_GRACE_SECONDS):
            raise CBTError("Time is up for this attempt.", 409)
        ids = set(json.loads(att["question_ids"]))
        qs = _questions(conn, list(ids))
        stored = json.loads(att["answers"])
        checked = set(json.loads(att["result"] or "{}").get("checked", []))
        for key, value in (answers or {}).items():
            try:
                qid = int(key)
            except (TypeError, ValueError):
                continue
            if qid not in ids or qid in checked:
                continue  # practice answers lock once checked
            if value in (None, ""):
                stored.pop(str(qid), None)
                continue
            letter = str(value).upper()
            if letter in json.loads(qs[qid]["options"]):
                stored[str(qid)] = letter
        new_flags = (
            json.loads(att["flags"])
            if flags is None
            else sorted({int(f) for f in flags if int(f) in ids})
        )
        index = (
            att["current_index"]
            if current_index is None
            else max(0, min(int(current_index), att["total"] - 1))
        )
        conn.execute(
            "UPDATE nt_cbt_attempts SET answers = ?, flags = ?, current_index = ? WHERE id = ?",
            (json.dumps(stored), json.dumps(new_flags), index, attempt_id),
        )
    return {
        "saved": True,
        "answers": stored,
        "flags": new_flags,
        "current_index": index,
        "saved_at": utc_now(),
    }


def check_answer(caller: Caller, attempt_id: str, question_id: int) -> dict[str, Any]:
    """Practice mode: reveal the answer and explanation for one answered question."""
    with transaction() as conn:
        att = _load_attempt(conn, caller, attempt_id)
        if att["mode"] != "practice":
            raise CBTError("Answers are shown after submission in exam mode.", 403)
        if att["status"] != "in_progress":
            raise CBTError("This attempt has already been submitted.", 409)
        if question_id not in json.loads(att["question_ids"]):
            raise CBTError("Question not in this attempt.", 404)
        answers = json.loads(att["answers"])
        if str(question_id) not in answers:
            raise CBTError("Choose an answer first.")
        result = json.loads(att["result"] or "{}")
        checked = set(result.get("checked", []))
        checked.add(question_id)
        result["checked"] = sorted(checked)
        conn.execute(
            "UPDATE nt_cbt_attempts SET result = ? WHERE id = ?", (json.dumps(result), attempt_id)
        )
        q = _questions(conn, [question_id])[question_id]
    return {
        "question_id": question_id,
        "your_answer": answers[str(question_id)],
        "answer": q["answer"],
        "correct": answers[str(question_id)] == q["answer"],
        "explanation": q["explanation"],
    }


def submit_attempt(caller: Caller, attempt_id: str, *, auto: bool = False) -> dict[str, Any]:
    with transaction() as conn:
        att = _load_attempt(conn, caller, attempt_id)
        if att["status"] == "submitted":
            pass
        else:
            ids = json.loads(att["question_ids"])
            qs = _questions(conn, ids)
            answers = json.loads(att["answers"])
            per_subject: dict[str, dict[str, int]] = {}
            per_topic: dict[tuple[str, str], list[int]] = {}
            correct = 0
            for qid in ids:
                q = qs.get(qid)
                if q is None:
                    continue
                ok = answers.get(str(qid)) == q["answer"]
                correct += ok
                s = per_subject.setdefault(q["subject"], {"total": 0, "correct": 0, "answered": 0})
                s["total"] += 1
                s["correct"] += ok
                s["answered"] += str(qid) in answers
                t = per_topic.setdefault((q["subject"], q["topic"] or "General"), [0, 0])
                t[0] += 1
                t[1] += ok
            total = len(ids)
            percent = round(100 * correct / total, 1) if total else 0.0
            subjects_out = {
                name: {
                    **v,
                    "percent": round(100 * v["correct"] / v["total"], 1) if v["total"] else 0.0,
                    "scaled_100": round(100 * v["correct"] / v["total"]) if v["total"] else 0,
                }
                for name, v in per_subject.items()
            }
            # UTME reports each subject out of 100; sum them like the real result slip.
            scaled = float(sum(v["scaled_100"] for v in subjects_out.values()))
            result = json.loads(att["result"] or "{}")
            result.update(
                {
                    "subjects": subjects_out,
                    "topics": [
                        {"subject": s, "topic": t, "total": v[0], "correct": v[1]}
                        for (s, t), v in per_topic.items()
                    ],
                }
            )
            now = utc_now()
            conn.execute(
                "UPDATE nt_cbt_attempts SET status = 'submitted', submitted_at = ?, auto_submitted = ?, correct = ?, "
                "score_percent = ?, scaled_score = ?, result = ? WHERE id = ? AND status = 'in_progress'",
                (now, int(auto), correct, percent, scaled, json.dumps(result), attempt_id),
            )
            for (subject, topic), (t_total, t_correct) in per_topic.items():
                conn.execute(
                    "INSERT INTO nt_topic_progress(user_id, subject, topic, attempted, correct, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(user_id, subject, topic) DO UPDATE SET "
                    "attempted = attempted + excluded.attempted, correct = correct + excluded.correct, "
                    "updated_at = excluded.updated_at",
                    (att["user_id"], subject, topic, t_total, t_correct, now),
                )
            conn.execute(
                "INSERT INTO nt_activity(user_id, kind, summary, created_at) VALUES (?, 'cbt_submitted', ?, ?)",
                (
                    att["user_id"],
                    f"{EXAMS.get(att['exam'], att['exam'])} {att['mode']}: {correct}/{total} ({percent}%)"
                    + (" — auto-submitted when time ran out" if auto else ""),
                    now,
                ),
            )
    return get_attempt(caller, attempt_id)


def _result_summary(att: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    subjects = result.get("subjects", {})
    return {
        "correct": att["correct"],
        "total": att["total"],
        "wrong": att["total"] - att["correct"],
        "percent": att["score_percent"],
        "scaled_score": att["scaled_score"],
        "scaled_out_of": 100 * len(subjects),
        "auto_submitted": bool(att["auto_submitted"]),
        "submitted_at": att["submitted_at"],
        "subjects": subjects,
        "weak_topics": sorted(
            [t for t in result.get("topics", []) if t["total"] and t["correct"] / t["total"] < 0.6],
            key=lambda t: t["correct"] / t["total"],
        )[:8],
    }


def history(caller: Caller, limit: int = 30) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, exam, mode, status, subjects, total, correct, score_percent, scaled_score, started_at, "
            "submitted_at FROM nt_cbt_attempts WHERE user_id = ? ORDER BY started_at DESC LIMIT ?",
            (caller.user_id, limit),
        ).fetchall()
    return [
        {
            **dict(r),
            "subjects": json.loads(r["subjects"]),
            "exam_name": EXAMS.get(r["exam"], r["exam"]),
        }
        for r in rows
    ]


def performance(user_id: str) -> dict[str, Any]:
    """Subject accuracy and weak topics from all graded attempts."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT subject, topic, attempted, correct FROM nt_topic_progress WHERE user_id = ?",
            (user_id,),
        ).fetchall()
        trend = conn.execute(
            "SELECT submitted_at, score_percent FROM nt_cbt_attempts WHERE user_id = ? AND status = 'submitted' "
            "ORDER BY submitted_at DESC LIMIT 12",
            (user_id,),
        ).fetchall()
    subjects: dict[str, dict[str, int]] = {}
    topics = []
    for r in rows:
        s = subjects.setdefault(r["subject"], {"attempted": 0, "correct": 0})
        s["attempted"] += r["attempted"]
        s["correct"] += r["correct"]
        topics.append(
            {
                **dict(r),
                "accuracy": round(100 * r["correct"] / r["attempted"], 1) if r["attempted"] else 0,
            }
        )
    weak = sorted(
        [t for t in topics if t["attempted"] >= 2 and t["accuracy"] < 60],
        key=lambda t: t["accuracy"],
    )
    return {
        "subjects": [
            {
                "subject": k,
                **v,
                "accuracy": round(100 * v["correct"] / v["attempted"], 1) if v["attempted"] else 0,
            }
            for k, v in sorted(subjects.items())
        ],
        "weak_topics": weak[:10],
        "strong_topics": sorted(
            [t for t in topics if t["attempted"] >= 2 and t["accuracy"] >= 80],
            key=lambda t: -t["accuracy"],
        )[:10],
        "recent_scores": [dict(r) for r in reversed(trend)],
    }


def toggle_saved(caller: Caller, question_id: int, saved: bool) -> dict[str, Any]:
    with transaction() as conn:
        if not conn.execute("SELECT 1 FROM nt_questions WHERE id = ?", (question_id,)).fetchone():
            raise CBTError("Question not found.", 404)
        if saved and not _seen_with_answer(conn, caller.user_id, question_id):
            # Saved questions show the answer, so only allow ones already revealed.
            raise CBTError("You can save a question after you have submitted or checked it.", 409)
        if saved:
            conn.execute(
                "INSERT OR IGNORE INTO nt_saved_questions(user_id, question_id, created_at) VALUES (?, ?, ?)",
                (caller.user_id, question_id, utc_now()),
            )
        else:
            conn.execute(
                "DELETE FROM nt_saved_questions WHERE user_id = ? AND question_id = ?",
                (caller.user_id, question_id),
            )
    return {"question_id": question_id, "saved": saved}


def _seen_with_answer(conn, user_id: str, question_id: int) -> bool:
    for row in conn.execute(
        "SELECT status, question_ids, result FROM nt_cbt_attempts WHERE user_id = ?", (user_id,)
    ):
        if question_id not in json.loads(row["question_ids"]):
            continue
        if row["status"] == "submitted":
            return True
        if question_id in json.loads(row["result"] or "{}").get("checked", []):
            return True
    return False


def saved_questions(caller: Caller) -> list[dict[str, Any]]:
    """Saved questions with answers — only ones the student has already seen in a graded attempt."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT q.* FROM nt_saved_questions s JOIN nt_questions q ON q.id = s.question_id "
            "WHERE s.user_id = ? ORDER BY s.created_at DESC LIMIT 200",
            (caller.user_id,),
        ).fetchall()
    return [_public_question(dict(r), i + 1, reveal=True) for i, r in enumerate(rows)]
