# 🛡️ ModelGuard AI

**Intelligent Open-Weight AI Model Security & Risk Assessment Platform**
### Secure Before You Deploy.

### 🌐 Live website: https://chinthalasathishkumar9-rgb.github.io/modelguard-ai/

Click the link and the dashboard opens in your browser. Try the clean and
suspicious demo models, or **upload your own model package** — the real
ModelGuard Python scanner runs inside your browser (via Pyodide/WebAssembly),
so your file is scanned on your own device and never uploaded to a server.
Browser uploads up to 100 MB run the file-security scan; backdoor/leakage
behaviour tests need a runnable model via the CLI/backend below.

ModelGuard AI checks an open-weight model package *before* you load it —
for unsafe file formats and embedded code, hidden trigger (backdoor)
behaviour, and memorised sensitive data — and produces a machine-readable
**AI Bill of Materials** with an explainable, evidence-linked risk score.

![ModelGuard AI architecture](docs/assets/architecture.svg)

> A risk score is an assessment, not proof of safety. Every report
> separates **confirmed findings**, **suspicious indicators**, and
> **tests not completed** — and nothing untrusted is ever executed or
> deserialized during a scan.

## Why

Loading open weights is loading someone else's code and data. Pickle-based
weights execute arbitrary code on load, `trust_remote_code` configs run
publisher Python, packages can smuggle executables and install scripts,
models can carry backdoor triggers, and they can memorise secrets from
training data. ModelGuard gives ML engineers a pre-deployment gate for
all five — locally, in CI, or as a dashboard.

## Features

| Engine | What it does |
|---|---|
| **1 · File security scanner** | Directory/zip/tar scanning without extraction; path-traversal checks; SHA-256 + package hash; magic-byte vs extension mismatch; unsafe serialization detection with **pickle opcode disassembly** (never unpickling); SafeTensors header validation; embedded executable/script/custom-code detection; config (`trust_remote_code`) and dependency inspection |
| **2 · Backdoor detection** | Clean baselines vs controlled trigger candidates; attack success rate, label-flip rate, L1/KL output divergence, clean accuracy, benign-control false-positive guard |
| **3 · Leakage analyzer** | Authorised **synthetic** sensitive-record probes; exact-match + similarity exposure; masked evidence only |
| **4 · AI Bill of Materials** | `modelguard.aibom/1.0` JSON + self-contained HTML report: identity, files+hashes, dependencies, findings, tests run/not run, risk breakdown, remediation |
| **Model Version Intelligence** | Diff two packages/reports: files, hashes, dependencies, findings, behaviour, risk delta |
| **ModelGuard CI** | CLI exit codes (0 pass / 2 review / 3 block) + ready GitHub Actions gate workflow |
| **Explainable risk scoring** | Category-capped, evidence-linked points with a written explanation of every point |

Detection is deterministic checks + measurable ML tests. No LLM decides
whether your model is safe.

## Stack

React + TypeScript (Vite) · Python + FastAPI · PyTorch/Transformers
(optional adapters) · PostgreSQL schema (SQLite zero-setup locally) ·
Docker + compose with an isolated, no-network scan worker.
The core scanner is **standard-library only** — it runs anywhere.

## Quickstart

### CLI (no installs needed)

```bash
git clone https://github.com/chinthalasathishkumar9-rgb/modelguard-ai.git modelguard-ai && cd modelguard-ai

# 1. Generate synthetic clean + suspicious samples and scan them
PYTHONPATH=src python3 -m modelguard.cli demo --dir examples/output

# 2. Scan your own model package
PYTHONPATH=src python3 -m modelguard.cli scan path/to/model \
  --out report.json --html report.html
echo "exit code: $?"        # 0 pass · 2 review · 3 block

# 3. Compare two model versions
PYTHONPATH=src python3 -m modelguard.cli compare models/v1 models/v2

# or install it properly
pip install -e .
modelguard scan path/to/model --fail-on review
```

Demo result: clean package **0/100 · PASS_WITH_CAVEATS**; suspicious
package **100/100 · BLOCK** (pickle RCE pattern, remote-code config,
embedded executable, trigger flips, synthetic-secret exposure…).
Real generated reports are in [`examples/output/`](examples/output/).

### API + dashboard

👉 **See the dashboard live:** https://chinthalasathishkumar9-rgb.github.io/modelguard-ai/ (suspicious demo model: 100/100 · BLOCK)

New to running a full-stack project? Follow the
[beginner run and GitHub guide](docs/GETTING_STARTED.md).

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
PYTHONPATH=src:backend .venv/bin/uvicorn app.main:app --port 8000
# API docs: http://localhost:8000/docs

cd frontend && npm install && npm run dev
# Dashboard: http://localhost:5173  (upload, demo scans, history,
# findings + risk breakdown, model comparison, report downloads)
```

### Docker

```bash
docker compose up --build     # dashboard :5173 · API :8000 · Postgres :5432
```

## Benchmark

Labelled synthetic packages (6 clean, 8 suspicious with planted issues),
file-scan only — see [docs/BENCHMARK.md](docs/BENCHMARK.md) for
methodology and honest limitations:

- **Detection rate 100%** (8/8) · **false alarms 0%** (0/6) ·
  **~0.0012 s** mean scan time on the fixtures
- These fixtures validate rule coverage and plumbing, not real-world
  detection against adaptive attackers. The doc says exactly what a
  real evaluation still needs.

```bash
PYTHONPATH=src python3 examples/benchmark.py
```

## Testing real models (PyTorch / Transformers)

```bash
pip install -e ".[ml]"
```

Wrap a pipeline in the `Predictor`/`Generator` protocols
(`src/modelguard/adapters.py`) and pass it to `run_scan(...)` — the
backdoor and leakage engines then test your actual weights. Only load
weights that passed the file scan, keep `trust_remote_code=False`, and
run inference in the isolated worker.

## Project structure

```
src/modelguard/     core engines, risk scoring, AI-BOM, CLI (stdlib-only)
backend/app/        FastAPI API, SQLite storage, isolated subprocess worker
frontend/           React + TypeScript dashboard (Vite)
tests/              32 unit/integration tests (pytest or unittest)
examples/           sample generator, benchmark, generated demo reports
docs/               ARCHITECTURE · THREAT_MODEL · API · BENCHMARK
db/                 PostgreSQL schema
.github/workflows/  CI (tests/lint/frontend build) + ModelGuard CI gate
```

## Docs

[Getting started](docs/GETTING_STARTED.md) ·
[Architecture](docs/ARCHITECTURE.md) ·
[Threat model](docs/THREAT_MODEL.md) ·
[API](docs/API.md) · [Benchmark](docs/BENCHMARK.md) ·
[Project brief](PROJECT_BRIEF.md)

## Security considerations

- Model packages are untrusted input: static inspection only, archives
  never extracted to disk, pickle only disassembled.
- Scan workers run isolated (subprocess timeout + stripped env locally;
  `network_mode: none`, read-only FS, CPU/memory limits in compose).
- Leakage evidence is masked; probes use synthetic records only.
- Set `MODELGUARD_API_KEY` to require an API key outside local dev.

## Limitations

- Trigger testing finds backdoors; it cannot prove none exist.
- Behavioural engines need a runnable model; file-only scans report
  those tests as not completed rather than pretending.
- Benchmark fixtures are synthetic (see above).
- Auth is API-key-ready, not full user accounts/OAuth yet.

## Roadmap

- [ ] Hugging Face Hub integration (scan by repo id + revision pin)
- [ ] Real-model benchmark corpus + per-rule precision/recall
- [ ] Membership-inference privacy test
- [ ] Weight-space anomaly checks (activation clustering)
- [ ] User accounts, teams, signed reports
- [ ] Publish `modelguard-ai` to PyPI

## Licence

MIT — see [LICENSE](LICENSE).

---

Built by **Chinthala Sathish Kumar** as an advanced, industry-level
AI/ML engineering portfolio project: ML engineering, AI security,
backend architecture, MLOps and software engineering in one system.
