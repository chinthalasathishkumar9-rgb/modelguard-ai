import type { Comparison, Report, Scan } from "./types";
import demoReports from "./demoReports.json";
import cleanHtml from "../../examples/output/clean-report.html?raw";
import suspiciousHtml from "../../examples/output/suspicious-report.html?raw";

// The real ModelGuard Python scanner, bundled as text and executed in the
// visitor's browser with Pyodide (Python compiled to WebAssembly). Uploaded
// files are scanned locally on the visitor's device — nothing is uploaded
// to a server. Set VITE_API_BASE_URL at build time to use the FastAPI
// backend instead (full-stack deployment).
import pyInit from "../../src/modelguard/__init__.py?raw";
import pyModels from "../../src/modelguard/models.py?raw";
import pyPickle from "../../src/modelguard/pickle_inspect.py?raw";
import pySafetensors from "../../src/modelguard/safetensors_inspect.py?raw";
import pyScanner from "../../src/modelguard/scanner.py?raw";
import pyBackdoor from "../../src/modelguard/backdoor.py?raw";
import pyLeakage from "../../src/modelguard/leakage.py?raw";
import pyRisk from "../../src/modelguard/risk.py?raw";
import pyOrchestrator from "../../src/modelguard/orchestrator.py?raw";
import pyCompare from "../../src/modelguard/compare.py?raw";
import pyReportHtml from "../../src/modelguard/report_html.py?raw";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
export const BROWSER_MODE = !API_BASE;
export const MAX_UPLOAD_BYTES = 100 * 1024 * 1024; // browser memory limit

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json() as Promise<T>;
}

// ---------------------------------------------------------------------------
// Browser mode: in-memory scan store + Pyodide scanner
// ---------------------------------------------------------------------------

const store = new Map<string, Scan>();
const htmlReports = new Map<string, string>();
const blobUrls = new Map<string, string>();

function makeScan(report: Report, source: string): Scan {
  const scan: Scan = {
    id: `scan-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`,
    created_at: new Date().toISOString(),
    model_name: report.model.name,
    source,
    status: "completed",
    verdict: report.risk.verdict,
    risk_score: report.risk.score,
    error: null,
    report,
  };
  store.set(scan.id, scan);
  return scan;
}

function ensureDemoScans(): void {
  if (store.size > 0) return;
  const clean = makeScan(demoReports.clean as unknown as Report, "demo-clean");
  htmlReports.set(clean.id, cleanHtml);
  const suspicious = makeScan(
    demoReports.suspicious as unknown as Report, "demo-suspicious");
  htmlReports.set(suspicious.id, suspiciousHtml);
}

const PYODIDE_VERSION = "0.26.4";
const PYODIDE_CDN = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

type Pyodide = {
  FS: {
    mkdir: (path: string) => void;
    writeFile: (path: string, data: string | Uint8Array) => void;
    unlink: (path: string) => void;
  };
  runPython: (code: string) => unknown;
};

declare global {
  interface Window {
    loadPyodide?: (opts: { indexURL: string }) => Promise<Pyodide>;
  }
}

let pyodidePromise: Promise<Pyodide> | null = null;

function loadScannerEngine(): Promise<Pyodide> {
  if (!pyodidePromise) {
    pyodidePromise = (async () => {
      if (!window.loadPyodide) {
        await new Promise<void>((resolve, reject) => {
          const script = document.createElement("script");
          script.src = `${PYODIDE_CDN}pyodide.js`;
          script.onload = () => resolve();
          script.onerror = () =>
            reject(new Error("Could not load the in-browser scanner engine. " +
              "Check your internet connection and try again."));
          document.head.appendChild(script);
        });
      }
      const py = await window.loadPyodide!({ indexURL: PYODIDE_CDN });
      try { py.FS.mkdir("/modelguard"); } catch { /* already exists */ }
      const sources: Record<string, string> = {
        "__init__.py": pyInit, "models.py": pyModels,
        "pickle_inspect.py": pyPickle, "safetensors_inspect.py": pySafetensors,
        "scanner.py": pyScanner, "backdoor.py": pyBackdoor,
        "leakage.py": pyLeakage, "risk.py": pyRisk,
        "orchestrator.py": pyOrchestrator, "compare.py": pyCompare,
        "report_html.py": pyReportHtml,
      };
      for (const [name, code] of Object.entries(sources)) {
        py.FS.writeFile(`/modelguard/${name}`, code);
      }
      py.runPython('import sys; sys.path.insert(0, "/")');
      return py;
    })();
  }
  return pyodidePromise;
}

async function browserUpload(file: File): Promise<{ id: string }> {
  if (file.size > MAX_UPLOAD_BYTES) {
    throw new Error(
      `File is ${(file.size / 1024 / 1024).toFixed(0)} MB — the in-browser ` +
      `scanner accepts up to ${MAX_UPLOAD_BYTES / 1024 / 1024} MB so your ` +
      `browser does not run out of memory. For larger models, run the ` +
      `ModelGuard CLI or backend from the GitHub repo.`);
  }
  const py = await loadScannerEngine();
  const safeName = file.name.replace(/[^A-Za-z0-9._-]/g, "_") || "model-package";
  const path = `/tmp/${safeName}`;
  py.FS.writeFile(path, new Uint8Array(await file.arrayBuffer()));
  try {
    const out = py.runPython(`
import json
from modelguard.orchestrator import run_scan, ScanOptions
from modelguard.scanner import ScanConfig
from modelguard.report_html import render_html
report = run_scan(${JSON.stringify(path)}, ScanOptions(
    scan_config=ScanConfig(inspect_bytes=32 * 1024 * 1024, max_files=2000)))
json.dumps({"report": report, "html": render_html(report)})
`) as string;
    const { report, html } = JSON.parse(out) as { report: Report; html: string };
    const scan = makeScan(report, "browser-upload");
    htmlReports.set(scan.id, html);
    return { id: scan.id };
  } finally {
    try { py.FS.unlink(path); } catch { /* already gone */ }
  }
}

function browserCompare(leftId: string, rightId: string): Comparison {
  const left = store.get(leftId)?.report;
  const right = store.get(rightId)?.report;
  if (!left || !right) throw new Error("Select two completed scans to compare.");
  const filesOf = (r: Report) =>
    new Map(r.package.files.map((f) => [f.path, f.sha256]));
  const lf = filesOf(left), rf = filesOf(right);
  const added = [...rf.keys()].filter((p) => !lf.has(p)).sort();
  const removed = [...lf.keys()].filter((p) => !rf.has(p)).sort();
  const changed = [...lf.keys()]
    .filter((p) => rf.has(p) && rf.get(p) !== lf.get(p)).sort();
  const keysOf = (r: Report) =>
    new Set(r.findings.map((f) => `${f.id}${f.file ? ` (${f.file})` : ""}`));
  const lk = keysOf(left), rk = keysOf(right);
  const newFindings = [...rk].filter((k) => !lk.has(k)).sort();
  const resolved = [...lk].filter((k) => !rk.has(k)).sort();
  const riskDelta = right.risk.score - left.risk.score;
  return {
    summary: `${added.length} file(s) added, ${removed.length} removed, ` +
      `${changed.length} changed; ${newFindings.length} new finding(s), ` +
      `${resolved.length} resolved; risk ${riskDelta >= 0 ? "+" : ""}${riskDelta}.`,
    risk_delta: riskDelta,
    identical_package: left.model.package_hash === right.model.package_hash,
    files: {
      added, removed, changed,
      unchanged_count: [...lf.keys()].filter((p) => rf.has(p)).length - changed.length,
    },
    findings: { new: newFindings, resolved },
    dependencies: { added: [], removed: [] },
  };
}

function blobUrl(key: string, content: string, type: string): string {
  if (!blobUrls.has(key)) {
    blobUrls.set(key, URL.createObjectURL(new Blob([content], { type })));
  }
  return blobUrls.get(key)!;
}

// ---------------------------------------------------------------------------
// Public API (browser mode by default, FastAPI backend if configured)
// ---------------------------------------------------------------------------

export const api = {
  health: async () => BROWSER_MODE
    ? { status: "browser", version: "1.0.0" }
    : fetch(`${API_BASE}/health`).then((r) =>
        json<{ status: string; version: string }>(r)),

  listScans: async (): Promise<Scan[]> => {
    if (!BROWSER_MODE) {
      return fetch(`${API_BASE}/api/scans`).then((r) => json<Scan[]>(r));
    }
    ensureDemoScans();
    return [...store.values()].reverse()
      .map(({ report: _report, ...rest }) => rest);
  },

  getScan: async (id: string): Promise<Scan> => {
    if (!BROWSER_MODE) {
      return fetch(`${API_BASE}/api/scans/${id}`).then((r) => json<Scan>(r));
    }
    ensureDemoScans();
    const scan = store.get(id);
    if (!scan) throw new Error("Scan not found in this browser session.");
    return scan;
  },

  demo: async (variant: "clean" | "suspicious"): Promise<{ id: string }> => {
    if (!BROWSER_MODE) {
      return fetch(`${API_BASE}/api/demo/${variant}`, { method: "POST" })
        .then((r) => json<{ id: string }>(r));
    }
    ensureDemoScans();
    const scan = [...store.values()]
      .find((s) => s.source === `demo-${variant}`)!;
    return { id: scan.id };
  },

  upload: async (file: File, behaviour: string, leakage: string) => {
    if (BROWSER_MODE) return browserUpload(file);
    const form = new FormData();
    form.append("file", file);
    return fetch(
      `${API_BASE}/api/scans?behaviour=${behaviour}&leakage=${leakage}`,
      { method: "POST", body: form }).then((r) => json<{ id: string }>(r));
  },

  compare: async (left_id: string, right_id: string): Promise<Comparison> => {
    if (BROWSER_MODE) return browserCompare(left_id, right_id);
    return fetch(`${API_BASE}/api/compare`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ left_id, right_id }),
    }).then((r) => json<Comparison>(r));
  },

  reportJsonUrl: (id: string) => {
    if (!BROWSER_MODE) return `${API_BASE}/api/scans/${id}/report.json`;
    const report = store.get(id)?.report;
    return report
      ? blobUrl(`json-${id}`, JSON.stringify(report, null, 2), "application/json")
      : "#";
  },

  reportHtmlUrl: (id: string) => {
    if (!BROWSER_MODE) return `${API_BASE}/api/scans/${id}/report.html`;
    const html = htmlReports.get(id);
    return html ? blobUrl(`html-${id}`, html, "text/html") : "#";
  },
};
