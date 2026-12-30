"""ModelGuard AI — FastAPI backend.

Run locally:
    pip install -r backend/requirements.txt
    PYTHONPATH=src:backend uvicorn app.main:app --reload --port 8000

Auth-ready: set MODELGUARD_API_KEY to require an ``X-API-Key`` header on
all /api routes (health stays open). Swap for OAuth/JWT in production —
the dependency is the single place to change.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from fastapi import BackgroundTasks, Depends, FastAPI, File, Header, HTTPException, UploadFile  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from modelguard import __version__  # noqa: E402
from modelguard.compare import compare_reports  # noqa: E402
from modelguard.report_html import render_html  # noqa: E402
from modelguard.samples import make_clean_package, make_suspicious_package  # noqa: E402

from . import storage  # noqa: E402
from .worker import run_scan_isolated  # noqa: E402

MAX_UPLOAD = int(os.environ.get("MODELGUARD_MAX_UPLOAD_MB", "100")) * 1024 * 1024
UPLOAD_DIR = Path(os.environ.get("MODELGUARD_UPLOADS", "data/uploads"))
API_KEY = os.environ.get("MODELGUARD_API_KEY", "")

app = FastAPI(title="ModelGuard AI", version=__version__,
              description="Open-weight model security & risk assessment. "
                          "Secure Before You Deploy.")
app.add_middleware(CORSMiddleware,
                   allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


def require_api_key(x_api_key: str = Header(default="")) -> None:
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(401, "invalid or missing X-API-Key")


@app.on_event("startup")
def _startup() -> None:
    storage.init_db()
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "modelguard-ai", "version": __version__}


def _execute(scan_id: str, package_path: Path, behaviour: str, leakage: str) -> None:
    storage.update_scan(scan_id, "running")
    try:
        report = run_scan_isolated(package_path, behaviour, leakage)
        storage.update_scan(scan_id, "completed", report=report)
    except Exception as exc:  # worker timeout / crash — recorded, not hidden
        storage.update_scan(scan_id, "failed", error=str(exc)[:1000])


@app.post("/api/scans", dependencies=[Depends(require_api_key)], status_code=202)
async def create_scan(background: BackgroundTasks, file: UploadFile = File(...),
                      behaviour: str = "none", leakage: str = "none") -> dict:
    """Upload a model package (.zip/.tar.gz) or single weight file to scan."""
    if behaviour not in ("none", "demo-clean", "demo-backdoored"):
        raise HTTPException(422, "invalid behaviour option")
    if leakage not in ("none", "demo-safe", "demo-memorizing"):
        raise HTTPException(422, "invalid leakage option")
    name = Path(file.filename or "upload").name
    scan_id = storage.create_scan(model_name=name, source="upload")
    dest_dir = UPLOAD_DIR / scan_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / name
    size = 0
    with open(dest, "wb") as fh:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_UPLOAD:
                fh.close()
                shutil.rmtree(dest_dir, ignore_errors=True)
                storage.update_scan(scan_id, "failed", error="upload too large")
                raise HTTPException(413, f"upload exceeds {MAX_UPLOAD} bytes")
            fh.write(chunk)
    background.add_task(_execute, scan_id, dest, behaviour, leakage)
    return {"id": scan_id, "status": "queued", "model_name": name}


@app.post("/api/demo/{variant}", dependencies=[Depends(require_api_key)], status_code=202)
def demo_scan(variant: str, background: BackgroundTasks) -> dict:
    """One-click synthetic demo: variant = clean | suspicious."""
    if variant not in ("clean", "suspicious"):
        raise HTTPException(404, "variant must be clean or suspicious")
    tmp = Path(tempfile.mkdtemp(prefix="modelguard-demo-"))
    pkg = (make_clean_package(tmp) if variant == "clean"
           else make_suspicious_package(tmp))
    scan_id = storage.create_scan(model_name=pkg.name, source=f"demo-{variant}")
    behaviour = "demo-clean" if variant == "clean" else "demo-backdoored"
    leakage = "demo-safe" if variant == "clean" else "demo-memorizing"
    background.add_task(_execute, scan_id, pkg, behaviour, leakage)
    return {"id": scan_id, "status": "queued", "model_name": pkg.name}


@app.get("/api/scans", dependencies=[Depends(require_api_key)])
def list_scans(limit: int = 50) -> list[dict]:
    return storage.list_scans(limit=min(limit, 200))


@app.get("/api/scans/{scan_id}", dependencies=[Depends(require_api_key)])
def get_scan(scan_id: str) -> dict:
    scan = storage.get_scan(scan_id)
    if not scan:
        raise HTTPException(404, "scan not found")
    return scan


@app.get("/api/scans/{scan_id}/report.json", dependencies=[Depends(require_api_key)])
def download_json(scan_id: str):
    scan = storage.get_scan(scan_id)
    if not scan or not scan.get("report"):
        raise HTTPException(404, "report not available")
    return JSONResponse(scan["report"], headers={
        "Content-Disposition": f'attachment; filename="modelguard-{scan_id}.json"'})


@app.get("/api/scans/{scan_id}/report.html", dependencies=[Depends(require_api_key)])
def download_html(scan_id: str):
    scan = storage.get_scan(scan_id)
    if not scan or not scan.get("report"):
        raise HTTPException(404, "report not available")
    return HTMLResponse(render_html(scan["report"]), headers={
        "Content-Disposition": f'attachment; filename="modelguard-{scan_id}.html"'})


class CompareRequest(BaseModel):
    left_id: str
    right_id: str


@app.post("/api/compare", dependencies=[Depends(require_api_key)])
def compare(req: CompareRequest) -> dict:
    left, right = storage.get_scan(req.left_id), storage.get_scan(req.right_id)
    if not left or not left.get("report") or not right or not right.get("report"):
        raise HTTPException(404, "both scans must exist and be completed")
    return compare_reports(left["report"], right["report"])


@app.get("/", response_class=PlainTextResponse)
def root() -> str:
    return ("ModelGuard AI API — Secure Before You Deploy.\n"
            "Docs at /docs · health at /health · frontend on :5173\n")
