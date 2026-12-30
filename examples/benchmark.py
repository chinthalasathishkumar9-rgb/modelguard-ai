#!/usr/bin/env python3
"""ModelGuard benchmark on labelled synthetic packages.

Generates clean variants and suspicious variants (each with a different
planted issue), scans them, and reports detection rate, false-alarm rate
and mean scan time. These are synthetic fixtures — the numbers validate
the scanner's plumbing and rules, not real-world detection performance.
See docs/BENCHMARK.md for honest limitations.

    PYTHONPATH=src python3 examples/benchmark.py [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import pickle
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from modelguard.orchestrator import ScanOptions, run_scan
from modelguard.samples import _HarmlessMarker, make_clean_package


def _clone(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst)
    return dst


def build_labelled(root: Path) -> list[tuple[Path, bool, str]]:
    """(package, is_suspicious, planted_issue)"""
    base = make_clean_package(root, "base")
    cases: list[tuple[Path, bool, str]] = []
    for i in range(6):  # clean variants: harmless metadata tweaks
        pkg = _clone(base, root / f"clean-{i}")
        cfg = json.loads((pkg / "config.json").read_text())
        cfg["hidden_size"] = 512 + 128 * i
        (pkg / "config.json").write_text(json.dumps(cfg))
        (pkg / "README.md").write_text(f"# Clean variant {i}\nSynthetic.\n")
        cases.append((pkg, False, "none"))

    def suspicious(name: str, issue: str, mutate) -> None:
        pkg = _clone(base, root / name)
        mutate(pkg)
        cases.append((pkg, True, issue))

    suspicious("susp-pickle-exec", "pickle RCE pattern",
               lambda p: (p / "pytorch_model.bin").write_bytes(
                   pickle.dumps(_HarmlessMarker(), protocol=4)))
    suspicious("susp-remote-code", "trust_remote_code",
               lambda p: (p / "config.json").write_text(json.dumps(
                   {"model_type": "toy", "trust_remote_code": True})))
    suspicious("susp-script", "install script",
               lambda p: (p / "setup.sh").write_text("#!/bin/sh\necho hi\n"))
    suspicious("susp-executable", "embedded ELF",
               lambda p: (p / "helper").write_bytes(b"\x7fELF" + b"\x00" * 64))
    suspicious("susp-disguised", "pickle as .safetensors",
               lambda p: (p / "model.safetensors").write_bytes(pickle.dumps([1])))
    suspicious("susp-dep-url", "URL dependency",
               lambda p: (p / "requirements.txt").write_text(
                   "helper @ https://example.invalid/h.whl\n"))
    suspicious("susp-python-code", "custom python + setup.py",
               lambda p: (p / "setup.py").write_text("# synthetic\n"))
    suspicious("susp-mismatch", "PE magic in .json",
               lambda p: (p / "extra.json").write_bytes(b"MZ" + b"\x00" * 32))
    return cases


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", help="also write results JSON here")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="modelguard-bench-") as tmp:
        cases = build_labelled(Path(tmp))
        rows, times = [], []
        tp = fp = tn = fn = 0
        for pkg, is_suspicious, issue in cases:
            start = time.perf_counter()
            report = run_scan(pkg, ScanOptions())
            elapsed = time.perf_counter() - start
            times.append(elapsed)
            flagged = report["risk"]["verdict"] in ("REVIEW", "BLOCK")
            if is_suspicious and flagged:
                tp += 1
            elif is_suspicious:
                fn += 1
            elif flagged:
                fp += 1
            else:
                tn += 1
            rows.append({"package": pkg.name, "label": "suspicious" if is_suspicious else "clean",
                         "planted_issue": issue, "verdict": report["risk"]["verdict"],
                         "risk_score": report["risk"]["score"], "flagged": flagged,
                         "scan_seconds": round(elapsed, 4)})
    detection = tp / (tp + fn) if tp + fn else 0.0
    false_alarm = fp / (fp + tn) if fp + tn else 0.0
    print(f"{'package':22} {'label':11} {'verdict':18} {'score':>5}  planted issue")
    for r in rows:
        print(f"{r['package']:22} {r['label']:11} {r['verdict']:18} "
              f"{r['risk_score']:>5}  {r['planted_issue']}")
    summary = {
        "packages": len(rows), "suspicious": tp + fn, "clean": fp + tn,
        "true_positives": tp, "false_negatives": fn,
        "false_positives": fp, "true_negatives": tn,
        "detection_rate": round(detection, 4),
        "false_alarm_rate": round(false_alarm, 4),
        "mean_scan_seconds": round(sum(times) / len(times), 4),
        "rows": rows,
        "note": "Synthetic labelled fixtures; validates rules/plumbing, "
                "not real-world detection performance. See docs/BENCHMARK.md.",
    }
    print(f"\nDetection rate : {detection:.1%} ({tp}/{tp+fn} suspicious flagged)")
    print(f"False alarms   : {false_alarm:.1%} ({fp}/{fp+tn} clean flagged)")
    print(f"Mean scan time : {summary['mean_scan_seconds']:.4f}s per package")
    if args.json:
        Path(args.json).write_text(json.dumps(summary, indent=2))
        print(f"Wrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
