"""Additive connector schema for SQLite and PostgreSQL."""

SQL = """
CREATE TABLE IF NOT EXISTS personal_ai (
 sid TEXT PRIMARY KEY REFERENCES login_sessions(digest) ON DELETE CASCADE,
 provider TEXT NOT NULL, model TEXT NOT NULL, revision TEXT NOT NULL,
 secret BLOB NOT NULL, busy_until INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS ai_settings (
 name TEXT PRIMARY KEY, value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_events (
 id TEXT PRIMARY KEY, provider TEXT NOT NULL, success INTEGER NOT NULL, event TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ai_events_lookup ON ai_events(provider,created);
CREATE TABLE IF NOT EXISTS ai_clients (
 id TEXT PRIMARY KEY, redirect TEXT NOT NULL, created INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_grants (
 id TEXT PRIMARY KEY, client_id TEXT NOT NULL REFERENCES ai_clients(id) ON DELETE CASCADE,
 owner TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, role TEXT NOT NULL, auth_version INTEGER NOT NULL,
 provider TEXT NOT NULL, scopes TEXT NOT NULL, challenge TEXT, code_hash TEXT UNIQUE, expires INTEGER NOT NULL, verified_at TEXT,
 access_hash TEXT UNIQUE, refresh_hash TEXT UNIQUE, valid_until INTEGER NOT NULL, issuer TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_assertions (id TEXT PRIMARY KEY, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ai_replays (
 token_hash TEXT PRIMARY KEY, grant_id TEXT REFERENCES ai_grants(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS ai_versions (
 owner TEXT REFERENCES private_resumes(applicant_id) ON DELETE CASCADE, revision TEXT PRIMARY KEY,
 uploaded TEXT NOT NULL, kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_results (
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 applicant_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 job_id TEXT REFERENCES jobs(id) ON DELETE SET NULL,
 application_id TEXT REFERENCES applications(id) ON DELETE CASCADE,
 private_owner TEXT REFERENCES private_resumes(applicant_id) ON DELETE CASCADE,
 resume_id TEXT NOT NULL, resume_version TEXT NOT NULL, provider TEXT NOT NULL, mode TEXT NOT NULL, category TEXT NOT NULL,
 payload BLOB NOT NULL, fingerprint TEXT UNIQUE NOT NULL, generated TEXT NOT NULL, review_status TEXT NOT NULL DEFAULT 'Pending review',
 reviewed_by TEXT REFERENCES users(id) ON DELETE SET NULL, reviewed_at TEXT,
 CHECK ((private_owner IS NULL) <> (application_id IS NULL))
);
CREATE INDEX IF NOT EXISTS ai_results_lookup ON ai_results(owner,generated);
CREATE INDEX IF NOT EXISTS ai_results_report ON ai_results(owner,resume_id,resume_version,provider,generated);
CREATE TABLE IF NOT EXISTS ai_questions (
 id TEXT PRIMARY KEY, review_id TEXT NOT NULL REFERENCES private_reviews(id) ON DELETE CASCADE,
 question BLOB NOT NULL, created TEXT NOT NULL, share INTEGER NOT NULL DEFAULT 0,
 local_answer BLOB, lease_until INTEGER NOT NULL DEFAULT 0,
 response_id TEXT UNIQUE REFERENCES ai_results(id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX IF NOT EXISTS ai_one_pending ON ai_questions(review_id) WHERE response_id IS NULL;
CREATE INDEX IF NOT EXISTS ai_question_queue ON ai_questions(created) WHERE response_id IS NULL AND local_answer IS NULL;
CREATE TABLE IF NOT EXISTS ai_tasks (
 id TEXT PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
 resume_version INTEGER NOT NULL, status TEXT NOT NULL, lease_hash TEXT, lease_owner TEXT, lease_until INTEGER DEFAULT 0,
 result_id TEXT UNIQUE REFERENCES ai_results(id) ON DELETE SET NULL, issue TEXT, created TEXT NOT NULL,
 updated TEXT NOT NULL, UNIQUE(application_id,resume_version)
);
CREATE INDEX IF NOT EXISTS ai_tasks_lookup ON ai_tasks(status,lease_until,id);
"""
SQL += """
CREATE TABLE IF NOT EXISTS review_jobs (
 review_id TEXT PRIMARY KEY REFERENCES private_reviews(id) ON DELETE CASCADE,
 sid TEXT NOT NULL REFERENCES login_sessions(digest) ON DELETE CASCADE,
 revision TEXT NOT NULL, language TEXT NOT NULL, status TEXT NOT NULL,
 updated INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, wait_until INTEGER NOT NULL DEFAULT 0,
 result_id TEXT REFERENCES ai_results(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS review_jobs_queue ON review_jobs(status,wait_until);
CREATE TABLE IF NOT EXISTS api_meter (
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 period TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL, state TEXT NOT NULL,
 input_tokens INTEGER, output_tokens INTEGER, estimated_usd REAL
);
CREATE INDEX IF NOT EXISTS api_meter_owner ON api_meter(owner,period);
CREATE TABLE IF NOT EXISTS api_limits (
 sid TEXT PRIMARY KEY REFERENCES personal_ai(sid) ON DELETE CASCADE,
 day_limit INTEGER NOT NULL, input_price REAL, output_price REAL
);
CREATE TABLE IF NOT EXISTS review_history (
 review_id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES private_resumes(applicant_id) ON DELETE CASCADE,
 score INTEGER NOT NULL, target TEXT NOT NULL, created TEXT NOT NULL, criteria TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS worker_health (id TEXT PRIMARY KEY,updated INTEGER NOT NULL);
"""

SQL += """
CREATE TABLE IF NOT EXISTS workspace_provider (
 id TEXT PRIMARY KEY, revision TEXT UNIQUE NOT NULL, provider TEXT NOT NULL,
 model TEXT NOT NULL, secret BLOB NOT NULL, daily INTEGER NOT NULL, monthly INTEGER NOT NULL,
 per_user INTEGER NOT NULL, input_price REAL, output_price REAL
);
CREATE TABLE IF NOT EXISTS workspace_meter (
 id TEXT PRIMARY KEY, owner TEXT REFERENCES users(id) ON DELETE SET NULL,
 period TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL, state TEXT NOT NULL,
 input_tokens INTEGER, output_tokens INTEGER, estimated_usd REAL
);
CREATE INDEX IF NOT EXISTS workspace_meter_utc ON workspace_meter(period,owner);
CREATE TABLE IF NOT EXISTS review_reports (
 review_id TEXT PRIMARY KEY REFERENCES private_reviews(id) ON DELETE CASCADE,
 result_id TEXT UNIQUE NOT NULL REFERENCES ai_results(id) ON DELETE CASCADE
);
INSERT INTO review_reports(review_id,result_id)
 SELECT review_id,result_id FROM review_jobs WHERE result_id IS NOT NULL
 ON CONFLICT(review_id) DO NOTHING;
"""


SQL += """
CREATE TABLE IF NOT EXISTS review_steps (
 review_id TEXT REFERENCES private_reviews(id) ON DELETE CASCADE,
 step TEXT NOT NULL, completed TEXT NOT NULL, PRIMARY KEY(review_id,step)
);
"""

