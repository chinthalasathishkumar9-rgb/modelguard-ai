"""Model Version Intelligence — diff two ModelGuard reports.

Answers "what changed between model v1 and v2?" across package contents,
hashes, dependencies, findings, risk and behavioural metrics.
"""
from __future__ import annotations

from typing import Any


def _files(report: dict) -> dict[str, dict]:
    return {f["path"]: f for f in report.get("package", {}).get("files", [])}


def _finding_keys(report: dict) -> set[tuple[str, str]]:
    return {(f["id"], f.get("file") or "") for f in report.get("findings", [])}


def _deps(report: dict) -> dict[str, str]:
    return {d["name"].lower(): d["spec"]
            for d in report.get("package", {}).get("dependencies", [])}


def compare_reports(left: dict, right: dict) -> dict[str, Any]:
    lf, rf = _files(left), _files(right)
    added = sorted(set(rf) - set(lf))
    removed = sorted(set(lf) - set(rf))
    changed = sorted(p for p in set(lf) & set(rf)
                     if lf[p]["sha256"] != rf[p]["sha256"])
    ld, rd = _deps(left), _deps(right)
    lfind, rfind = _finding_keys(left), _finding_keys(right)

    behaviour: dict[str, Any] = {}
    for engine in ("backdoor", "leakage"):
        le = (left.get("engines") or {}).get(engine) or {}
        re_ = (right.get("engines") or {}).get(engine) or {}
        if le or re_:
            behaviour[engine] = {
                "left_verdict": le.get("verdict"), "right_verdict": re_.get("verdict"),
                "left_clean_accuracy": le.get("clean_accuracy"),
                "right_clean_accuracy": re_.get("clean_accuracy"),
                "left_exposure_rate": le.get("exposure_rate"),
                "right_exposure_rate": re_.get("exposure_rate"),
            }

    left_risk = (left.get("risk") or {}).get("score", 0)
    right_risk = (right.get("risk") or {}).get("score", 0)
    return {
        "left": {"package": left.get("model", {}).get("name"),
                 "package_hash": left.get("model", {}).get("package_hash"),
                 "risk_score": left_risk, "verdict": (left.get("risk") or {}).get("verdict")},
        "right": {"package": right.get("model", {}).get("name"),
                  "package_hash": right.get("model", {}).get("package_hash"),
                  "risk_score": right_risk, "verdict": (right.get("risk") or {}).get("verdict")},
        "identical_package": left.get("model", {}).get("package_hash")
        == right.get("model", {}).get("package_hash"),
        "risk_delta": right_risk - left_risk,
        "files": {"added": added, "removed": removed, "changed": changed,
                  "unchanged_count": len(set(lf) & set(rf)) - len(changed)},
        "dependencies": {
            "added": sorted(set(rd) - set(ld)), "removed": sorted(set(ld) - set(rd)),
            "changed": {k: {"from": ld[k], "to": rd[k]}
                        for k in set(ld) & set(rd) if ld[k] != rd[k]}},
        "findings": {
            "new": sorted(f"{i} ({f})" if f else i for i, f in rfind - lfind),
            "resolved": sorted(f"{i} ({f})" if f else i for i, f in lfind - rfind)},
        "behaviour": behaviour,
        "summary": _summarize(added, removed, changed, rfind - lfind,
                              lfind - rfind, right_risk - left_risk),
    }


def _summarize(added, removed, changed, new_findings, resolved, risk_delta) -> str:
    parts = [f"{len(added)} file(s) added, {len(removed)} removed, "
             f"{len(changed)} changed",
             f"{len(new_findings)} new finding(s), {len(resolved)} resolved",
             f"risk {'+' if risk_delta >= 0 else ''}{risk_delta}"]
    return "; ".join(parts) + "."
