# ModelGuard AI — Architecture

**Secure Before You Deploy.** ModelGuard assesses an open-weight model
package before deployment and emits a machine-readable AI Bill of
Materials (AI-BOM). Detection is deterministic checks + measurable ML
tests; no LLM is in the detection path.

```mermaid
flowchart TB
    UI[React + TypeScript dashboard<br/>upload · history · findings · compare]
    API[FastAPI API<br/>auth-ready · validation · job management]
    DB[(SQLite local / PostgreSQL<br/>scans · findings · audit log)]
    subgraph Worker["Isolated scan worker (subprocess / container, no network)"]
        FS[1 · File security scanner]
        BD[2 · Backdoor detection engine]
        LK[3 · Leakage analyzer]
        RK[Explainable risk scoring]
        BOM[4 · AI-BOM JSON + HTML report]
        FS --> RK; BD --> RK; LK --> RK; RK --> BOM
    end
    UI -->|REST| API
    API --> DB
    API -->|spawn, timeout, stripped env| Worker
    Worker -->|report JSON| API
```

## Modules

| Module | File | What it does |
|---|---|---|
| File scanner | `src/modelguard/scanner.py` | Directory/zip/tar walking without extraction, traversal checks, SHA-256, magic-byte vs extension, unsafe serialization, embedded executables/scripts/code, config + dependency inspection |
| Pickle inspector | `pickle_inspect.py` | `pickletools` opcode disassembly — never unpickles. Flags dangerous globals (`os.system`, `eval`, `subprocess`…) combined with call opcodes |
| SafeTensors inspector | `safetensors_inspect.py` | Header JSON parsing, dtype/shape/offset validation, parameter count |
| Backdoor engine | `backdoor.py` | `Predictor` protocol; clean baselines vs trigger candidates; ASR, label-flip rate, L1/KL divergence, benign-control false-positive guard |
| Leakage analyzer | `leakage.py` | `Generator` protocol; authorised synthetic records; exact + similarity probes; masked evidence only |
| Risk scoring | `risk.py` | Category-capped, evidence-linked points; confirmed vs suspicious vs not-completed; verdict PASS_WITH_CAVEATS / REVIEW / BLOCK |
| AI-BOM | `orchestrator.py`, `report_html.py` | `modelguard.aibom/1.0` JSON schema + self-contained HTML |
| Version intelligence | `compare.py` | File/hash/dependency/finding/behaviour diff between two reports |
| CLI | `cli.py` | `scan` / `compare` / `demo`, CI exit codes 0/2/3 |
| API | `backend/app/` | FastAPI, SQLite storage, subprocess worker isolation, optional API key |
| Dashboard | `frontend/` | React + TypeScript + Vite, dark security-console UI |

## Design decisions

1. **Stdlib-first core.** The scanner runs anywhere (CI, air-gapped
   worker) with zero installs. PyTorch/Transformers are optional extras
   behind the `Predictor`/`Generator` protocols (`adapters.py`).
2. **Never deserialize untrusted input.** Pickle is disassembled, archives
   are listed/read in memory with traversal checks, nothing is extracted
   to disk or executed during a scan.
3. **Worker isolation.** The API spawns the CLI as a subprocess with a
   timeout and stripped environment; in compose the worker profile adds
   `network_mode: none`, read-only FS and CPU/memory limits.
4. **Honest reporting.** Every report separates confirmed findings,
   suspicious indicators and tests not completed, and states that a risk
   score is an assessment, not proof of safety.
5. **Deterministic demos.** Toy clean/backdoored/memorizing models make
   the demo, tests and benchmark reproducible offline on CPU.
