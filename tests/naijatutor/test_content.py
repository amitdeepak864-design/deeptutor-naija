"""Admin question bank, bulk import, lessons and exam calendar."""

from __future__ import annotations

import json

ADMIN = "/api/naijatutor/admin"


def _q(**over):
    q = {
        "exam": "WAEC",
        "subject": "Mathematics",
        "topic": "Indices",
        "stem": "Simplify $2^3 \\times 2^2$.",
        "options": {"A": "$2^5$", "B": "$2^6$", "C": "$4^5$", "D": "$2^1$"},
        "answer": "A",
        "explanation": "Add the indices: 3 + 2 = 5.",
        "source": "original",
    }
    q.update(over)
    return q


def test_admin_question_crud(nt_env):
    a = nt_env.admin_headers
    created = nt_env.client.post(f"{ADMIN}/questions", json=_q(), headers=a)
    assert created.status_code == 201, created.text
    qid = created.json()["id"]
    upd = nt_env.client.put(
        f"{ADMIN}/questions/{qid}", json=_q(answer="B", explanation="Changed."), headers=a
    )
    assert upd.status_code == 200 and upd.json()["answer"] == "B"
    listing = nt_env.client.get(
        f"{ADMIN}/questions", params={"exam": "WAEC", "q": "Simplify"}, headers=a
    ).json()
    assert any(item["id"] == qid for item in listing["items"])
    assert nt_env.client.delete(f"{ADMIN}/questions/{qid}", headers=a).status_code == 200


def test_question_validation_rejects_bad_or_unlicensed_items(nt_env):
    a = nt_env.admin_headers
    assert (
        nt_env.client.post(f"{ADMIN}/questions", json=_q(answer="E"), headers=a).status_code == 400
    )
    assert (
        nt_env.client.post(
            f"{ADMIN}/questions", json=_q(options={"A": "x", "C": "y"}), headers=a
        ).status_code
        == 400
    )
    # A past-paper year needs a licensed/authorised source with a licence note.
    assert (
        nt_env.client.post(f"{ADMIN}/questions", json=_q(year=2019), headers=a).status_code == 400
    )
    ok = nt_env.client.post(
        f"{ADMIN}/questions",
        headers=a,
        json=_q(
            year=2019,
            source="licensed",
            license_note="Licensed from Example Publishers, agreement 2026-04",
        ),
    )
    assert ok.status_code == 201
    assert (
        nt_env.client.post(
            f"{ADMIN}/questions", json=_q(image_url="javascript:alert(1)"), headers=a
        ).status_code
        == 400
    )


def test_bulk_import_is_all_or_nothing_with_dry_run(nt_env):
    a = nt_env.admin_headers
    rows = [_q(stem=f"Question {i}?") for i in range(3)]
    dry = nt_env.client.post(
        f"{ADMIN}/questions/import",
        headers=a,
        json={"format": "json", "content": json.dumps(rows), "dry_run": True},
    ).json()
    assert dry["valid"] == 3 and dry["imported"] == 0
    bad = rows + [_q(answer="Z")]
    r = nt_env.client.post(
        f"{ADMIN}/questions/import", headers=a, json={"format": "json", "content": json.dumps(bad)}
    ).json()
    assert r["imported"] == 0 and r["errors"][0]["row"] == 4
    listing = nt_env.client.get(f"{ADMIN}/questions", params={"q": "Question 0?"}, headers=a).json()
    assert listing["items"] == []
    csv_text = (
        "exam,subject,topic,stem,option_a,option_b,option_c,option_d,answer,explanation\n"
        "NECO,Biology,Cells,Which organelle makes ATP?,Nucleus,Mitochondrion,Ribosome,Vacuole,B,Powerhouse\n"
    )
    ok = nt_env.client.post(
        f"{ADMIN}/questions/import", headers=a, json={"format": "csv", "content": csv_text}
    )
    assert ok.status_code == 200 and ok.json()["imported"] == 1


def test_students_cannot_edit_content(nt_env):
    h = nt_env.make_student()
    assert nt_env.client.post(f"{ADMIN}/questions", json=_q(), headers=h).status_code == 403
    assert nt_env.client.post(f"{ADMIN}/exam-events", json={}, headers=h).status_code == 403


def test_exam_calendar_is_editable_without_code(nt_env):
    a = nt_env.admin_headers
    cal = nt_env.client.get("/api/naijatutor/public/exam-calendar").json()
    assert any("UTME" in e["title"] for e in cal)
    created = nt_env.client.post(
        f"{ADMIN}/exam-events",
        headers=a,
        json={
            "exam": "POST_UTME",
            "title": "UNILAG Post-UTME screening",
            "starts_on": "2027-08-10",
            "confirmed": False,
            "details": "Check the university portal.",
            "source_url": "https://unilag.edu.ng",
        },
    )
    assert created.status_code == 201, created.text
    bad = nt_env.client.post(
        f"{ADMIN}/exam-events",
        headers=a,
        json={"exam": "JAMB", "title": "x", "source_url": "javascript:alert(1)"},
    )
    assert bad.status_code == 400
    assert any(
        e["title"] == "UNILAG Post-UTME screening"
        for e in nt_env.client.get("/api/naijatutor/public/exam-calendar").json()
    )


def test_premium_lessons_are_gated(nt_env):
    h = nt_env.make_student()
    lessons = nt_env.client.get("/api/naijatutor/lessons", headers=h).json()
    free = [x for x in lessons if not x["locked"]]
    paid = [x for x in lessons if x["locked"]]
    assert free and paid
    assert (
        nt_env.client.get(f"/api/naijatutor/lessons/{free[0]['id']}", headers=h).status_code == 200
    )
    assert (
        nt_env.client.get(f"/api/naijatutor/lessons/{paid[0]['id']}", headers=h).status_code == 402
    )


def test_dashboard_and_study_plan(nt_env):
    h = nt_env.make_student(exam_date="2027-04-20")
    dash = nt_env.client.get("/api/naijatutor/dashboard", headers=h)
    assert dash.status_code == 200, dash.text
    plan = nt_env.client.get("/api/naijatutor/study-plan", headers=h)
    assert plan.status_code == 200, plan.text
