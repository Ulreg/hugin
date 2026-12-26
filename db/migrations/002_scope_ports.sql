ALTER TABLE scope_registry
    ADD COLUMN port INTEGER CHECK (port BETWEEN 1 AND 65535);

ALTER TABLE audit_logs
    ADD COLUMN target_port INTEGER CHECK (target_port BETWEEN 1 AND 65535);

ALTER TABLE scope_registry
    ADD CONSTRAINT active_scope_has_port CHECK (
        status <> 'active' OR port IS NOT NULL
    ) NOT VALID;
