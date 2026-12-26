CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE customers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    description TEXT,
    scope_summary TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE TABLE engagements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'planned' CHECK (status IN ('planned', 'active', 'completed', 'archived')),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE TABLE scope_registry (
    sid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    engagement_id UUID NOT NULL REFERENCES engagements(id) ON DELETE CASCADE,
    pattern TEXT NOT NULL,
    scope_type TEXT NOT NULL CHECK (scope_type IN ('domain', 'cidr', 'ip')),
    port INTEGER CHECK (port BETWEEN 1 AND 65535),
    status TEXT NOT NULL DEFAULT 'requested' CHECK (status IN ('requested', 'pending_approval', 'active', 'denied', 'revoked')),
    requested_by TEXT NOT NULL,
    approved_by TEXT,
    approved_at TIMESTAMP WITH TIME ZONE,
    reason TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'operator',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    CONSTRAINT active_scope_has_approval CHECK (
        status <> 'active' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)
    ),
    CONSTRAINT active_scope_has_port CHECK (
        status <> 'active' OR port IS NOT NULL
    )
);

CREATE TABLE pending_nonces (
    nonce_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scope_request_id UUID NOT NULL REFERENCES scope_registry(sid) ON DELETE CASCADE,
    server_nonce TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    expiry TIMESTAMP WITH TIME ZONE NOT NULL,
    consumed BOOLEAN NOT NULL DEFAULT FALSE,
    consumed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE TABLE audit_logs (
    id BIGSERIAL PRIMARY KEY,
    engagement_id UUID REFERENCES engagements(id),
    action TEXT NOT NULL,
    source_worker_id TEXT,
    target_host TEXT,
    target_ip TEXT,
    target_port INTEGER CHECK (target_port BETWEEN 1 AND 65535),
    matched_sid UUID REFERENCES scope_registry(sid),
    decision TEXT NOT NULL CHECK (decision IN ('ALLOWED', 'DENIED', 'REJECTED')),
    reason TEXT,
    cert_serial TEXT,
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE TABLE findings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    engagement_id UUID NOT NULL REFERENCES engagements(id) ON DELETE CASCADE,
    severity TEXT NOT NULL CHECK (severity IN ('informational', 'low', 'medium', 'high', 'critical')),
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'false_positive', 'duplicate', 'ignored', 'confirmed')),
    description TEXT NOT NULL,
    sid UUID REFERENCES scope_registry(sid),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE TABLE evidence (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    finding_id UUID NOT NULL REFERENCES findings(id) ON DELETE CASCADE,
    sid UUID NOT NULL REFERENCES scope_registry(sid),
    asset_type TEXT NOT NULL CHECK (asset_type IN ('domain', 'subdomain', 'ip', 'service', 'traffic')),
    asset_value TEXT NOT NULL,
    verification_ref TEXT NOT NULL,
    verified_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_by TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE TABLE raw_logs (
    id BIGSERIAL PRIMARY KEY,
    finding_id UUID REFERENCES findings(id) ON DELETE CASCADE,
    tool_output TEXT NOT NULL,
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE TABLE activity_events (
    id BIGSERIAL PRIMARY KEY,
    task_id UUID,
    engagement_id UUID,
    intent TEXT,
    skill_name TEXT,
    skill_version TEXT,
    scope_sids JSONB,
    event_type TEXT NOT NULL,
    status TEXT NOT NULL,
    worker_id TEXT,
    detail TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE TABLE worker_heartbeats (
    worker_id TEXT PRIMARY KEY,
    skill_name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('idle', 'running', 'error', 'stopped')),
    task_id UUID,
    detail TEXT,
    last_seen_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE TABLE coverage_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    engagement_id UUID NOT NULL REFERENCES engagements(id) ON DELETE CASCADE,
    sid UUID NOT NULL REFERENCES scope_registry(sid),
    category TEXT NOT NULL CHECK (category IN ('domain', 'subdomain', 'ip', 'service')),
    target_value TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'untested' CHECK (status IN ('untested', 'tested', 'blocked')),
    last_tested_at TIMESTAMP WITH TIME ZONE,
    UNIQUE (sid, category, target_value)
);

CREATE FUNCTION require_verified_evidence() RETURNS trigger AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM evidence e
        WHERE e.finding_id = NEW.id
          AND e.verified_at IS NOT NULL
          AND (NEW.sid IS NULL OR e.sid = NEW.sid)
    ) THEN
        RAISE EXCEPTION 'confirmed finding requires verified evidence bound to the same scope';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER findings_insert_require_evidence
AFTER INSERT ON findings
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW WHEN (NEW.status = 'confirmed')
EXECUTE FUNCTION require_verified_evidence();

CREATE CONSTRAINT TRIGGER findings_update_require_evidence
AFTER UPDATE OF status ON findings
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW WHEN (NEW.status = 'confirmed')
EXECUTE FUNCTION require_verified_evidence();

CREATE VIEW engagement_coverage AS
SELECT
    engagement_id,
    category,
    COUNT(*) AS total_items,
    COUNT(*) FILTER (WHERE status = 'tested') AS tested_items,
    COUNT(*) FILTER (WHERE status = 'untested') AS untested_items,
    COUNT(*) FILTER (WHERE status = 'blocked') AS blocked_items,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE status = 'tested') / NULLIF(COUNT(*), 0),
        2
    ) AS coverage_pct
FROM coverage_items
GROUP BY engagement_id, category;

CREATE INDEX idx_scope_engagement_status ON scope_registry(engagement_id, status);
CREATE INDEX idx_nonce_consumed_expiry ON pending_nonces(consumed, expiry);
CREATE INDEX idx_audit_engagement_timestamp ON audit_logs(engagement_id, timestamp);
CREATE INDEX idx_findings_engagement_status ON findings(engagement_id, status);
CREATE INDEX idx_evidence_finding ON evidence(finding_id);
CREATE INDEX idx_coverage_engagement_category ON coverage_items(engagement_id, category);
CREATE INDEX idx_activity_events_created ON activity_events(created_at DESC);
CREATE INDEX idx_activity_events_task ON activity_events(task_id, created_at DESC);
CREATE INDEX idx_worker_heartbeats_last_seen ON worker_heartbeats(last_seen_at DESC);
