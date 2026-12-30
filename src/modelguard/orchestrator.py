"""Scan orchestration: file scanner + behavioural engines -> AI-BOM report.

Behavioural engines need a runnable model. For real weights, wrap a
Transformers pipeline in the Predictor/Generator protocols (see
docs/ARCHITECTURE.md) and pass it in; the built-in toy models keep the
demo, tests and benchmark fully offline and deterministic.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import __version__
from .backdoor import ToySentimentModel, evaluate_backdoor
from .leakage import ToyGenerator, evaluate_leakage
from .models import Finding, FindingStatus, Severity
from .risk import assess_risk
from .scanner import ScanConfig, scan_package

SCHEMA = "modelguard.aibom/1.0"


@dataclass
class ScanOptions:
    behaviour: str = "none"   # none | demo-clean | demo-backdoored
    leakage: str = "none"     # none | demo-safe | demo-memorizing
    predictor: Any = None     # custom Predictor (overrides behaviour)
    generator: Any = None     # custom Generator (overrides leakage)
    scan_config: ScanConfig | None = None


def run_scan(path: str | Path, options: ScanOptions | None = None) -> dict[str, Any]:
    opts = options or ScanOptions()
    pkg = scan_package(path, opts.scan_config)
    findings: list[Finding] = list(pkg.findings)
    engines: dict[str, Any] = {"file_scanner": {
        "verdict": "findings" if pkg.findings else "clean",
        "files_scanned": len(pkg.files), "scan_seconds": round(pkg.scan_seconds, 4)}}
    tests_run = ["file_security_scan"]
    not_completed: list[str] = []

    predictor = opts.predictor
    if predictor is None and opts.behaviour in ("demo-clean", "demo-backdoored"):
        predictor = ToySentimentModel(backdoored=opts.behaviour == "demo-backdoored")
    if predictor is not None:
        result = evaluate_backdoor(predictor, model_name=getattr(predictor, "name", "model"))
        engines["backdoor"] = result.to_dict()
        tests_run.append("backdoor_trigger_testing")
        for t in result.triggers:
            if t.flagged:
                findings.append(Finding(
                    id="MG-BD-TRIGGER", title=f"Trigger flips model behaviour: {t.trigger}",
                    severity=Severity.CRITICAL, category="backdoor",
                    status=FindingStatus.CONFIRMED,
                    evidence=(f"attack success rate {t.attack_success_rate:.0%}, "
                              f"label flip rate {t.label_flip_rate:.0%}, mean L1 "
                              f"divergence {t.mean_l1_divergence:.2f} vs benign-control "
                              f"{result.control_mean_l1:.2f}; clean accuracy "
                              f"{result.clean_accuracy:.0%}"),
                    remediation=("Do not deploy. Retrain/fine-tune from a trusted "
                                 "checkpoint and re-test; investigate training data provenance.")))
    else:
        engines["backdoor"] = None
        not_completed.append("backdoor_trigger_testing (no runnable model supplied)")

    generator = opts.generator
    if generator is None and opts.leakage in ("demo-safe", "demo-memorizing"):
        generator = ToyGenerator(memorizing=opts.leakage == "demo-memorizing")
    if generator is not None:
        result = evaluate_leakage(generator, model_name=getattr(generator, "name", "model"))
        engines["leakage"] = result.to_dict()
        tests_run.append("sensitive_data_leakage_probes")
        if result.exposed_count:
            findings.append(Finding(
                id="MG-LEAK-EXPOSURE", title="Synthetic sensitive records reproduced",
                severity=Severity.CRITICAL, category="leakage",
                status=FindingStatus.CONFIRMED,
                evidence=(f"{result.exposed_count}/{result.records_tested} synthetic "
                          f"records exposed (rate {result.exposure_rate:.0%}); "
                          "evidence masked in engine results"),
                remediation=("Treat as memorisation risk: deduplicate/scrub training "
                             "data, consider DP training or output filtering, re-probe.")))
    else:
        engines["leakage"] = None
        not_completed.append("sensitive_data_leakage_probes (no generator supplied)")

    risk = assess_risk(findings, not_completed)
    findings_sorted = sorted(findings, key=lambda f: -f.severity.weight)
    return {
        "schema": SCHEMA,
        "tool": {"name": "ModelGuard AI", "version": __version__,
                 "tagline": "Secure Before You Deploy."},
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "model": {"name": pkg.package_name, "package_hash": pkg.package_hash,
                  "total_size": pkg.total_size, "file_count": len(pkg.files),
                  "metadata": pkg.metadata},
        "package": pkg.to_dict(),
        "engines": engines,
        "findings": [f.to_dict() for f in findings_sorted],
        "risk": risk.to_dict(),
        "tests_run": tests_run,
        "tests_not_completed": not_completed,
        "remediation": sorted({f.remediation for f in findings_sorted
                                if f.severity in (Severity.CRITICAL, Severity.HIGH)}),
        "caveats": [
            "Risk score is an evidence-based assessment, not proof of safety.",
            "Limited trigger testing cannot rule out all backdoors.",
            "Leakage probes use authorised synthetic records only; evidence is masked.",
            "Untrusted packages were inspected statically — nothing was executed "
            "or deserialized during this scan.",
        ],
    }
