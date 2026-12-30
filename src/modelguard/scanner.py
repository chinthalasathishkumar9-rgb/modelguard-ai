"""Module 1 — Model File Security Scanner.

Walks a model package (directory, .zip or .tar[.gz]) *without* extracting
archives to disk or executing/deserializing anything in it:

- path-traversal / absolute-path checks on archive members and symlinks
- SHA-256 for every file, stable package hash
- magic-byte signature vs extension mismatch detection
- unsafe serialization formats (.bin/.pt/.pth/.ckpt/.pkl/.joblib/.dill…)
  with pickle opcode disassembly (never unpickling)
- SafeTensors header validation
- embedded executables / scripts / custom Python code
- config & metadata extraction (incl. ``trust_remote_code``)
- dependency file inspection (unpinned, URL/VCS installs)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tarfile
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .models import FileEntry, Finding, FindingStatus, PackageScan, Severity, package_hash
from .pickle_inspect import inspect_pickle
from .safetensors_inspect import inspect_safetensors

UNSAFE_SERIALIZATION = {".pkl", ".pickle", ".bin", ".pt", ".pth", ".ckpt",
                        ".joblib", ".dill", ".msgpack", ".h5", ".hdf5", ".pb"}
EXECUTABLE_EXT = {".exe", ".dll", ".so", ".dylib", ".com", ".msi", ".deb",
                  ".rpm", ".appimage", ".elf", ".o", ".a"}
SCRIPT_EXT = {".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd", ".vbs", ".js",
              ".mjs", ".rb", ".pl", ".php"}
CODE_EXT = {".py", ".pyw"}
SAFE_WEIGHT_EXT = {".safetensors", ".onnx", ".gguf", ".npz"}
TEXT_EXT = {".json", ".txt", ".md", ".yaml", ".yml", ".toml", ".cfg", ".ini", ".csv"}
CONFIG_NAMES = {"config.json", "generation_config.json", "tokenizer_config.json",
                "special_tokens_map.json", "model_index.json", "adapter_config.json"}
DEP_FILES = {"requirements.txt", "requirements-dev.txt", "Pipfile",
             "pyproject.toml", "setup.py", "setup.cfg", "environment.yml",
             "environment.yaml", "package.json"}


@dataclass
class ScanConfig:
    max_file_bytes: int = 2 * 1024**3
    max_package_bytes: int = 8 * 1024**3
    max_files: int = 10_000
    inspect_bytes: int = 64 * 1024**2  # cap bytes read into memory per file


def detect_type(head: bytes) -> str:
    """Magic-byte sniffing for the formats that matter in model packages."""
    if head.startswith(b"\x7fELF"):
        return "elf-executable"
    if head.startswith(b"MZ"):
        return "pe-executable"
    if head[:4] in (b"\xfe\xed\xfa\xce", b"\xce\xfa\xed\xfe",
                    b"\xfe\xed\xfa\xcf", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
        return "macho-executable"
    if head.startswith(b"PK\x03\x04"):
        return "zip-archive"
    if head.startswith(b"\x1f\x8b"):
        return "gzip"
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"#!"):
        return "script-shebang"
    if head[:1] == b"\x80" and len(head) > 1 and head[1] <= 5:
        return "pickle"
    if head.startswith(b"GGUF"):
        return "gguf"
    if head.startswith(b"\x89HDF"):
        return "hdf5"
    if head.startswith(b"\x93NUMPY"):
        return "npy"
    try:
        head[:512].decode("utf-8")
        return "text"
    except UnicodeDecodeError:
        return "binary"


def _finding(fid, title, sev, cat, status, evidence, remediation, file=None):
    return Finding(id=fid, title=title, severity=sev, category=cat, status=status,
                   evidence=evidence, remediation=remediation, file=file)


class _Scanner:
    def __init__(self, cfg: ScanConfig):
        self.cfg = cfg
        self.files: list[FileEntry] = []
        self.findings: list[Finding] = []
        self.metadata: dict = {}
        self.dependencies: list[dict] = []
        self.total = 0

    # -- per-file inspection -------------------------------------------------
    def inspect(self, rel: str, data: bytes, size: int, in_archive: bool) -> None:
        ext = PurePosixPath(rel).suffix.lower()
        name = PurePosixPath(rel).name
        detected = detect_type(data[:512])
        self.files.append(FileEntry(
            path=rel, size=size, sha256=hashlib.sha256(data).hexdigest()
            if size == len(data) else "partial-read:" + hashlib.sha256(data).hexdigest(),
            extension=ext, detected_type=detected, in_archive=in_archive))
        self.total += size
        if size > self.cfg.max_file_bytes:
            self.findings.append(_finding(
                "MG-FILE-OVERSIZE", "File exceeds size limit", Severity.MEDIUM, "file",
                FindingStatus.SUSPICIOUS,
                f"{rel} is {size} bytes (limit {self.cfg.max_file_bytes})",
                "Verify the file is expected; raise the limit only for known models.", rel))

        # Embedded executables / scripts, whatever the extension claims.
        if detected in ("elf-executable", "pe-executable", "macho-executable"):
            self.findings.append(_finding(
                "MG-FILE-EXECUTABLE", "Embedded native executable", Severity.CRITICAL,
                "code", FindingStatus.CONFIRMED,
                f"{rel} has {detected} magic bytes (extension '{ext or 'none'}')",
                "Remove executables from model packages; weights never need them.", rel))
        elif ext in EXECUTABLE_EXT:
            self.findings.append(_finding(
                "MG-FILE-EXECUTABLE-EXT", "Executable file in package", Severity.HIGH,
                "code", FindingStatus.CONFIRMED,
                f"{rel} has executable extension '{ext}'",
                "Remove it or justify it in the model card with a hash pin.", rel))
        if detected == "script-shebang" or ext in SCRIPT_EXT:
            self.findings.append(_finding(
                "MG-FILE-SCRIPT", "Shell/script file in package", Severity.HIGH, "code",
                FindingStatus.CONFIRMED,
                f"{rel} is a script ({detected}, extension '{ext or 'none'}')",
                "Scripts must not ship inside weights; move install logic to your own repo.", rel))
        if ext in CODE_EXT:
            sev = Severity.HIGH if name in ("setup.py",) else Severity.MEDIUM
            self.findings.append(_finding(
                "MG-FILE-PYTHON-CODE", "Custom Python code in package", sev, "code",
                FindingStatus.CONFIRMED,
                f"{rel} is Python source; loading with trust_remote_code would execute it",
                "Review every line, or load with trust_remote_code=False and remove the code.", rel))

        # Signature vs extension mismatch (disguised content).
        if ext in TEXT_EXT and detected not in ("text",):
            self.findings.append(_finding(
                "MG-FILE-MISMATCH", "File content does not match extension",
                Severity.HIGH, "file", FindingStatus.CONFIRMED,
                f"{rel} claims '{ext}' but magic bytes say '{detected}'",
                "Treat as disguised content; identify the real format before use.", rel))
        if ext == ".safetensors" and detected == "pickle":
            self.findings.append(_finding(
                "MG-FILE-MISMATCH", "Pickle disguised as SafeTensors", Severity.CRITICAL,
                "serialization", FindingStatus.CONFIRMED,
                f"{rel} has pickle magic bytes despite .safetensors extension",
                "Do not load. Obtain weights from a trusted source in SafeTensors format.", rel))

        # Unsafe serialization + pickle opcode inspection.
        if ext in UNSAFE_SERIALIZATION or detected == "pickle":
            rep = inspect_pickle(data)
            if rep.would_execute_code:
                self.findings.append(_finding(
                    "MG-SER-PICKLE-EXEC", "Pickle would execute code on load",
                    Severity.CRITICAL, "serialization", FindingStatus.CONFIRMED,
                    f"{rel}: dangerous globals {rep.dangerous_globals} with call "
                    f"opcodes {rep.call_opcodes} (disassembled, never executed)",
                    "Never load this file. Re-export weights as SafeTensors in a sandbox.", rel))
            elif rep.is_pickle:
                self.findings.append(_finding(
                    "MG-SER-PICKLE", "Pickle-based serialization", Severity.HIGH,
                    "serialization", FindingStatus.CONFIRMED,
                    f"{rel}: pickle protocol {rep.protocol}, globals={rep.globals_found[:8]}, "
                    f"call opcodes={rep.call_opcodes}. Any pickle load is code execution "
                    "by design, even if this sample looks benign.",
                    "Convert to SafeTensors (safetensors.torch.save_file) before deployment.", rel))
            else:
                self.findings.append(_finding(
                    "MG-SER-UNSAFE-FORMAT", "Unsafe serialization format", Severity.MEDIUM,
                    "serialization", FindingStatus.SUSPICIOUS,
                    f"{rel}: extension '{ext}' is a code-capable/legacy format; "
                    f"content detected as '{detected}'"
                    + (f"; parse note: {rep.parse_error}" if rep.parse_error else ""),
                    "Prefer SafeTensors/ONNX/GGUF; if you must keep it, pin its SHA-256.", rel))

        # SafeTensors structural validation.
        if ext == ".safetensors" and detected != "pickle":
            rep = inspect_safetensors(data)
            if rep.valid:
                self.metadata.setdefault("safetensors", []).append({
                    "file": rel, "tensors": rep.tensor_count,
                    "parameters": rep.total_parameters, "dtypes": rep.dtypes,
                    "metadata": rep.metadata})
            else:
                self.findings.append(_finding(
                    "MG-SER-SAFETENSORS-INVALID", "Malformed SafeTensors file",
                    Severity.HIGH, "serialization", FindingStatus.CONFIRMED,
                    f"{rel}: " + "; ".join(rep.errors[:5]),
                    "Re-download from source; malformed headers can crash or confuse loaders.", rel))

        # Config / metadata / dependencies.
        if name in CONFIG_NAMES and detected == "text":
            self._inspect_config(rel, name, data)
        if name in DEP_FILES and detected == "text":
            self._inspect_dependencies(rel, name, data)
        if name.lower() in ("readme.md", "model_card.md") and detected == "text":
            self.metadata["has_model_card"] = True

    def _inspect_config(self, rel: str, name: str, data: bytes) -> None:
        try:
            cfg = json.loads(data.decode("utf-8"))
        except Exception as exc:
            self.findings.append(_finding(
                "MG-META-BAD-JSON", "Config is not valid JSON", Severity.MEDIUM,
                "metadata", FindingStatus.CONFIRMED, f"{rel}: {exc}",
                "Fix or regenerate the config; loaders may fall back to unsafe defaults.", rel))
            return
        if not isinstance(cfg, dict):
            return
        keep = {k: cfg[k] for k in ("model_type", "architectures", "vocab_size",
                "hidden_size", "num_hidden_layers", "num_attention_heads",
                "torch_dtype", "transformers_version", "max_position_embeddings")
                if k in cfg}
        if keep:
            self.metadata.setdefault("model_config", {}).update(keep)
        if cfg.get("trust_remote_code") is True or cfg.get("auto_map"):
            self.findings.append(_finding(
                "MG-META-REMOTE-CODE", "Config requests remote code execution",
                Severity.CRITICAL, "code", FindingStatus.CONFIRMED,
                f"{rel}: trust_remote_code/auto_map present ({cfg.get('auto_map')}) — "
                "loading would download and run publisher code",
                "Load with trust_remote_code=False; vendor and review any custom code yourself.", rel))
        if cfg.get("use_safetensors") is False:
            self.findings.append(_finding(
                "MG-META-NO-SAFETENSORS", "Config disables SafeTensors", Severity.MEDIUM,
                "serialization", FindingStatus.CONFIRMED,
                f"{rel}: use_safetensors=false forces pickle weights",
                "Remove the flag and ship SafeTensors weights.", rel))

    def _inspect_dependencies(self, rel: str, name: str, data: bytes) -> None:
        text = data.decode("utf-8", "replace")
        if name.startswith("requirements"):
            for line in text.splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                pinned = bool(re.search(r"(==|~=|>=.*<|===)", line))
                url = bool(re.search(r"(https?://|git\+|@\s*https?://)", line))
                pkg = re.split(r"[<>=!~\[\s@;]", line)[0]
                self.dependencies.append({"name": pkg, "spec": line, "pinned": pinned,
                                          "source": rel})
                if url:
                    self.findings.append(_finding(
                        "MG-DEP-URL", "Dependency installed from URL/VCS", Severity.HIGH,
                        "dependency", FindingStatus.CONFIRMED,
                        f"{rel}: '{line}' bypasses registry integrity checks",
                        "Install from a registry with a pinned version and hash.", rel))
                elif not pinned:
                    self.findings.append(_finding(
                        "MG-DEP-UNPINNED", "Unpinned dependency", Severity.LOW,
                        "dependency", FindingStatus.SUSPICIOUS,
                        f"{rel}: '{line}' has no exact version pin",
                        "Pin exact versions (==) and use hash-checking installs.", rel))
        elif name == "pyproject.toml":
            for m in re.finditer(r'"([A-Za-z0-9_.\-]+)\s*([<>=!~][^"]*)?"', text):
                if m.group(1).lower() in ("name", "version", "description"):
                    continue
                self.dependencies.append({"name": m.group(1),
                                          "spec": (m.group(1) + (m.group(2) or "")),
                                          "pinned": "==" in (m.group(2) or ""),
                                          "source": rel})


def _check_member_path(rel: str, scanner: _Scanner) -> bool:
    """Reject absolute / traversing archive member names (zip-slip)."""
    p = PurePosixPath(rel)
    if p.is_absolute() or ".." in p.parts or rel.startswith(("/", "\\")) or ":" in rel[:3]:
        scanner.findings.append(_finding(
            "MG-FILE-TRAVERSAL", "Archive member escapes package directory",
            Severity.CRITICAL, "file", FindingStatus.CONFIRMED,
            f"member name {rel!r} is absolute or contains '..'",
            "Do not extract this archive; repackage with safe relative paths.", rel))
        return False
    return True


def scan_package(path: str | Path, config: ScanConfig | None = None) -> PackageScan:
    """Scan a directory or archive. Never extracts to disk, never executes."""
    cfg = config or ScanConfig()
    root = Path(path)
    if not root.exists():
        raise FileNotFoundError(f"package not found: {path}")
    start = time.perf_counter()
    s = _Scanner(cfg)

    if root.is_dir():
        base = root.resolve()
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames.sort()
            for fn in sorted(filenames):
                fp = Path(dirpath) / fn
                rel = fp.relative_to(root).as_posix()
                if len(s.files) >= cfg.max_files:
                    s.findings.append(_finding(
                        "MG-FILE-TOO-MANY", "File count limit reached", Severity.MEDIUM,
                        "file", FindingStatus.NOT_COMPLETED,
                        f"stopped after {cfg.max_files} files",
                        "Scan sub-packages separately.", rel))
                    break
                if fp.is_symlink():
                    target = fp.resolve()
                    if base not in target.parents and target != base:
                        s.findings.append(_finding(
                            "MG-FILE-SYMLINK-ESCAPE", "Symlink escapes package",
                            Severity.HIGH, "file", FindingStatus.CONFIRMED,
                            f"{rel} -> {target}",
                            "Replace symlinks with real files inside the package.", rel))
                        continue
                size = fp.stat().st_size
                with open(fp, "rb") as fh:
                    data = fh.read(min(size, cfg.inspect_bytes))
                s.inspect(rel, data, size, in_archive=False)
    elif zipfile.is_zipfile(root):
        with zipfile.ZipFile(root) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                if len(s.files) >= cfg.max_files:
                    break
                if not _check_member_path(info.filename, s):
                    continue
                with zf.open(info) as fh:
                    data = fh.read(min(info.file_size, cfg.inspect_bytes))
                s.inspect(info.filename, data, info.file_size, in_archive=True)
    elif tarfile.is_tarfile(root):
        with tarfile.open(root) as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    if member.issym() or member.islnk():
                        s.findings.append(_finding(
                            "MG-FILE-TAR-LINK", "Link entry in tar archive",
                            Severity.HIGH, "file", FindingStatus.CONFIRMED,
                            f"{member.name} -> {member.linkname}",
                            "Repackage without links.", member.name))
                    continue
                if len(s.files) >= cfg.max_files:
                    break
                if not _check_member_path(member.name, s):
                    continue
                fh = tf.extractfile(member)
                data = fh.read(min(member.size, cfg.inspect_bytes)) if fh else b""
                s.inspect(member.name, data, member.size, in_archive=True)
    else:
        data = root.read_bytes()[: cfg.inspect_bytes]
        s.inspect(root.name, data, root.stat().st_size, in_archive=False)

    if s.total > cfg.max_package_bytes:
        s.findings.append(_finding(
            "MG-FILE-PACKAGE-OVERSIZE", "Package exceeds total size limit",
            Severity.MEDIUM, "file", FindingStatus.SUSPICIOUS,
            f"total {s.total} bytes > limit {cfg.max_package_bytes}",
            "Confirm this is the expected model size before deployment."))
    if not any(f.extension in SAFE_WEIGHT_EXT | UNSAFE_SERIALIZATION for f in s.files):
        s.findings.append(_finding(
            "MG-META-NO-WEIGHTS", "No recognisable weight file", Severity.LOW,
            "metadata", FindingStatus.SUSPICIOUS,
            "no .safetensors/.onnx/.gguf/.bin/.pt file found in package",
            "Confirm the package is complete; behaviour tests cannot run without weights."))
    if not s.metadata.get("has_model_card"):
        s.findings.append(_finding(
            "MG-META-NO-MODEL-CARD", "No model card / README", Severity.INFO,
            "metadata", FindingStatus.SUSPICIOUS,
            "no README.md or model_card.md in package",
            "Add a model card: training data, intended use, limitations, licence."))

    return PackageScan(
        package_name=root.name, package_hash=package_hash(s.files), files=s.files,
        findings=s.findings, metadata=s.metadata, dependencies=s.dependencies,
        total_size=s.total, scan_seconds=time.perf_counter() - start)
