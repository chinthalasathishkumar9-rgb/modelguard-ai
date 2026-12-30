"""ModelGuard AI CLI — scan / compare / demo, CI-friendly exit codes.

Exit codes: 0 = PASS_WITH_CAVEATS, 2 = REVIEW, 3 = BLOCK, 1 = error.
Use ``--fail-on review|block|never`` to tune the gate.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .compare import compare_reports
from .models import dumps
from .orchestrator import ScanOptions, run_scan
from .report_html import render_html
from .samples import make_all_samples

EXIT = {"PASS_WITH_CAVEATS": 0, "REVIEW": 2, "BLOCK": 3}


def _gate(verdict: str, fail_on: str) -> int:
    if fail_on == "never":
        return 0
    if fail_on == "block":
        return 3 if verdict == "BLOCK" else 0
    return EXIT.get(verdict, 1)  # fail_on == review (default)


def _print_summary(report: dict) -> None:
    risk = report["risk"]
    print(f"ModelGuard AI — {report['model']['name']}")
    print(f"  package hash : {report['model']['package_hash']}")
    print(f"  files        : {report['model']['file_count']} "
          f"({report['model']['total_size']:,} bytes)")
    print(f"  risk         : {risk['score']}/100 grade {risk['grade']} "
          f"verdict {risk['verdict']}")
    print(f"  findings     : {risk['confirmed']} confirmed, "
          f"{risk['suspicious']} suspicious")
    for f in report["findings"]:
        loc = f" ({f['file']})" if f.get("file") else ""
        print(f"   [{f['severity'].upper():8}] {f['id']}: {f['title']}{loc}")
    if report["tests_not_completed"]:
        print("  not completed: " + "; ".join(report["tests_not_completed"]))
    print("  Note: score is an assessment, not proof of safety.")


def _write_reports(report: dict, out: str | None, html_out: str | None) -> None:
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(dumps(report))
        print(f"  JSON report  : {out}")
    if html_out:
        Path(html_out).parent.mkdir(parents=True, exist_ok=True)
        Path(html_out).write_text(render_html(report))
        print(f"  HTML report  : {html_out}")


def cmd_scan(args) -> int:
    report = run_scan(args.path, ScanOptions(behaviour=args.behaviour,
                                             leakage=args.leakage))
    _print_summary(report)
    _write_reports(report, args.out, args.html)
    if args.json:
        print(dumps(report))
    return _gate(report["risk"]["verdict"], args.fail_on)


def cmd_compare(args) -> int:
    def load(p: str) -> dict:
        path = Path(p)
        if path.suffix == ".json" and path.is_file():
            data = json.loads(path.read_text())
            if data.get("schema", "").startswith("modelguard.aibom"):
                return data
        return run_scan(path)
    diff = compare_reports(load(args.left), load(args.right))
    print(dumps(diff))
    if args.out:
        Path(args.out).write_text(dumps(diff))
    return 0


def cmd_demo(args) -> int:
    out_dir = Path(args.dir)
    samples = make_all_samples(out_dir / "samples")
    print(f"Synthetic samples written to {out_dir / 'samples'}")
    worst = 0
    plans = [("clean", "demo-clean", "demo-safe"),
             ("suspicious", "demo-backdoored", "demo-memorizing")]
    for key, behaviour, leakage in plans:
        report = run_scan(samples[key], ScanOptions(behaviour=behaviour,
                                                    leakage=leakage))
        _print_summary(report)
        _write_reports(report, str(out_dir / f"{key}-report.json"),
                       str(out_dir / f"{key}-report.html"))
        worst = max(worst, EXIT.get(report["risk"]["verdict"], 0))
    print("Demo complete. Clean package should PASS_WITH_CAVEATS; "
          "suspicious package should BLOCK.")
    return 0 if args.fail_on == "never" else worst


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="modelguard",
                                     description="ModelGuard AI — Secure Before You Deploy.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("scan", help="scan a model package dir/archive/file")
    p.add_argument("path")
    p.add_argument("--out", help="write AI-BOM JSON report here")
    p.add_argument("--html", help="write HTML report here")
    p.add_argument("--json", action="store_true", help="also print JSON to stdout")
    p.add_argument("--behaviour", default="none",
                   choices=["none", "demo-clean", "demo-backdoored"],
                   help="behavioural model to test (demo toy models)")
    p.add_argument("--leakage", default="none",
                   choices=["none", "demo-safe", "demo-memorizing"])
    p.add_argument("--fail-on", default="review", choices=["review", "block", "never"])
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("compare", help="compare two packages or AI-BOM reports")
    p.add_argument("left")
    p.add_argument("right")
    p.add_argument("--out")
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("demo", help="generate synthetic samples and scan them")
    p.add_argument("--dir", default="examples/output")
    p.add_argument("--fail-on", default="never", choices=["review", "block", "never"])
    p.set_defaults(func=cmd_demo)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
