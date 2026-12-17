#!/usr/bin/env python3
"""Calculators for Nigerian exam candidates (JAMB UTME, WAEC/NECO, post-UTME).

Standard library only, so it runs in DeepTutor's ``exec`` sandbox or on any
learner's computer with Python 3.9+.

Commands
--------
grade      WAEC/NECO grade for a percentage score.
            exam_tools.py grade 63
utme       Total of four UTME subject scores, checked against a cut-off.
            exam_tools.py utme 72 65 70 58 --cutoff 250
aggregate  Post-UTME aggregate, or the post-UTME score needed for a target.
            exam_tools.py aggregate --utme 280 --putme 70
            exam_tools.py aggregate --utme 260 --target 72
            exam_tools.py aggregate --model weighted --utme 260 --putme 65 \
                --olevel A1 B2 B3 C4 A1
olevel     Count credits and check required subjects.
            exam_tools.py olevel english=B3 maths=C4 physics=A1 chemistry=C6 \
                biology=D7 --require english maths physics chemistry biology
timetable  Weekly study plan weighted towards weak subjects.
            exam_tools.py timetable --exam-date 2027-04-20 --hours-per-day 3 \
                --subject english=2 --subject maths=3 --subject physics=1 \
                --subject chemistry=4

Every command accepts ``--json`` for machine-readable output.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, timedelta
import json
import math
import sys
from typing import Sequence

# ── WAEC / NECO grades ─────────────────────────────────────────────────────

# (lower bound inclusive, grade, remark). WAEC does not publish exact per-paper
# boundaries; these are the widely used bands.
WAEC_BANDS: tuple[tuple[int, str, str], ...] = (
    (75, "A1", "Excellent"),
    (70, "B2", "Very good"),
    (65, "B3", "Good"),
    (60, "C4", "Credit"),
    (55, "C5", "Credit"),
    (50, "C6", "Credit"),
    (45, "D7", "Pass"),
    (40, "E8", "Pass"),
    (0, "F9", "Fail"),
)
CREDIT_GRADES = {"A1", "B2", "B3", "C4", "C5", "C6"}
ALL_GRADES = [band[1] for band in WAEC_BANDS]

# A common O'level point scale used in aggregate formulas. Institutions differ.
DEFAULT_OLEVEL_POINTS: dict[str, float] = {
    "A1": 4.0,
    "B2": 3.6,
    "B3": 3.2,
    "C4": 2.8,
    "C5": 2.4,
    "C6": 2.0,
    "D7": 0.0,
    "E8": 0.0,
    "F9": 0.0,
}


def waec_grade(score: float) -> tuple[str, str]:
    if not 0 <= score <= 100:
        raise ValueError("score must be between 0 and 100")
    for lower, grade, remark in WAEC_BANDS:
        if score >= lower:
            return grade, remark
    raise AssertionError("unreachable")


def normalise_grade(text: str) -> str:
    grade = text.strip().upper()
    if grade not in ALL_GRADES:
        raise ValueError(f"unknown grade {text!r}; expected one of {', '.join(ALL_GRADES)}")
    return grade


# ── UTME ───────────────────────────────────────────────────────────────────

UTME_SUBJECT_MAX = 100
UTME_TOTAL_MAX = 400


def utme_total(scores: Sequence[float]) -> float:
    if len(scores) != 4:
        raise ValueError("UTME has exactly four subjects")
    for s in scores:
        if not 0 <= s <= UTME_SUBJECT_MAX:
            raise ValueError("each UTME subject score must be between 0 and 100")
    return float(sum(scores))


# ── Aggregates ─────────────────────────────────────────────────────────────


@dataclass
class AggregateResult:
    model: str
    aggregate: float | None
    components: dict[str, float]
    needed_putme_percent: float | None = None
    feasible: bool | None = None


def _utme_component(utme: float, weight: float) -> float:
    if not 0 <= utme <= UTME_TOTAL_MAX:
        raise ValueError("UTME score must be between 0 and 400")
    return utme / UTME_TOTAL_MAX * weight


def _olevel_component(grades: Sequence[str], weight: float) -> float:
    if len(grades) != 5:
        raise ValueError("give exactly five O'level grades (the five relevant subjects)")
    points = sum(DEFAULT_OLEVEL_POINTS[normalise_grade(g)] for g in grades)
    return points / (5 * max(DEFAULT_OLEVEL_POINTS.values())) * weight


def aggregate(
    *,
    model: str,
    utme: float,
    putme: float | None = None,
    olevel: Sequence[str] | None = None,
    target: float | None = None,
    utme_weight: float | None = None,
    putme_weight: float | None = None,
    olevel_weight: float | None = None,
) -> AggregateResult:
    """Compute an aggregate out of 100.

    Models:
      * ``simple``   — UTME 50 + post-UTME 50 (i.e. UTME/8 + PUTME%/2).
      * ``weighted`` — UTME, post-UTME and O'level weights (default 50/30/20).
      * ``olevel``   — UTME + O'level only, no post-UTME (default 50/50).
    With ``target`` and no ``putme``, returns the post-UTME % needed.
    """
    defaults = {"simple": (50, 50, 0), "weighted": (50, 30, 20), "olevel": (50, 0, 50)}
    if model not in defaults:
        raise ValueError(f"unknown model {model!r}")
    du, dp, do = defaults[model]
    uw = du if utme_weight is None else utme_weight
    pw = dp if putme_weight is None else putme_weight
    ow = do if olevel_weight is None else olevel_weight
    if not math.isclose(uw + pw + ow, 100):
        raise ValueError(f"weights must add up to 100 (got {uw + pw + ow})")

    components = {"utme": _utme_component(utme, uw)}
    if ow:
        if not olevel:
            raise ValueError("this model needs five O'level grades (--olevel)")
        components["olevel"] = _olevel_component(olevel, ow)

    if pw == 0:
        return AggregateResult(model, round(sum(components.values()), 2), _round(components))

    if putme is not None:
        if not 0 <= putme <= 100:
            raise ValueError("post-UTME score must be a percentage between 0 and 100")
        components["putme"] = putme / 100 * pw
        return AggregateResult(model, round(sum(components.values()), 2), _round(components))

    if target is None:
        raise ValueError("give either --putme or --target")
    remaining = target - sum(components.values())
    needed = remaining / pw * 100
    return AggregateResult(
        model,
        None,
        _round(components),
        needed_putme_percent=round(max(needed, 0.0), 1),
        feasible=needed <= 100,
    )


def _round(d: dict[str, float]) -> dict[str, float]:
    return {k: round(v, 2) for k, v in d.items()}


# ── O'level check ──────────────────────────────────────────────────────────


def olevel_check(results: dict[str, str], required: Sequence[str]) -> dict:
    grades = {k.lower(): normalise_grade(v) for k, v in results.items()}
    credits = sorted(k for k, g in grades.items() if g in CREDIT_GRADES)
    missing = [r.lower() for r in required if grades.get(r.lower()) not in CREDIT_GRADES]
    core_ok = all(grades.get(s) in CREDIT_GRADES for s in ("english", "maths"))
    return {
        "credits": credits,
        "credit_count": len(credits),
        "english_and_maths_credited": core_ok,
        "missing_required_credits": missing,
        "meets_five_credits_rule": len(credits) >= 5 and core_ok and not missing,
    }


# ── Timetable ──────────────────────────────────────────────────────────────


def timetable(
    *,
    exam_date: date,
    hours_per_day: float,
    subjects: dict[str, int],
    today: date | None = None,
    rest_days_per_week: int = 1,
) -> dict:
    """Spread study hours across subjects, weighted by weakness.

    ``subjects`` maps name → confidence 1 (weak) … 5 (strong). Weight is
    ``6 - confidence`` so the weakest subject gets five times the strongest.
    The last two weeks are flagged for full timed mocks and revision.
    """
    today = today or date.today()
    days = (exam_date - today).days
    if days <= 0:
        raise ValueError("exam date must be in the future")
    if not subjects:
        raise ValueError("give at least one subject")
    for name, conf in subjects.items():
        if not 1 <= conf <= 5:
            raise ValueError(f"confidence for {name} must be 1–5")
    study_days_per_week = 7 - rest_days_per_week
    weeks = max(1, math.ceil(days / 7))
    weekly_hours = hours_per_day * study_days_per_week
    weights = {n: 6 - c for n, c in subjects.items()}
    total_w = sum(weights.values())
    per_subject = {n: round(weekly_hours * w / total_w, 1) for n, w in weights.items()}

    plan = []
    for i in range(weeks):
        start = today + timedelta(days=7 * i)
        weeks_left = weeks - i
        if weeks_left <= 2:
            focus = "Full timed mocks (UTME: 180 questions in 2 hours) + review mistakes"
        elif weeks_left <= 6:
            focus = "Past-question style practice; one full timed mock per week"
        else:
            focus = "Syllabus coverage: high-yield (★) topics first, then weakest topics"
        plan.append(
            {"week": i + 1, "starts": start.isoformat(), "focus": focus, "hours": per_subject}
        )
    return {
        "days_left": days,
        "weeks": weeks,
        "weekly_hours": weekly_hours,
        "hours_per_subject_per_week": per_subject,
        "plan": plan,
    }


# ── CLI ────────────────────────────────────────────────────────────────────


def _kv(items: Sequence[str], cast=str) -> dict:
    out = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"expected name=value, got {item!r}")
        k, v = item.split("=", 1)
        out[k.strip()] = cast(v.strip())
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--json", action="store_true", help="print JSON")
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("grade", help="WAEC/NECO grade for a % score")
    g.add_argument("score", type=float)

    u = sub.add_parser("utme", help="UTME total out of 400")
    u.add_argument("scores", type=float, nargs=4)
    u.add_argument("--cutoff", type=float)

    a = sub.add_parser("aggregate", help="post-UTME aggregate or score needed")
    a.add_argument("--model", choices=["simple", "weighted", "olevel"], default="simple")
    a.add_argument("--utme", type=float, required=True)
    a.add_argument("--putme", type=float)
    a.add_argument("--target", type=float)
    a.add_argument("--olevel", nargs=5, metavar="GRADE")
    a.add_argument("--utme-weight", type=float)
    a.add_argument("--putme-weight", type=float)
    a.add_argument("--olevel-weight", type=float)

    o = sub.add_parser("olevel", help="count O'level credits")
    o.add_argument("results", nargs="+", metavar="subject=GRADE")
    o.add_argument("--require", nargs="*", default=[])

    t = sub.add_parser("timetable", help="weekly study plan")
    t.add_argument("--exam-date", required=True, type=date.fromisoformat)
    t.add_argument("--hours-per-day", type=float, default=3)
    t.add_argument("--rest-days", type=int, default=1)
    t.add_argument("--subject", action="append", default=[], metavar="name=confidence(1-5)")
    t.add_argument("--today", type=date.fromisoformat)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "grade":
            grade, remark = waec_grade(args.score)
            result = {
                "score": args.score,
                "grade": grade,
                "remark": remark,
                "credit": grade in CREDIT_GRADES,
            }
            text = f"{args.score:g}% → {grade} ({remark}){' — credit' if result['credit'] else ''}"
        elif args.cmd == "utme":
            total = utme_total(args.scores)
            result = {"total": total, "out_of": UTME_TOTAL_MAX}
            text = f"UTME total: {total:g}/400"
            if args.cutoff is not None:
                gap = total - args.cutoff
                result.update(cutoff=args.cutoff, meets_cutoff=gap >= 0, margin=gap)
                text += (
                    f" — {'meets' if gap >= 0 else 'below'} cut-off {args.cutoff:g} by {abs(gap):g}"
                )
        elif args.cmd == "aggregate":
            r = aggregate(
                model=args.model,
                utme=args.utme,
                putme=args.putme,
                olevel=args.olevel,
                target=args.target,
                utme_weight=args.utme_weight,
                putme_weight=args.putme_weight,
                olevel_weight=args.olevel_weight,
            )
            result = r.__dict__
            if r.aggregate is not None:
                text = f"Aggregate ({r.model}): {r.aggregate}/100  components: {r.components}"
            else:
                verdict = "achievable" if r.feasible else "NOT achievable even with 100%"
                text = (
                    f"For aggregate {args.target}: need {r.needed_putme_percent}% in post-UTME "
                    f"({verdict}). Components so far: {r.components}"
                )
        elif args.cmd == "olevel":
            result = olevel_check(_kv(args.results), args.require)
            text = (
                f"Credits: {result['credit_count']} ({', '.join(result['credits']) or 'none'}); "
                f"English & Maths credited: {result['english_and_maths_credited']}; "
                f"missing required: {', '.join(result['missing_required_credits']) or 'none'}; "
                f"meets five-credit rule: {result['meets_five_credits_rule']}"
            )
        else:
            result = timetable(
                exam_date=args.exam_date,
                hours_per_day=args.hours_per_day,
                subjects=_kv(args.subject, int),
                today=args.today,
                rest_days_per_week=args.rest_days,
            )
            lines = [
                f"{result['days_left']} days ({result['weeks']} weeks) left; "
                f"{result['weekly_hours']:g} study hours a week.",
                "Hours per subject each week: "
                + ", ".join(f"{k} {v:g}h" for k, v in result["hours_per_subject_per_week"].items()),
            ]
            lines += [f"Week {w['week']} ({w['starts']}): {w['focus']}" for w in result["plan"]]
            text = "\n".join(lines)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, default=str) if args.json else text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
