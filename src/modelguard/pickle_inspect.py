"""Safe pickle inspection.

We NEVER unpickle / deserialize untrusted data. ``pickletools.genops``
only *disassembles* the opcode stream, which lets us see which globals a
pickle would import and whether it would call them (REDUCE / BUILD / OBJ)
without executing anything.
"""
from __future__ import annotations

import io
import pickletools
from dataclasses import dataclass, field

# Globals that should never appear in model weights. Presence of one of
# these plus a call opcode means loading the file can run code.
DANGEROUS_GLOBALS = {
    "os.system", "os.popen", "os.exec", "os.execl", "os.execv", "os.spawnl",
    "os.spawnv", "posix.system", "nt.system", "subprocess.Popen",
    "subprocess.call", "subprocess.run", "subprocess.check_output",
    "builtins.eval", "builtins.exec", "builtins.__import__",
    "builtins.compile", "builtins.open", "eval", "exec",
    "socket.socket", "urllib.request.urlopen", "requests.get",
    "requests.post", "shutil.rmtree", "pathlib.Path.write_text",
    "code.InteractiveConsole", "pty.spawn", "commands.getoutput",
}
CALL_OPCODES = {"REDUCE", "BUILD", "OBJ", "INST", "NEWOBJ", "NEWOBJ_EX"}


@dataclass
class PickleReport:
    is_pickle: bool
    protocol: int | None = None
    globals_found: list[str] = field(default_factory=list)
    dangerous_globals: list[str] = field(default_factory=list)
    call_opcodes: list[str] = field(default_factory=list)
    opcode_count: int = 0
    parse_error: str | None = None

    @property
    def would_execute_code(self) -> bool:
        return bool(self.dangerous_globals and self.call_opcodes)


def inspect_pickle(data: bytes, max_opcodes: int = 200_000) -> PickleReport:
    """Disassemble (never execute) a pickle byte stream."""
    if not data:
        return PickleReport(is_pickle=False, parse_error="empty file")
    report = PickleReport(is_pickle=False)
    # Protocol >=2 pickles start with \x80<proto>; protocol 0 is text and
    # typically contains GLOBAL opcodes like "cmodule\nname\n".
    looks_like = data[:1] == b"\x80" or data[:1] in b"(c"
    stack_strings: list[str] = []
    try:
        for opcode, arg, _pos in pickletools.genops(io.BytesIO(data)):
            report.opcode_count += 1
            if report.opcode_count > max_opcodes:
                report.parse_error = f"opcode limit {max_opcodes} exceeded"
                break
            name = opcode.name
            if name == "PROTO" and isinstance(arg, int):
                report.protocol = arg
                report.is_pickle = True
            elif name == "GLOBAL":
                # arg is "module name"
                g = str(arg).replace(" ", ".", 1)
                report.globals_found.append(g)
                report.is_pickle = True
            elif name in ("SHORT_BINUNICODE", "BINUNICODE", "UNICODE",
                          "SHORT_BINBYTES", "BINBYTES"):
                if isinstance(arg, (str, bytes)):
                    stack_strings.append(
                        arg.decode("utf-8", "replace") if isinstance(arg, bytes) else arg)
                    stack_strings = stack_strings[-4:]
            elif name == "STACK_GLOBAL":
                if len(stack_strings) >= 2:
                    g = f"{stack_strings[-2]}.{stack_strings[-1]}"
                    report.globals_found.append(g)
                report.is_pickle = True
            elif name in CALL_OPCODES:
                report.call_opcodes.append(name)
                report.is_pickle = True
            elif name == "STOP":
                report.is_pickle = True
    except Exception as exc:  # malformed pickle — report, don't crash
        report.parse_error = f"{type(exc).__name__}: {exc}"
        report.is_pickle = report.is_pickle or looks_like
    report.globals_found = sorted(set(report.globals_found))
    report.dangerous_globals = sorted(
        g for g in report.globals_found
        if g in DANGEROUS_GLOBALS or g.rsplit(".", 1)[-1] in {"eval", "exec", "system"})
    report.call_opcodes = sorted(set(report.call_opcodes))
    return report
