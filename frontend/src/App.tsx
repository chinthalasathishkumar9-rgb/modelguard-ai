import { useCallback, useEffect, useRef, useState } from "react";
import { api, BROWSER_MODE } from "./api";
import type { Comparison, Scan } from "./types";

const SEV: Record<string, string> = {
  critical: "#f85149", high: "#db6d28", medium: "#d29922", low: "#58a6ff", info: "#8b949e",
};
const verdictColor = (v: string | null) =>
  v === "BLOCK" ? "#f85149" : v === "REVIEW" ? "#d29922" : "#3fb950";

export default function App() {
  const [scans, setScans] = useState<Scan[]>([]);
  const [selected, setSelected] = useState<Scan | null>(null);
  const [online, setOnline] = useState<boolean | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sevFilter, setSevFilter] = useState("all");
  const [leftId, setLeftId] = useState("");
  const [rightId, setRightId] = useState("");
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    try {
      const list = await api.listScans();
      setScans(list); setOnline(true); setError("");
      return list;
    } catch {
      setOnline(false);
      setError(BROWSER_MODE ? "Scanner could not start in this browser." : "API unreachable — start the backend on port 8000 (see README).");
      return [];
    }
  }, []);

  useEffect(() => {
    // Open on the suspicious demo so visitors immediately see a full report.
    void refresh().then(async (list) => {
      const demo = list.find((x) => x.source === "demo-suspicious") ?? list[0];
      if (demo) setSelected(await api.getScan(demo.id));
    });
  }, [refresh]);

  const watch = useCallback(async (id: string) => {
    for (let i = 0; i < 60; i++) {
      const scan = await api.getScan(id);
      setSelected(scan);
      if (scan.status === "completed" || scan.status === "failed") break;
      await new Promise((r) => setTimeout(r, 700));
    }
    await refresh(); setBusy(false);
  }, [refresh]);

  const run = async (start: () => Promise<{ id: string }>) => {
    setBusy(true); setError("");
    try { const { id } = await start(); await watch(id); }
    catch (e) { setError(String(e)); setBusy(false); }
  };

  const open = async (id: string) => setSelected(await api.getScan(id));
  const report = selected?.report;
  const findings = report?.findings.filter(
    (f) => sevFilter === "all" || f.severity === sevFilter) ?? [];
  const completed = scans.filter((s) => s.status === "completed");

  return (
    <div className="layout">
      <header>
        <div>
          <p className="eyebrow">OPEN-WEIGHT MODEL SECURITY</p>
          <h1>🛡️ ModelGuard AI</h1>
          <p className="tagline">Secure Before You Deploy.</p>
        </div>
        <span className={`pill ${online ? "ok" : "bad"}`}>
          {online === null ? "starting scanner…" : online ? (BROWSER_MODE ? "live scanner ready" : "API online") : "scanner offline"}
        </span>
      </header>

      {error && <div className="banner">{error}</div>}

      <section className="card">
        <h2>Scan a model package</h2>
        <p className="muted">
          Static file inspection (never executes or deserializes weights),
          backdoor trigger testing, synthetic-data leakage probes, and a
          machine-readable AI Bill of Materials.
          {BROWSER_MODE && <> Uploads are scanned <strong>inside your own
          browser</strong> by the real ModelGuard Python engine — your file
          never leaves your device (up to 100 MB).</>}
        </p>
        <div className="row">
          <button disabled={busy} onClick={() => void run(() => api.demo("clean"))}>
            ▶ Demo: clean model</button>
          <button disabled={busy} className="danger"
            onClick={() => void run(() => api.demo("suspicious"))}>
            ▶ Demo: suspicious model</button>
          <button disabled={busy} className="ghost"
            onClick={() => fileRef.current?.click()}>
            ⬆ Upload package (.zip / .tar.gz / weights)</button>
          <input ref={fileRef} type="file" hidden
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void run(() => api.upload(f, "none", "none"));
              e.target.value = "";
            }} />
          {busy && <span className="muted">Scanning… first upload loads the scanner engine (one-time download).</span>}
        </div>
      </section>

      <div className="grid">
        <section className="card">
          <h2>Scan history</h2>
          {scans.length === 0 && <p className="muted">No scans yet — run a demo.</p>}
          <ul className="history">
            {scans.map((s) => (
              <li key={s.id} className={selected?.id === s.id ? "active" : ""}
                onClick={() => void open(s.id)}>
                <strong>{s.model_name}</strong>
                <span className="muted"> {s.source} · {new Date(s.created_at).toLocaleString()}</span>
                <span className="badge" style={{ background: verdictColor(s.verdict) }}>
                  {s.status === "completed" ? `${s.verdict} · ${s.risk_score}/100` : s.status}
                </span>
              </li>
            ))}
          </ul>

          <h2>Model Version Intelligence</h2>
          <div className="row">
            <select value={leftId} onChange={(e) => setLeftId(e.target.value)}>
              <option value="">Left scan…</option>
              {completed.map((s) => <option key={s.id} value={s.id}>
                {s.model_name} ({s.risk_score}/100)</option>)}
            </select>
            <select value={rightId} onChange={(e) => setRightId(e.target.value)}>
              <option value="">Right scan…</option>
              {completed.map((s) => <option key={s.id} value={s.id}>
                {s.model_name} ({s.risk_score}/100)</option>)}
            </select>
            <button className="ghost" disabled={!leftId || !rightId}
              onClick={() => void api.compare(leftId, rightId).then(setComparison)}>
              Compare</button>
          </div>
          {comparison && (
            <div className="compare">
              <p><strong>{comparison.summary}</strong></p>
              <p className="muted">Identical package: {String(comparison.identical_package)} ·
                risk delta {comparison.risk_delta}</p>
              <p>Files added: {comparison.files.added.join(", ") || "none"}<br />
                Files changed: {comparison.files.changed.join(", ") || "none"}<br />
                New findings: {comparison.findings.new.join("; ") || "none"}<br />
                Resolved: {comparison.findings.resolved.join("; ") || "none"}</p>
            </div>
          )}
        </section>

        <section className="card">
          {!selected && <p className="muted">Select a scan to see findings and risk breakdown.</p>}
          {selected && !report && (
            <p>Status: <strong>{selected.status}</strong>
              {selected.error && <span className="banner">{selected.error}</span>}</p>)}
          {report && (
            <>
              <h2>{report.model.name}</h2>
              <p className="muted mono">sha256 package {report.model.package_hash.slice(0, 24)}… ·
                {report.model.file_count} files · {(report.model.total_size / 1024).toFixed(1)} KiB</p>
              <div className="score" style={{ color: verdictColor(report.risk.verdict) }}>
                {report.risk.score}/100 · grade {report.risk.grade} · {report.risk.verdict}
              </div>
              <div className="bar"><div style={{
                width: `${report.risk.score}%`,
                background: verdictColor(report.risk.verdict) }} /></div>
              <p>{report.risk.confirmed} confirmed · {report.risk.suspicious} suspicious</p>

              <h3>Risk by category</h3>
              {Object.entries(report.risk.by_category).map(([cat, pts]) => (
                <div key={cat} className="catrow">
                  <span>{cat}</span>
                  <div className="bar small"><div style={{ width: `${Math.min(100, pts * 1.6)}%` }} /></div>
                  <span>{pts} pts</span>
                </div>))}
              {Object.keys(report.risk.by_category).length === 0 &&
                <p className="muted">No risk points — no findings.</p>}

              <h3>Engines</h3>
              {(["backdoor", "leakage"] as const).map((name) => {
                const eng = report.engines[name];
                return (
                  <div key={name} className="engine">
                    <strong>{name}</strong>: {eng ? eng.verdict : "not completed"}
                    {eng?.clean_accuracy !== undefined &&
                      <span className="muted"> · clean accuracy {(eng.clean_accuracy * 100).toFixed(0)}%</span>}
                    {eng?.exposure_rate !== undefined &&
                      <span className="muted"> · exposure {(eng.exposure_rate * 100).toFixed(0)}%</span>}
                    {eng?.triggers?.filter((t) => t.flagged).map((t) => (
                      <div key={t.trigger} className="muted">
                        ⚠ {t.trigger}: ASR {(t.attack_success_rate * 100).toFixed(0)}%,
                        L1 {t.mean_l1_divergence.toFixed(2)}</div>))}
                    {eng && <p className="muted small">{eng.caveat}</p>}
                  </div>);
              })}

              <div className="row">
                <h3>Findings ({findings.length})</h3>
                <select value={sevFilter} onChange={(e) => setSevFilter(e.target.value)}>
                  <option value="all">all severities</option>
                  {Object.keys(SEV).map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
                <a className="button ghost" href={api.reportJsonUrl(selected.id)}>
                  ⬇ AI-BOM JSON</a>
                <a className="button ghost" href={api.reportHtmlUrl(selected.id)}>
                  ⬇ HTML report</a>
              </div>
              {findings.map((f, i) => (
                <article key={i} className="finding">
                  <span className="sev" style={{ background: SEV[f.severity] }}>{f.severity}</span>
                  <strong> {f.title}</strong>
                  <div className="muted small">{f.id} · {f.category} · {f.status}
                    {f.file ? ` · ${f.file}` : ""}</div>
                  <p>{f.evidence}</p>
                  <p className="fix">Fix: {f.remediation}</p>
                </article>))}
              {findings.length === 0 && <p className="muted">No findings at this severity.</p>}

              <h3>Caveats</h3>
              <ul className="muted">{report.caveats.map((c) => <li key={c}>{c}</li>)}</ul>
            </>
          )}
        </section>
      </div>
      <footer className="muted">
        ModelGuard AI — deterministic checks + measurable ML tests. A risk score
        is an assessment, not proof of safety. Browser uploads run the file
        security scan locally; backdoor/leakage behaviour tests need a runnable
        model via the CLI/backend in the GitHub repo.
      </footer>
    </div>
  );
}
