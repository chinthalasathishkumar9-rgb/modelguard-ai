# ModelGuard AI — API

Base URL (local): `http://localhost:8000` · Interactive docs: `/docs`

Auth: open for local development. Set `MODELGUARD_API_KEY` to require an
`X-API-Key` header on all `/api/*` routes.

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Liveness + version |
| POST | `/api/scans` | Multipart upload (`file`: .zip/.tar.gz/weights). Query: `behaviour=none\|demo-clean\|demo-backdoored`, `leakage=none\|demo-safe\|demo-memorizing`. Returns `202 {id, status}` |
| POST | `/api/demo/{clean\|suspicious}` | One-click synthetic demo scan → `202 {id}` |
| GET | `/api/scans?limit=50` | Scan history (newest first) |
| GET | `/api/scans/{id}` | Scan status + full AI-BOM report when completed |
| GET | `/api/scans/{id}/report.json` | Download AI-BOM JSON |
| GET | `/api/scans/{id}/report.html` | Download HTML report |
| POST | `/api/compare` | `{left_id, right_id}` → version-intelligence diff |

## Example

```bash
# demo scan
curl -X POST localhost:8000/api/demo/suspicious
# -> {"id":"…","status":"queued","model_name":"suspicious-model"}

curl localhost:8000/api/scans/<id>          # poll until status=completed
curl -OJ localhost:8000/api/scans/<id>/report.json

# upload your own package
curl -X POST -F file=@my-model.zip localhost:8000/api/scans
```

## AI-BOM report schema (`modelguard.aibom/1.0`)

`tool`, `generated_at`, `model` (name, package_hash, metadata),
`package` (files with SHA-256, dependencies), `engines`
(file_scanner / backdoor / leakage), `findings[]` (id, severity,
category, status, evidence, remediation, file), `risk` (score, grade,
verdict, breakdown, explanation), `tests_run`, `tests_not_completed`,
`remediation`, `caveats`.
