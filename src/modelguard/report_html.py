"""Self-contained HTML rendering of an AI-BOM report (no external assets)."""
from __future__ import annotations

import html
from typing import Any

_SEV_COLOR = {"critical": "#f85149", "high": "#db6d28", "medium": "#d29922",
              "low": "#58a6ff", "info": "#8b949e"}


def _e(v: Any) -> str:
    return html.escape(str(v))


def render_html(report: dict[str, Any]) -> str:
    risk = report["risk"]
    score = risk["score"]
    color = "#f85149" if score >= 60 else "#d29922" if score >= 25 else "#3fb950"
    findings = "".join(
        f"""<tr><td><span class="sev" style="background:{_SEV_COLOR[f['severity']]}">
        {_e(f['severity'])}</span></td><td><strong>{_e(f['title'])}</strong>
        <div class="muted">{_e(f['id'])} · {_e(f['category'])} · {_e(f['status'])}
        {(' · ' + _e(f['file'])) if f.get('file') else ''}</div>
        <div>{_e(f['evidence'])}</div>
        <div class="fix">Fix: {_e(f['remediation'])}</div></td></tr>"""
        for f in report["findings"]) or '<tr><td colspan="2">No findings.</td></tr>'
    files = "".join(
        f"<tr><td>{_e(f['path'])}</td><td>{f['size']:,}</td>"
        f"<td>{_e(f['detected_type'])}</td><td class='mono'>{_e(f['sha256'][:16])}…</td></tr>"
        for f in report["package"]["files"])
    engines = ""
    for name in ("backdoor", "leakage"):
        eng = report["engines"].get(name)
        if eng:
            engines += (f"<div class='card'><h3>{name.title()} engine</h3>"
                        f"<p>Verdict: <strong>{_e(eng['verdict'])}</strong></p>"
                        f"<p class='muted'>{_e(eng['caveat'])}</p></div>")
        else:
            engines += (f"<div class='card'><h3>{name.title()} engine</h3>"
                        f"<p class='muted'>Not completed — no runnable model supplied.</p></div>")
    explanation = "".join(f"<li>{_e(x)}</li>" for x in risk["explanation"])
    caveats = "".join(f"<li>{_e(x)}</li>" for x in report["caveats"])
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>ModelGuard AI report — {_e(report['model']['name'])}</title>
<style>
body{{background:#0d1117;color:#e6edf3;font-family:system-ui,Segoe UI,Roboto,sans-serif;
margin:0;padding:32px;max-width:1080px;margin-inline:auto}}
h1{{margin-bottom:4px}} .muted{{color:#8b949e}} .mono{{font-family:ui-monospace,monospace}}
.card{{background:#161b22;border:1px solid #30363d;border-radius:12px;padding:18px;margin:16px 0}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
.bar{{height:14px;background:#21262d;border-radius:7px;overflow:hidden}}
.bar>div{{height:100%;width:{score}%;background:{color}}}
.sev{{color:#0d1117;font-weight:700;border-radius:6px;padding:2px 8px;text-transform:uppercase;
font-size:12px;white-space:nowrap}}
table{{width:100%;border-collapse:collapse}} td,th{{border-bottom:1px solid #30363d;
padding:10px;text-align:left;vertical-align:top}} .fix{{color:#3fb950;margin-top:6px}}
.big{{font-size:44px;font-weight:800;color:{color}}}
</style></head><body>
<p class="muted">MODELGUARD AI · SECURE BEFORE YOU DEPLOY</p>
<h1>{_e(report['model']['name'])}</h1>
<p class="muted">Generated {_e(report['generated_at'])} · schema {_e(report['schema'])} ·
package hash <span class="mono">{_e(report['model']['package_hash'][:24])}…</span></p>
<div class="card"><div class="big">{score}/100 · grade {_e(risk['grade'])} · {_e(risk['verdict'])}</div>
<div class="bar"><div></div></div>
<p>{risk['confirmed']} confirmed · {risk['suspicious']} suspicious ·
not completed: {_e(', '.join(risk['not_completed']) or 'none')}</p>
<ul>{explanation}</ul></div>
<div class="grid">{engines}</div>
<div class="card"><h2>Findings</h2><table>{findings}</table></div>
<div class="card"><h2>Files ({report['model']['file_count']})</h2>
<table><tr><th>Path</th><th>Bytes</th><th>Detected type</th><th>SHA-256</th></tr>{files}</table></div>
<div class="card"><h2>Caveats</h2><ul>{caveats}</ul></div>
</body></html>"""
