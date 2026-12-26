CREATE TABLE IF NOT EXISTS activity_events (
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

CREATE TABLE IF NOT EXISTS worker_heartbeats (
    worker_id TEXT PRIMARY KEY,
    skill_name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('idle', 'running', 'error', 'stopped')),
    task_id UUID,
    detail TEXT,
    last_seen_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_activity_events_created
    ON activity_events(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_activity_events_task
    ON activity_events(task_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_worker_heartbeats_last_seen
    ON worker_heartbeats(last_seen_at DESC);
