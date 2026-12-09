CREATE TABLE IF NOT EXISTS rate_limit_buckets (
    bucket_key VARCHAR(160) PRIMARY KEY,
    window_start BIGINT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0
);
