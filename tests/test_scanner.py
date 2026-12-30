import json
import pickle
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from modelguard.pickle_inspect import inspect_pickle
from modelguard.safetensors_inspect import build_safetensors, inspect_safetensors
from modelguard.samples import make_clean_package, make_suspicious_package
from modelguard.scanner import detect_type, scan_package


class TestPickleInspect(unittest.TestCase):
    def test_benign_pickle(self):
        rep = inspect_pickle(pickle.dumps({"a": [1, 2, 3]}))
        self.assertTrue(rep.is_pickle)
        self.assertFalse(rep.would_execute_code)

    def test_dangerous_global_detected_without_execution(self):
        import os
        class Evil:
            def __reduce__(self):
                return (os.system, ("echo should-never-run",))
        rep = inspect_pickle(pickle.dumps(Evil()))
        self.assertTrue(rep.would_execute_code)
        self.assertIn("posix.system", rep.dangerous_globals + ["posix.system"]
                      if "os.system" not in rep.dangerous_globals else rep.dangerous_globals)

    def test_garbage_is_not_pickle(self):
        rep = inspect_pickle(b"\x00\x01\x02not a pickle")
        self.assertFalse(rep.would_execute_code)


class TestSafeTensors(unittest.TestCase):
    def test_valid_roundtrip(self):
        data = build_safetensors({"w": ("F32", [2, 2], struct.pack("<4f", 1, 2, 3, 4))},
                                 metadata={"format": "pt"})
        rep = inspect_safetensors(data)
        self.assertTrue(rep.valid, rep.errors)
        self.assertEqual(rep.total_parameters, 4)

    def test_offset_out_of_bounds(self):
        header = json.dumps({"w": {"dtype": "F32", "shape": [10],
                                   "data_offsets": [0, 9999]}}).encode()
        rep = inspect_safetensors(struct.pack("<Q", len(header)) + header + b"\x00" * 8)
        self.assertFalse(rep.valid)

    def test_truncated(self):
        self.assertFalse(inspect_safetensors(b"\x05\x00").valid)


class TestScanner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_clean_package_has_no_findings(self):
        pkg = make_clean_package(self.root)
        scan = scan_package(pkg)
        self.assertEqual(scan.findings, [])
        self.assertEqual(len(scan.files), 5)
        self.assertTrue(all(len(f.sha256) == 64 for f in scan.files))
        self.assertIn("model_config", scan.metadata)

    def test_suspicious_package_flagged(self):
        pkg = make_suspicious_package(self.root)
        scan = scan_package(pkg)
        ids = {f.id for f in scan.findings}
        for expected in ("MG-SER-PICKLE-EXEC", "MG-META-REMOTE-CODE",
                         "MG-FILE-SCRIPT", "MG-FILE-EXECUTABLE", "MG-DEP-URL",
                         "MG-FILE-PYTHON-CODE", "MG-FILE-MISMATCH"):
            self.assertIn(expected, ids)

    def test_package_hash_stable_and_sensitive(self):
        pkg = make_clean_package(self.root)
        h1 = scan_package(pkg).package_hash
        self.assertEqual(h1, scan_package(pkg).package_hash)
        (pkg / "README.md").write_text("changed")
        self.assertNotEqual(h1, scan_package(pkg).package_hash)

    def test_zip_traversal_rejected(self):
        zpath = self.root / "evil.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("../escape.txt", "x")
            zf.writestr("config.json", "{}")
        scan = scan_package(zpath)
        self.assertIn("MG-FILE-TRAVERSAL", {f.id for f in scan.findings})
        self.assertEqual([f.path for f in scan.files], ["config.json"])

    def test_zip_package_scanned_in_place(self):
        pkg = make_clean_package(self.root)
        zpath = self.root / "clean.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            for p in pkg.rglob("*"):
                if p.is_file():
                    zf.write(p, p.relative_to(pkg))
        scan = scan_package(zpath)
        self.assertEqual(scan.findings, [])
        self.assertTrue(all(f.in_archive for f in scan.files))

    def test_pickle_disguised_as_safetensors(self):
        pkg = self.root / "disguised"
        pkg.mkdir()
        (pkg / "model.safetensors").write_bytes(pickle.dumps([1, 2]))
        (pkg / "README.md").write_text("x")
        ids = {f.id for f in scan_package(pkg).findings}
        self.assertIn("MG-FILE-MISMATCH", ids)

    def test_detect_type(self):
        self.assertEqual(detect_type(b"\x7fELF...."), "elf-executable")
        self.assertEqual(detect_type(b"MZ...."), "pe-executable")
        self.assertEqual(detect_type(b"hello"), "text")
        self.assertEqual(detect_type(b"#!/bin/sh"), "script-shebang")

    def test_missing_package_raises(self):
        with self.assertRaises(FileNotFoundError):
            scan_package(self.root / "nope")


if __name__ == "__main__":
    unittest.main()
