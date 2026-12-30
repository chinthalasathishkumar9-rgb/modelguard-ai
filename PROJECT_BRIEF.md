# ModelGuard AI — Project Brief

**Tagline:** Secure Before You Deploy.
**Type:** Personal, advanced, industry-level portfolio project (solo) — **not a hackathon submission**. Inspired by the open-weight model security problem, built to a production engineering standard with no hackathon deadline driving scope cuts.
**Career target:** AI Engineer / ML Engineer / MLOps Engineer

## What it does

An open-weight AI model security and risk assessment platform that checks a model package before deployment and produces a machine-readable report (AI Bill of Materials).

### Core modules

1. **Model File Security Scanner** — package contents, file signatures vs extensions, unsafe serialization formats (e.g. pickle-based), embedded executable content, metadata, SHA-256 hashes, dependency inspection.
2. **Backdoor Detection Engine** — clean baseline behaviour vs controlled trigger candidates; behavioural divergence, attack success rate, clean accuracy, false positives. A limited trigger set cannot rule out all backdoors — state that in every report.
3. **Sensitive Data Leakage Analyzer** — authorised synthetic sensitive records only; exact-match / similarity probes for memorisation; never put real personal data in reports.
4. **AI Bill of Materials Generator** — JSON + HTML report: model identity, files + hashes, dependencies, findings with evidence, tests run / not run, risk status, audit trail.

**Risk score rule:** a score is an assessment, not proof of safety. Always separate confirmed findings, suspicious indicators, and tests that could not be completed.

### Advanced features (after core engines work)

- **Model Version Intelligence** — compare two versions: hashes, package contents, dependencies, behavioural results.
- **ModelGuard CI** — GitHub Actions integration so a model package is assessed before a deployment pipeline proceeds.
- **Explainable Security Intelligence** — evidence-linked explanations, risk breakdowns, remediation suggestions grounded in scanner findings.

## Stack

- Frontend: React + TypeScript (upload, dashboard, scan history, reports, model comparison)
- Backend: Python + FastAPI (auth, validation, job management, API security)
- AI/ML: PyTorch + Transformers
- Database: PostgreSQL (users, models, scans, findings, reports — FKs, indexes, unique constraints)
- Storage: object storage for artifacts and reports
- Deployment: Docker + cloud; scan workers isolated from the public API process

Detection foundation is deterministic checks + measurable ML tests. An LLM may explain findings, grounded in scanner evidence — it is not the detector.

## Industry-level quality bar

- Modular architecture, async APIs and async scan jobs
- Isolated scan workers: resource limits, timeouts, restricted network/permissions, temp-file cleanup
- Unit + integration tests, malformed/malicious-input tests, CI/CD via GitHub Actions
- Benchmark suite: clean vs deliberately modified packages; publish detection rate, false alarms, scan time, and known weaknesses honestly
- Structured logging, audit trail, reproducible example scans
- Professional README: problem, architecture diagram, features, setup, API docs, screenshots/demo, benchmark methodology + results, security considerations, limitations

## Security boundaries (non-negotiable)

- Model packages are untrusted input. Never deserialize untrusted pickle files or execute package code in the main server.
- File-size limits, cryptographic hashing, safe metadata inspection first.
- SafeTensors is safer, not automatically trustworthy.

## Roadmap (8 phases, ~8–10 weeks solo, adjust to available time)

1. **Foundation** — threat model, model formats research (SafeTensors/PyTorch), GitHub repo, technical design doc
2. **File scanner** — upload validation, signatures, hashing, unsafe-format detection, metadata, first JSON report
3. **Backdoor engine** — clean baselines, trigger candidates, anomaly metrics, stored evidence
4. **Privacy analyzer** — synthetic records, leakage probes, exact-match/similarity, false-positive evaluation
5. **Backend + DB** — FastAPI endpoints, PostgreSQL schema, async jobs, auth, audit logging
6. **Frontend** — React dashboard, upload, scan progress, findings, history, report downloads
7. **Testing + deployment** — tests, benchmark, Docker, CI/CD, public deployment (small CPU-compatible models first; GPU later)
8. **Polish** — docs, benchmark results, model comparison, architecture diagrams, demo recording, README

Effort guide: AI/ML 35% · backend/architecture 25% · frontend 15% · testing/evaluation 15% · docs/deployment 10%.

## Open questions before Phase 1

- [ ] Development environment (OS, Python/Node versions, editor)
- [ ] Hardware (RAM, GPU or CPU-only)
- [ ] Daily development time available
- [ ] Preferred development style (build together step-by-step vs full code per phase)
- [ ] GitHub account / repo name preference

## Done means

- Public site opens; a test model can be submitted and scanned in isolation
- All three engines return results or clearly report unsupported tests
- Dashboard shows evidence-linked findings; JSON report downloads; scan history persists
- Tests pass in GitHub Actions; benchmark results published with limitations
