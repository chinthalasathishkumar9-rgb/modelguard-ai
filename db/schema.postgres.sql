-- ModelGuard AI — PostgreSQL schema (production counterpart of the
-- zero-setup SQLite store in backend/app/storage.py).
CREATE TABLE IF NOT EXISTS users (
    id            BIGSERIAL PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS models (
    id            BIGSERIAL PRIMARY KEY,
    owner_id      BIGINT REFERENCES users(id) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    package_hash  TEXT NOT NULL,
    metadata      JSONB NOT NULL DEFAULT '{}',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (owner_id, package_hash)
);

CREATE TABLE IF NOT EXISTS scans (
    id          TEXT PRIMARY KEY,
    model_id    BIGINT REFERENCES models(id) ON DELETE SET NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    model_name  TEXT NOT NULL,
    source      TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('queued','running','completed','failed')),
    verdict     TEXT CHECK (verdict IN ('PASS_WITH_CAVEATS','REVIEW','BLOCK')),
    risk_score  INTEGER CHECK (risk_score BETWEEN 0 AND 100),
    report_json JSONB,
    error       TEXT
);
CREATE INDEX IF NOT EXISTS idx_scans_created ON scans(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_scans_verdict ON scans(verdict);

CREATE TABLE IF NOT EXISTS findings (
    id        BIGSERIAL PRIMARY KEY,
    scan_id   TEXT NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
    finding_id TEXT NOT NULL,
    severity  TEXT NOT NULL,
    category  TEXT NOT NULL,
    status    TEXT NOT NULL,
    file      TEXT,
    evidence  TEXT NOT NULL,
    remediation TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_findings_scan ON findings(scan_id);
CREATE INDEX IF NOT EXISTS idx_findings_severity ON findings(severity);

CREATE TABLE IF NOT EXISTS audit_log (
    id         BIGSERIAL PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    action     TEXT NOT NULL,
    detail     TEXT
);
