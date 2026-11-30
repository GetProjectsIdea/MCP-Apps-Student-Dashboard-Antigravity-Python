"""Pure-Python statistics for a class marks dataset (no numpy needed)."""

from __future__ import annotations

import statistics
from typing import Any

from .datasets import Dataset, DatasetError

# Grade bands commonly used on a 10-point scale in Indian universities.
GRADE_BANDS: list[tuple[str, float]] = [("O", 90), ("A+", 80), ("A", 70), ("B+", 60), ("B", 50), ("C", 40), ("F", 0)]


def grade_for(mark: float, pass_mark: float = 40) -> str:
    if mark < pass_mark:
        return "F"
    for grade, floor in GRADE_BANDS:
        if mark >= floor and grade != "F":
            return grade
    return "C"


def _check_pass_mark(pass_mark: float) -> float:
    try:
        pm = float(pass_mark)
    except (TypeError, ValueError):
        raise DatasetError("pass_mark must be a number") from None
    if not 0 <= pm <= 100:
        raise DatasetError("pass_mark must be between 0 and 100")
    return pm


def histogram(marks: list[float], width: int = 10) -> list[dict[str, Any]]:
    bins = []
    for lo in range(0, 100, width):
        hi = lo + width - 1 if lo + width < 100 else 100
        count = sum(1 for m in marks if lo <= m <= hi + (0.999 if hi < 100 else 0))
        bins.append({"label": f"{lo}-{hi}", "from": lo, "to": hi, "count": count})
    return bins


def subject_stats(ds: Dataset, subject: str, pass_mark: float = 40, top: int = 5) -> dict[str, Any]:
    """Statistics for one subject, ready for the dashboard and for plain text."""
    if subject not in ds.subjects:
        raise DatasetError(f"unknown subject {subject!r}; choose one of: {', '.join(ds.subjects)}")
    pm = _check_pass_mark(pass_mark)
    marks = ds.marks_for(subject)
    present = [s for s in ds.students if s.marks.get(subject) is not None]
    absent = len(ds.students) - len(present)
    grades = {g: 0 for g, _ in GRADE_BANDS}
    for m in marks:
        grades[grade_for(m, pm)] += 1
    passed = sum(1 for m in marks if m >= pm)
    ranked = sorted(present, key=lambda s: (-s.marks[subject], s.roll))  # type: ignore[operator]
    at_risk = sorted((s for s in present if s.marks[subject] < pm), key=lambda s: (s.marks[subject], s.roll))  # type: ignore[operator]
    return {
        "subject": subject,
        "pass_mark": pm,
        "students": len(ds.students),
        "appeared": len(marks),
        "absent": absent,
        "mean": round(statistics.fmean(marks), 2) if marks else None,
        "median": round(statistics.median(marks), 2) if marks else None,
        "std_dev": round(statistics.pstdev(marks), 2) if len(marks) > 1 else 0.0,
        "min": min(marks) if marks else None,
        "max": max(marks) if marks else None,
        "passed": passed,
        "pass_rate": round(100 * passed / len(marks), 1) if marks else 0.0,
        "grades": grades,
        "histogram": histogram(marks),
        "toppers": [{"roll": s.roll, "name": s.name, "mark": s.marks[subject]} for s in ranked[:top]],
        "at_risk": [{"roll": s.roll, "name": s.name, "mark": s.marks[subject]} for s in at_risk],
    }


def class_overview(ds: Dataset, pass_mark: float = 40, top: int = 5) -> dict[str, Any]:
    """Whole-class summary: per-subject averages, pass rates and overall ranking."""
    pm = _check_pass_mark(pass_mark)
    per_subject = []
    for subject in ds.subjects:
        st = subject_stats(ds, subject, pm, top=0)
        per_subject.append({k: st[k] for k in ("subject", "mean", "median", "pass_rate", "appeared", "absent", "min", "max")})
    totals = []
    for s in ds.students:
        got = [m for m in s.marks.values() if m is not None]
        pct = round(statistics.fmean(got), 2) if got else 0.0
        backlogs = [sub for sub, m in s.marks.items() if m is not None and m < pm]
        totals.append({"roll": s.roll, "name": s.name, "percentage": pct, "backlogs": backlogs})
    ranked = sorted(totals, key=lambda t: (-t["percentage"], t["roll"]))
    all_clear = sum(1 for t in totals if not t["backlogs"])
    hardest = min(per_subject, key=lambda p: (p["pass_rate"], p["mean"] or 0))
    return {
        "dataset": ds.name,
        "students": len(ds.students),
        "subjects": ds.subjects,
        "pass_mark": pm,
        "class_average": round(statistics.fmean(t["percentage"] for t in totals), 2),
        "all_clear": all_clear,
        "all_clear_rate": round(100 * all_clear / len(totals), 1),
        "hardest_subject": hardest["subject"],
        "per_subject": per_subject,
        "toppers": ranked[:top],
        "with_backlogs": [t for t in sorted(totals, key=lambda t: (-len(t["backlogs"]), t["percentage"])) if t["backlogs"]],
    }


def overview_text(ov: dict[str, Any]) -> str:
    """Plain-text version for text-only MCP clients (Antigravity CLI/IDE, other agents)."""
    lines = [
        f"Class dashboard: {ov['dataset']} ({ov['students']} students, pass mark {ov['pass_mark']:g})",
        f"Class average {ov['class_average']}% | all subjects cleared: {ov['all_clear']} ({ov['all_clear_rate']}%) | hardest subject: {ov['hardest_subject']}",
        "Per subject (mean / median / pass rate):",
    ]
    for p in ov["per_subject"]:
        lines.append(f"  - {p['subject']}: {p['mean']} / {p['median']} / {p['pass_rate']}% ({p['absent']} absent)")
    lines.append("Top students: " + ", ".join(f"{t['name']} ({t['percentage']}%)" for t in ov["toppers"]))
    if ov["with_backlogs"]:
        shown = ov["with_backlogs"][:5]
        lines.append(f"Students with backlogs: {len(ov['with_backlogs'])}; most at risk: " + ", ".join(f"{t['name']} [{', '.join(t['backlogs'])}]" for t in shown))
    return "\n".join(lines)


def subject_text(st: dict[str, Any]) -> str:
    lines = [
        f"{st['subject']}: mean {st['mean']}, median {st['median']}, std dev {st['std_dev']}, range {st['min']:g}-{st['max']:g}",
        f"Pass rate {st['pass_rate']}% ({st['passed']}/{st['appeared']} passed at {st['pass_mark']:g}, {st['absent']} absent)",
        "Grades: " + ", ".join(f"{g} {n}" for g, n in st["grades"].items()),
    ]
    if st["at_risk"]:
        lines.append("Below pass mark: " + ", ".join(f"{s['name']} ({s['mark']:g})" for s in st["at_risk"]))
    return "\n".join(lines)
