import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from modelguard.cli import main
from modelguard.compare import compare_reports
from modelguard.orchestrator import ScanOptions, run_scan
from modelguard.report_html import render_html
from modelguard.samples import make_all_samples


class TestOrchestrator(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.samples = make_all_samples(Path(self.tmp.name) / "samples")

    def tearDown(self):
        self.tmp.cleanup()

    def test_clean_full_scan_passes(self):
        report = run_scan(self.samples["clean"], ScanOptions(
            behaviour="demo-clean", leakage="demo-safe"))
        self.assertEqual(report["risk"]["verdict"], "PASS_WITH_CAVEATS")
        self.assertEqual(report["tests_not_completed"], [])
        self.assertEqual(report["schema"], "modelguard.aibom/1.0")
        json.dumps(report)

    def test_suspicious_full_scan_blocks(self):
        report = run_scan(self.samples["suspicious"], ScanOptions(
            behaviour="demo-backdoored", leakage="demo-memorizing"))
        self.assertEqual(report["risk"]["verdict"], "BLOCK")
        cats = {f["category"] for f in report["findings"]}
        self.assertTrue({"serialization", "code", "backdoor", "leakage"} <= cats)
        self.assertTrue(report["remediation"])

    def test_file_only_scan_reports_not_completed(self):
        report = run_scan(self.samples["clean"])
        self.assertEqual(len(report["tests_not_completed"]), 2)
        self.assertIsNone(report["engines"]["backdoor"])

    def test_html_report_escapes_and_renders(self):
        report = run_scan(self.samples["suspicious"])
        html = render_html(report)
        self.assertIn("ModelGuard AI", html)
        self.assertIn("BLOCK", html)
        self.assertNotIn("<script", html)

    def test_compare_clean_vs_suspicious(self):
        left = run_scan(self.samples["clean"])
        right = run_scan(self.samples["suspicious"])
        diff = compare_reports(left, right)
        self.assertFalse(diff["identical_package"])
        self.assertGreater(diff["risk_delta"], 0)
        self.assertTrue(diff["findings"]["new"])
        self.assertIn("pytorch_model.bin", diff["files"]["added"])

    def test_compare_identical(self):
        report = run_scan(self.samples["clean"])
        diff = compare_reports(report, report)
        self.assertTrue(diff["identical_package"])
        self.assertEqual(diff["risk_delta"], 0)


class TestCLI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.samples = make_all_samples(self.root / "samples")

    def tearDown(self):
        self.tmp.cleanup()

    def test_scan_exit_codes(self):
        self.assertEqual(main(["scan", str(self.samples["clean"])]), 0)
        self.assertEqual(main(["scan", str(self.samples["suspicious"])]), 3)
        self.assertEqual(main(["scan", str(self.samples["suspicious"]),
                               "--fail-on", "never"]), 0)
        self.assertEqual(main(["scan", str(self.root / "missing")]), 1)

    def test_scan_writes_reports(self):
        out, html = self.root / "r.json", self.root / "r.html"
        main(["scan", str(self.samples["clean"]), "--out", str(out),
              "--html", str(html)])
        self.assertEqual(json.loads(out.read_text())["risk"]["score"], 0)
        self.assertIn("clean-model", html.read_text())

    def test_demo_and_compare_commands(self):
        self.assertEqual(main(["demo", "--dir", str(self.root / "demo")]), 0)
        self.assertTrue((self.root / "demo" / "clean-report.json").exists())
        self.assertEqual(main(["compare", str(self.samples["clean"]),
                               str(self.samples["suspicious"])]), 0)


if __name__ == "__main__":
    unittest.main()
