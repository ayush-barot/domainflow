CREATE INDEX IF NOT EXISTS ix_abuse_reports_reporter_status_name ON abuse_reports (reporter_id, status, name);
