"""Explainable risk scoring.

The score is an *assessment*, not proof of safety. It is built only from
evidence-linked findings, caps each category so one noisy check cannot
dominate, and always reports what was confirmed, what is merely
suspicious, and which tests were not completed.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .models import Finding, FindingStatus, Severity

CATEGORY_CAPS = {"serialization": 60, "code": 50, "file": 40, "dependency": 25,
                 "metadata": 15, "backdoor": 60, "leakage": 60}


@dataclass
class RiskAssessment:
    score: int                 # 0 (no findings) .. 100 (block deployment)
    grade: str                 # A..F
    verdict: str               # PASS_WITH_CAVEATS | REVIEW | BLOCK
    confirmed: int
    suspicious: int
    not_completed: list[str] = field(default_factory=list)
    by_severity: dict[str, int] = field(default_factory=dict)
    by_category: dict[str, int] = field(default_factory=dict)  # points per category
    explanation: list[str] = field(default_factory=list)

    def to_dict(self):
        return self.__dict__.copy()


def assess_risk(findings: list[Finding],
                tests_not_completed: list[str] | None = None) -> RiskAssessment:
    tests_not_completed = tests_not_completed or []
    by_cat_points: Counter[str] = Counter()
    explanation: list[str] = []
    for f in findings:
        pts = f.severity.weight
        if f.status == FindingStatus.SUSPICIOUS:
            pts = round(pts * 0.6)
        if pts:
            by_cat_points[f.category] += pts
            explanation.append(
                f"+{pts} [{f.severity.value}/{f.status.value}] {f.title}"
                + (f" ({f.file})" if f.file else ""))
    capped = {c: min(p, CATEGORY_CAPS.get(c, 40)) for c, p in by_cat_points.items()}
    score = min(100, sum(capped.values()))
    # A confirmed critical finding blocks regardless of arithmetic.
    has_critical = any(f.severity == Severity.CRITICAL
                       and f.status == FindingStatus.CONFIRMED for f in findings)
    if has_critical:
        score = max(score, 80)
    verdict = "BLOCK" if (has_critical or score >= 60) else \
        "REVIEW" if score >= 25 else "PASS_WITH_CAVEATS"
    grade = ("A" if score < 10 else "B" if score < 25 else "C" if score < 45
             else "D" if score < 70 else "F")
    if tests_not_completed:
        explanation.append(
            "Not completed (score does not cover these): "
            + ", ".join(tests_not_completed))
    explanation.append(
        "This score is an evidence-based assessment, not proof the model is safe.")
    return RiskAssessment(
        score=score, grade=grade, verdict=verdict,
        confirmed=sum(f.status == FindingStatus.CONFIRMED for f in findings),
        suspicious=sum(f.status == FindingStatus.SUSPICIOUS for f in findings),
        not_completed=tests_not_completed,
        by_severity=dict(Counter(f.severity.value for f in findings)),
        by_category=dict(capped), explanation=explanation)
