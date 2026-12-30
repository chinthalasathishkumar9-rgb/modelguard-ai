"""Shared data model for ModelGuard AI findings and scan artefacts."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"

    @property
    def weight(self) -> int:
        return {"critical": 40, "high": 25, "medium": 12, "low": 5, "info": 0}[self.value]


class FindingStatus(str, Enum):
    """How sure are we? A risk score is an assessment, not proof of safety."""

    CONFIRMED = "confirmed"      # deterministic evidence observed
    SUSPICIOUS = "suspicious"    # indicator that needs human review
    NOT_COMPLETED = "not_completed"  # test could not be run


@dataclass
class Finding:
    id: str
    title: str
    severity: Severity
    category: str  # file | serialization | code | dependency | backdoor | leakage | metadata
    status: FindingStatus
    evidence: str
    remediation: str
    file: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["severity"] = self.severity.value
        d["status"] = self.status.value
        return d


@dataclass
class FileEntry:
    path: str
    size: int
    sha256: str
    extension: str
    detected_type: str
    in_archive: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PackageScan:
    package_name: str
    package_hash: str
    files: list[FileEntry] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    dependencies: list[dict[str, Any]] = field(default_factory=list)
    total_size: int = 0
    scan_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "package_name": self.package_name,
            "package_hash": self.package_hash,
            "total_size": self.total_size,
            "file_count": len(self.files),
            "scan_seconds": round(self.scan_seconds, 4),
            "files": [f.to_dict() for f in self.files],
            "metadata": self.metadata,
            "dependencies": self.dependencies,
            "findings": [f.to_dict() for f in self.findings],
        }


def package_hash(files: list[FileEntry]) -> str:
    """Stable hash over sorted (path, sha256) pairs — package identity."""
    h = hashlib.sha256()
    for f in sorted(files, key=lambda x: x.path):
        h.update(f.path.encode())
        h.update(b"\0")
        h.update(f.sha256.encode())
        h.update(b"\n")
    return h.hexdigest()


def dumps(obj: Any, **kw: Any) -> str:
    return json.dumps(obj, indent=2, sort_keys=False, default=str, **kw)
