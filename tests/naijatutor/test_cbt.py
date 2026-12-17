"""CBT flow: demo limits, timed exams, autosave, practice checking, marking and review."""

from __future__ import annotations

from datetime import timedelta

API = "/api/naijatutor/cbt"


def _start(env, h, **body):
    payload = {"exam": "JAMB", "subjects": ["Mathematics"], "mode": "exam", "count": 5, **body}
    return env.client.post(f"{API}/attempts", json=payload, headers=h)


def test_catalog_marks_demo_subjects(nt_env):
    h = nt_env.make_student()
    cat = nt_env.client.get(f"{API}/catalog", headers=h).json()
    assert cat["plan"] == "demo" and cat["max_questions_per_attempt"] == 20
    jamb = next(e for e in cat["exams"] if e["code"] == "JAMB")
    maths = next(s for s in jamb["subjects"] if s["name"] == "Mathematics")
    assert maths["available"] > 0 and not maths["locked"]
    locked = [s for s in jamb["subjects"] if s["locked"]]
    assert locked, "non-demo subjects should be locked for demo users"


def test_exam_attempt_hides_answers_until_submitted_and_marks(nt_env):
    h = nt_env.make_student()
    att = _start(nt_env, h).json()
    assert att["status"] == "in_progress" and att["total"] == 5
    assert all("answer" not in q for q in att["questions"])
    assert 0 < att["remaining_seconds"] <= 5 * 40

    # Practice-only answer checking is refused in exam mode.
    q0 = att["questions"][0]
    assert (
        nt_env.client.post(f"{API}/attempts/{att['id']}/check/{q0['id']}", headers=h).status_code
        == 403
    )

    answers = {str(q["id"]): "A" for q in att["questions"][:3]}
    saved = nt_env.client.patch(
        f"{API}/attempts/{att['id']}",
        json={"answers": answers, "flags": [q0["id"]], "current_index": 2},
        headers=h,
    )
    assert saved.status_code == 200 and saved.json()["current_index"] == 2
    # Re-sending the same save (e.g. after a network drop) is harmless.
    assert (
        nt_env.client.patch(
            f"{API}/attempts/{att['id']}", json={"answers": answers}, headers=h
        ).status_code
        == 200
    )
    resumed = nt_env.client.get(f"{API}/attempts/{att['id']}", headers=h).json()
    assert resumed["answers"] == answers and resumed["flags"] == [q0["id"]]

    done = nt_env.client.post(f"{API}/attempts/{att['id']}/submit", headers=h).json()
    assert done["status"] == "submitted"
    assert all("answer" in q and "explanation" in q for q in done["questions"])
    res = done["result"]
    expected = sum(1 for q in done["questions"] if answers.get(str(q["id"])) == q["answer"])
    assert res["correct"] == expected and res["total"] == 5 and res["wrong"] == 5 - expected
    assert "Mathematics" in res["subjects"] and res["scaled_out_of"] == 100
    # Submitted attempts cannot be changed.
    assert (
        nt_env.client.patch(
            f"{API}/attempts/{att['id']}", json={"answers": {}}, headers=h
        ).status_code
        == 409
    )
    hist = nt_env.client.get(f"{API}/attempts", headers=h).json()
    assert hist[0]["id"] == att["id"]


def test_practice_mode_check_locks_answer(nt_env):
    h = nt_env.make_student()
    att = _start(nt_env, h, mode="practice", count=3).json()
    q = att["questions"][0]
    assert (
        nt_env.client.post(f"{API}/attempts/{att['id']}/check/{q['id']}", headers=h).status_code
        == 400
    )
    nt_env.client.patch(
        f"{API}/attempts/{att['id']}", json={"answers": {str(q["id"]): "B"}}, headers=h
    )
    chk = nt_env.client.post(f"{API}/attempts/{att['id']}/check/{q['id']}", headers=h).json()
    assert chk["your_answer"] == "B" and chk["answer"] in "ABCDE" and chk["explanation"]
    other = "C" if chk["your_answer"] != "C" else "D"
    after = nt_env.client.patch(
        f"{API}/attempts/{att['id']}", json={"answers": {str(q["id"]): other}}, headers=h
    ).json()
    assert after["answers"][str(q["id"])] == "B"


def test_timed_exam_auto_submits_after_deadline(nt_env, monkeypatch):
    from deeptutor.naijatutor import cbt

    h = nt_env.make_student()
    att = _start(nt_env, h, count=2, duration_minutes=1).json()
    real_now = cbt._now
    monkeypatch.setattr(cbt, "_now", lambda: real_now() + timedelta(minutes=5))
    late = nt_env.client.patch(f"{API}/attempts/{att['id']}", json={"answers": {}}, headers=h)
    assert late.status_code == 409
    got = nt_env.client.get(f"{API}/attempts/{att['id']}", headers=h).json()
    assert got["status"] == "submitted" and got["result"]["auto_submitted"] is True


def test_demo_limits_on_cbt(nt_env):
    h = nt_env.make_student()
    big = _start(nt_env, h, count=40)
    assert big.status_code == 402 and "Premium" in big.json()["detail"]
    # Only free subjects are open to demo accounts.
    assert _start(nt_env, h, subjects=["Chemistry"]).status_code == 404
    for _ in range(5):
        assert _start(nt_env, h, count=1).status_code == 201
    capped = _start(nt_env, h, count=1)
    assert capped.status_code == 402 and "5 CBT attempts" in capped.json()["detail"]


def test_attempts_are_private(nt_env):
    h1 = nt_env.make_student()
    h2 = nt_env.make_student("bola", device="dev-bola-0002")
    att = _start(nt_env, h1).json()
    assert nt_env.client.get(f"{API}/attempts/{att['id']}", headers=h2).status_code == 404
    assert nt_env.client.post(f"{API}/attempts/{att['id']}/submit", headers=h2).status_code == 404


def test_saving_questions_requires_seeing_the_answer_first(nt_env):
    h = nt_env.make_student()
    att = _start(nt_env, h, count=2).json()
    qid = att["questions"][0]["id"]
    assert nt_env.client.put(f"{API}/saved/{qid}", json={"saved": True}, headers=h).status_code in (
        403,
        409,
    )
    nt_env.client.post(f"{API}/attempts/{att['id']}/submit", headers=h)
    assert (
        nt_env.client.put(f"{API}/saved/{qid}", json={"saved": True}, headers=h).status_code == 200
    )
    saved = nt_env.client.get(f"{API}/saved", headers=h).json()
    assert saved[0]["id"] == qid and "answer" in saved[0]


def test_premium_gets_full_length_mock_and_all_subjects(nt_env):
    h = nt_env.make_student()
    uid = nt_env.client.get("/api/naijatutor/me", headers=h).json()["user_id"]
    nt_env.client.post(
        f"/api/naijatutor/admin/students/{uid}/premium",
        json={"active": True, "reason": "Verified bank transfer"},
        headers=nt_env.admin_headers,
    )
    resp = _start(
        nt_env, h, subjects=["English Language", "Mathematics", "Physics", "Chemistry"], count=40
    )
    assert resp.status_code == 201, resp.text
    att = resp.json()
    subjects_in_order = [q["subject"] for q in att["questions"]]
    assert subjects_in_order == sorted(
        subjects_in_order, key=["English Language", "Mathematics", "Physics", "Chemistry"].index
    )
    perf = nt_env.client.get("/api/naijatutor/performance", headers=h)
    assert perf.status_code == 200
