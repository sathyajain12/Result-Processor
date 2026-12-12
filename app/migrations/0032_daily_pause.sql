-- The morning check of the Mark sheets can be stopped and started again from the Mark sheets page. While
-- daily_paused_at is set, the daily job skips the session; NULL means it runs as usual.
ALTER TABLE exam_sessions ADD COLUMN daily_paused_at TEXT;
ALTER TABLE exam_sessions ADD COLUMN daily_paused_by TEXT;
