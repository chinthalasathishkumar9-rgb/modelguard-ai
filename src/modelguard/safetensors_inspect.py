"""SafeTensors header parsing (no tensor data is loaded).

Format: 8-byte little-endian header length, then a JSON header mapping
tensor name -> {dtype, shape, data_offsets:[start,end]}, plus an optional
``__metadata__`` string map. We validate structure and offsets only.
A valid SafeTensors file is safer than pickle, but the *package* around it
(config, code, dependencies) still needs scanning.
"""
from __future__ import annotations

import json
import struct
from dataclasses import dataclass, field
from typing import Any

VALID_DTYPES = {"F64", "F32", "F16", "BF16", "I64", "I32", "I16", "I8",
                "U64", "U32", "U16", "U8", "BOOL", "F8_E4M3", "F8_E5M2"}
DTYPE_SIZES = {"F64": 8, "I64": 8, "U64": 8, "F32": 4, "I32": 4, "U32": 4,
               "F16": 2, "BF16": 2, "I16": 2, "U16": 2, "I8": 1, "U8": 1,
               "BOOL": 1, "F8_E4M3": 1, "F8_E5M2": 1}
MAX_HEADER = 100 * 1024 * 1024


@dataclass
class SafeTensorsReport:
    valid: bool
    tensor_count: int = 0
    total_parameters: int = 0
    dtypes: list[str] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)
    tensors: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def inspect_safetensors(data: bytes) -> SafeTensorsReport:
    rep = SafeTensorsReport(valid=False)
    if len(data) < 8:
        rep.errors.append("file shorter than 8-byte header length")
        return rep
    (header_len,) = struct.unpack("<Q", data[:8])
    if header_len == 0 or header_len > MAX_HEADER:
        rep.errors.append(f"implausible header length {header_len}")
        return rep
    if 8 + header_len > len(data):
        rep.errors.append("header extends beyond end of file")
        return rep
    try:
        header = json.loads(data[8:8 + header_len].decode("utf-8"))
    except Exception as exc:
        rep.errors.append(f"header is not valid JSON: {exc}")
        return rep
    if not isinstance(header, dict):
        rep.errors.append("header JSON is not an object")
        return rep

    data_len = len(data) - 8 - header_len
    dtypes: set[str] = set()
    for name, spec in header.items():
        if name == "__metadata__":
            if isinstance(spec, dict):
                rep.metadata = {str(k): str(v) for k, v in spec.items()}
            continue
        if not isinstance(spec, dict):
            rep.errors.append(f"tensor {name!r}: spec is not an object")
            continue
        dtype, shape, offsets = spec.get("dtype"), spec.get("shape"), spec.get("data_offsets")
        if dtype not in VALID_DTYPES:
            rep.errors.append(f"tensor {name!r}: unknown dtype {dtype!r}")
            continue
        if not (isinstance(shape, list) and all(isinstance(s, int) and s >= 0 for s in shape)):
            rep.errors.append(f"tensor {name!r}: invalid shape {shape!r}")
            continue
        if not (isinstance(offsets, list) and len(offsets) == 2
                and all(isinstance(o, int) for o in offsets)):
            rep.errors.append(f"tensor {name!r}: invalid data_offsets {offsets!r}")
            continue
        start, end = offsets
        count = 1
        for s in shape:
            count *= s
        expected = count * DTYPE_SIZES[dtype]
        if start < 0 or end < start or end > data_len:
            rep.errors.append(
                f"tensor {name!r}: offsets [{start},{end}] outside data region ({data_len} bytes)")
            continue
        if end - start != expected:
            rep.errors.append(
                f"tensor {name!r}: byte span {end-start} != shape*dtype size {expected}")
            continue
        dtypes.add(dtype)
        rep.tensor_count += 1
        rep.total_parameters += count
        if len(rep.tensors) < 200:
            rep.tensors.append({"name": name, "dtype": dtype, "shape": shape})
    rep.dtypes = sorted(dtypes)
    rep.valid = not rep.errors
    return rep


def build_safetensors(tensors: dict[str, tuple[str, list[int], bytes]],
                      metadata: dict[str, str] | None = None) -> bytes:
    """Construct a valid SafeTensors file (used for synthetic examples/tests)."""
    header: dict[str, Any] = {}
    blob = bytearray()
    for name, (dtype, shape, raw) in tensors.items():
        header[name] = {"dtype": dtype, "shape": shape,
                        "data_offsets": [len(blob), len(blob) + len(raw)]}
        blob.extend(raw)
    if metadata:
        header["__metadata__"] = metadata
    header_json = json.dumps(header).encode()
    return struct.pack("<Q", len(header_json)) + header_json + bytes(blob)
