CREATE TABLE IF NOT EXISTS plans (
    id SERIAL PRIMARY KEY,
    code VARCHAR(32) NOT NULL UNIQUE,
    name VARCHAR(64) NOT NULL,
    monthly_price_cents INTEGER NOT NULL DEFAULT 0,
    currency VARCHAR(8) NOT NULL DEFAULT 'USD',
    proposed_domain_quota INTEGER NOT NULL DEFAULT 1,
    features_json TEXT NOT NULL DEFAULT '[]',
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS subscriptions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id),
    plan_id INTEGER NOT NULL REFERENCES plans(id),
    status VARCHAR(32) NOT NULL DEFAULT 'preview_free',
    provider VARCHAR(32) NOT NULL DEFAULT 'disabled',
    provider_customer_id VARCHAR(128),
    provider_subscription_id VARCHAR(128),
    current_period_start TIMESTAMPTZ,
    current_period_end TIMESTAMPTZ,
    cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS billing_records (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    subscription_id INTEGER REFERENCES subscriptions(id),
    plan_code VARCHAR(32) NOT NULL,
    amount_cents INTEGER NOT NULL,
    currency VARCHAR(8) NOT NULL DEFAULT 'USD',
    status VARCHAR(32) NOT NULL,
    provider VARCHAR(32) NOT NULL DEFAULT 'disabled',
    provider_invoice_id VARCHAR(128) UNIQUE,
    description VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_billing_records_user_id ON billing_records (user_id);

CREATE TABLE IF NOT EXISTS billing_webhook_events (
    id SERIAL PRIMARY KEY,
    provider VARCHAR(32) NOT NULL,
    event_id VARCHAR(128) NOT NULL UNIQUE,
    event_type VARCHAR(64) NOT NULL,
    payload_hash VARCHAR(64) NOT NULL,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE plans ALTER COLUMN created_at SET DEFAULT NOW();

INSERT INTO plans (code, name, monthly_price_cents, currency, proposed_domain_quota, features_json, active, created_at)
VALUES
    ('free', 'Free', 0, 'USD', 1, '["Personal projects", "Basic DNS management", "Rule-based name generator"]', TRUE, NOW()),
    ('pro', 'Pro', 499, 'USD', 10, '["Developer projects", "Advanced DNS management", "Priority configuration diagnostics"]', TRUE, NOW()),
    ('business', 'Business', 1499, 'USD', 50, '["Multiple projects", "Team-oriented features", "Extended API rate limits"]', TRUE, NOW())
ON CONFLICT (code) DO NOTHING;
