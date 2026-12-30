# ModelGuard AI — Threat Model

## Assets
The host running inference, its credentials/data, downstream users of the
model, and the integrity of deployment decisions.

## Adversary
A malicious or compromised model publisher (or a compromised mirror/CDN)
who ships a package that looks like weights but attacks whoever loads it.

## Threats and mitigations

| Threat | Example | ModelGuard mitigation |
|---|---|---|
| Code execution on load | Pickle `__reduce__` → `os.system` | Opcode disassembly flags dangerous globals + call opcodes; scanner never unpickles |
| Remote-code configs | `trust_remote_code: true`, `auto_map` | Critical finding; remediation to load with `trust_remote_code=False` |
| Disguised payloads | ELF/PE renamed `.txt`/`.json`; pickle renamed `.safetensors` | Magic-byte vs extension checks |
| Embedded executables/scripts | `install.sh`, native binaries in package | Critical/high findings |
| Archive attacks | Zip-slip `../` members, tar links, symlink escape | Member path validation; no extraction to disk; symlink checks |
| Supply-chain deps | URL/VCS installs, unpinned versions | Dependency inspection findings |
| Backdoored behaviour | Trigger phrase flips predictions | Behavioural trigger testing with ASR/divergence + benign controls |
| Memorised secrets | Model regurgitates training records | Synthetic-record leakage probes, masked evidence |
| Resource exhaustion | Huge files/packages, zip bombs | Size/count limits, inspect-byte caps, worker timeouts + container limits |
| Scanner compromise | Hostile package attacks the scanner itself | Static-only inspection, subprocess isolation, no network for workers, non-root containers |

## Out of scope / residual risk
- A backdoor whose trigger is never tested will not be found. Trigger
  testing finds backdoors; it cannot prove absence.
- Weight-space steganography / subtle poisoning that doesn't change
  tested behaviour.
- Vulnerabilities in the loader/runtime you deploy with — patch those too.
- SafeTensors removes pickle RCE, not malicious weights or configs; the
  whole package is still scanned.

## Operating rules
1. Treat every model package as untrusted input.
2. Scan before first load; pin the package SHA-256 you approved.
3. Load with `trust_remote_code=False`; prefer SafeTensors.
4. Run inference sandboxed (no network, least privilege) regardless of score.
5. Re-scan on every version bump — use `modelguard compare` in review.
