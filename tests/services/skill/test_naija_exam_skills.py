"""Nigerian exam (JAMB / WAEC / NECO) skill pack: content integrity and calculators."""

from __future__ import annotations

from datetime import date
import importlib.util
from pathlib import Path
import re
import sys

import pytest

from deeptutor.services.persona.service import PRESETS_DIR
from deeptutor.services.skill.service import BUILTIN_SKILLS_ROOT, SkillService
from deeptutor.services.skill.spec import split_frontmatter, validate_frontmatter

NAIJA_SKILLS = (
    "jamb-utme-coach",
    "waec-wassce-coach",
    "naija-exam-syllabus",
    "naija-exam-practice",
    "naija-admission-planner",
)
QUESTIONS_DIR = BUILTIN_SKILLS_ROOT / "naija-exam-practice" / "references" / "questions"
SCRIPT = BUILTIN_SKILLS_ROOT / "naija-exam-practice" / "scripts" / "exam_tools.py"


def _load_tools():
    spec = importlib.util.spec_from_file_location("naija_exam_tools", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve types via sys.modules
    spec.loader.exec_module(module)
    return module


tools = _load_tools()


@pytest.mark.parametrize("name", NAIJA_SKILLS)
def test_skill_is_valid_and_visible(name: str, tmp_path: Path) -> None:
    text = (BUILTIN_SKILLS_ROOT / name / "SKILL.md").read_text(encoding="utf-8")
    meta, body = split_frontmatter(text)
    assert validate_frontmatter(meta, dir_name=name) == []
    assert body.strip()
    service = SkillService(root=tmp_path / "skills", builtin_root=BUILTIN_SKILLS_ROOT)
    assert name in {info.name for info in service.list_skills()}


def test_skill_cross_references_resolve() -> None:
    """Every `references/...` or `scripts/...` path a SKILL.md names exists."""
    for name in NAIJA_SKILLS:
        skill_dir = BUILTIN_SKILLS_ROOT / name
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        for rel in re.findall(r"`((?:references|scripts)/[\w./-]+\.(?:md|py))`", text):
            if "<" in rel:
                continue
            assert (skill_dir / rel).is_file(), f"{name}: missing {rel}"
        for other, rel in re.findall(
            r"`([a-z-]+)/((?:references|scripts)/[\w./-]+\.(?:md|py))`", text
        ):
            if other in NAIJA_SKILLS:
                assert (BUILTIN_SKILLS_ROOT / other / rel).is_file(), (
                    f"{name}: missing {other}/{rel}"
                )


def test_question_bank_format() -> None:
    files = sorted(
        p for p in QUESTIONS_DIR.glob("*.md") if p.name not in {"README.md", "theory.md"}
    )
    assert len(files) >= 10
    for path in files:
        text = path.read_text(encoding="utf-8")
        blocks = re.split(r"^### ", text, flags=re.M)[1:]
        assert len(blocks) == 10, path.name
        for block in blocks:
            for letter in "ABCD":
                assert re.search(rf"(^|\s){letter}\. \S", block), (
                    f"{path.name}: option {letter} missing"
                )
            assert re.search(r"^\*\*Answer:\*\* [ABCD](\.$| — \S)", block, flags=re.M), (
                f"{path.name}: bad answer line"
            )


def test_persona_preset_is_bundled() -> None:
    meta, body = split_frontmatter(
        (PRESETS_DIR / "naija-exam-coach" / "PERSONA.md").read_text(encoding="utf-8")
    )
    assert meta["name"] == "naija-exam-coach"
    assert meta["description"]
    assert "expo" in body


@pytest.mark.parametrize(
    ("score", "grade"),
    [
        (100, "A1"),
        (75, "A1"),
        (74.5, "B2"),
        (63, "C4"),
        (50, "C6"),
        (49, "D7"),
        (40, "E8"),
        (39, "F9"),
        (0, "F9"),
    ],
)
def test_waec_grade_bands(score: float, grade: str) -> None:
    assert tools.waec_grade(score)[0] == grade


def test_waec_grade_rejects_out_of_range() -> None:
    with pytest.raises(ValueError):
        tools.waec_grade(101)


def test_utme_total() -> None:
    assert tools.utme_total([72, 65, 70, 58]) == 265
    with pytest.raises(ValueError):
        tools.utme_total([72, 65, 70])


def test_simple_aggregate_and_target() -> None:
    assert tools.aggregate(model="simple", utme=280, putme=70).aggregate == 70.0
    needed = tools.aggregate(model="simple", utme=260, target=72)
    assert needed.needed_putme_percent == 79.0 and needed.feasible
    impossible = tools.aggregate(model="simple", utme=100, target=90)
    assert impossible.feasible is False


def test_weighted_and_olevel_aggregates() -> None:
    r = tools.aggregate(model="weighted", utme=260, putme=65, olevel=["A1", "B2", "B3", "C4", "A1"])
    assert r.components == {"utme": 32.5, "olevel": 17.6, "putme": 19.5}
    assert r.aggregate == 69.6
    r = tools.aggregate(model="olevel", utme=400, olevel=["A1"] * 5)
    assert r.aggregate == 100.0
    with pytest.raises(ValueError):
        tools.aggregate(
            model="weighted",
            utme=260,
            putme=65,
            olevel=["A1", "B2", "B3", "C4", "A1"],
            utme_weight=60,
        )


def test_olevel_check() -> None:
    r = tools.olevel_check(
        {"english": "B3", "maths": "C4", "physics": "A1", "chemistry": "C6", "biology": "D7"},
        ["english", "maths", "physics", "chemistry", "biology"],
    )
    assert r["credit_count"] == 4
    assert r["missing_required_credits"] == ["biology"]
    assert r["meets_five_credits_rule"] is False


def test_timetable_weights_weak_subjects() -> None:
    plan = tools.timetable(
        exam_date=date(2027, 4, 20),
        hours_per_day=3,
        subjects={"english": 2, "physics": 1, "chemistry": 4},
        today=date(2026, 12, 17),
    )
    hours = plan["hours_per_subject_per_week"]
    assert hours["physics"] > hours["english"] > hours["chemistry"]
    assert plan["plan"][-1]["focus"].startswith("Full timed mocks")


def test_cli_runs(capsys: pytest.CaptureFixture[str]) -> None:
    assert tools.main(["grade", "63"]) == 0
    assert "C4" in capsys.readouterr().out
    assert tools.main(["grade", "150"]) == 2
