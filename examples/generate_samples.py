#!/usr/bin/env python3
"""Generate the synthetic clean + suspicious sample packages.

    PYTHONPATH=src python3 examples/generate_samples.py [output-dir]

Safe and synthetic: the suspicious pickle is only ever *created* (dumps
does not execute) and ModelGuard only disassembles it. Never unpickle it.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from modelguard.samples import make_all_samples

if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "examples/output/samples")
    for name, path in make_all_samples(out).items():
        print(f"{name}: {path}")
