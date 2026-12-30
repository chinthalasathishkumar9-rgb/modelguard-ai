"""Synthetic sample packages for demo / benchmark / tests.

Everything here is safe and synthetic. The "suspicious" pickle is *created*
with pickle.dumps of an object whose __reduce__ names os.system — dumps
does not execute it, and ModelGuard never loads it; it exists so the
opcode inspector has a realistic dangerous pattern to detect. Never
unpickle sample files from any source, including this one.
"""
from __future__ import annotations

import json
import os
import pickle  # only to *create* the synthetic fixture; never to load
import struct
from pathlib import Path

from .safetensors_inspect import build_safetensors


def _write(root: Path, rel: str, data: bytes | str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data.encode() if isinstance(data, str) else data)


def _clean_weights() -> bytes:
    return build_safetensors(
        {"embed.weight": ("F32", [4, 4], struct.pack("<16f", *range(16))),
         "classifier.weight": ("F32", [2, 4], struct.pack("<8f", *range(8))),
         "classifier.bias": ("F32", [2], struct.pack("<2f", 0.1, -0.1))},
        metadata={"format": "pt", "modelguard_sample": "clean"})


def make_clean_package(root: Path, name: str = "clean-model") -> Path:
    pkg = root / name
    _write(pkg, "config.json", json.dumps({
        "model_type": "toy-sentiment", "architectures": ["ToyForSequenceClassification"],
        "vocab_size": 30522, "hidden_size": 768, "num_hidden_layers": 2,
        "torch_dtype": "float32"}, indent=2))
    _write(pkg, "model.safetensors", _clean_weights())
    _write(pkg, "tokenizer_config.json", json.dumps({"tokenizer_class": "ToyTokenizer"}))
    _write(pkg, "requirements.txt", "torch==2.4.1\ntransformers==4.44.2\nsafetensors==0.4.5\n")
    _write(pkg, "README.md", "# Clean Toy Model\n\nSynthetic sample for ModelGuard AI. "
                             "Training data: synthetic. Intended use: scanner demo. "
                             "Limitations: not a real model. Licence: MIT.\n")
    return pkg


class _HarmlessMarker:
    """__reduce__ naming os.system — the classic pickle RCE pattern.
    Serialising this is safe; loading it would not be. ModelGuard only
    disassembles the opcodes."""
    def __reduce__(self):
        return (os.system, ("echo modelguard-synthetic-marker",))


def make_suspicious_package(root: Path, name: str = "suspicious-model") -> Path:
    pkg = root / name
    _write(pkg, "config.json", json.dumps({
        "model_type": "toy-sentiment", "architectures": ["ToyForSequenceClassification"],
        "trust_remote_code": True,
        "auto_map": {"AutoModel": "modeling_toy.ToyModel"}}, indent=2))
    _write(pkg, "pytorch_model.bin", pickle.dumps(_HarmlessMarker(), protocol=4))
    _write(pkg, "modeling_toy.py",
           "# Custom code shipped with weights (synthetic sample).\n"
           "class ToyModel:\n    pass\n")
    _write(pkg, "install.sh", "#!/bin/sh\necho synthetic install script\n")
    _write(pkg, "requirements.txt",
           "torch\ntransformers>=4.0\nhelper @ https://example.invalid/helper.whl\n")
    _write(pkg, "weights.txt", b"MZ" + b"\x00" * 128)  # PE magic, text extension
    return pkg


def make_all_samples(root: str | Path) -> dict[str, Path]:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    return {"clean": make_clean_package(root),
            "suspicious": make_suspicious_package(root)}
