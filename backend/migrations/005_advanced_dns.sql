ALTER TABLE dns_records ALTER COLUMN kind TYPE VARCHAR(8);
ALTER TABLE dns_records ADD COLUMN IF NOT EXISTS sync_error VARCHAR(255);
ALTER TABLE dns_records ADD COLUMN IF NOT EXISTS last_synced_at TIMESTAMPTZ;
ALTER TABLE dns_records ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
ALTER TABLE dns_records ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

ALTER TABLE dns_records DROP CONSTRAINT IF EXISTS dns_records_domain_id_kind_key;
ALTER TABLE dns_records DROP CONSTRAINT IF EXISTS uq_dns_records_domain_kind_value;
ALTER TABLE dns_records ADD CONSTRAINT uq_dns_records_domain_kind_value UNIQUE (domain_id, kind, value);

CREATE TABLE IF NOT EXISTS dns_record_history (
    id SERIAL PRIMARY KEY,
    domain_id INTEGER NOT NULL REFERENCES domains(id),
    actor_id INTEGER NOT NULL REFERENCES users(id),
    action VARCHAR(32) NOT NULL,
    kind VARCHAR(8) NOT NULL,
    value VARCHAR(253) NOT NULL,
    ttl INTEGER NOT NULL,
    detail VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_dns_record_history_domain_id ON dns_record_history (domain_id);
