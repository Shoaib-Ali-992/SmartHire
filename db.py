"""SQLite and PostgreSQL storage. Short write transactions protect state transitions."""

from contextlib import closing, contextmanager
import json
import sqlite3
from storage import postgres, Postgres
from pathlib import Path
from ai_schema import SQL
from account_access import SCHEMA as ACCESS_SCHEMA

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('recruiter', 'applicant')),
    auth_version INTEGER NOT NULL DEFAULT 0,
    verified INTEGER NOT NULL DEFAULT 0 CHECK(verified IN (0, 1)),
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS login_sessions (
    digest TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS login_sessions_expiry ON login_sessions(expires);
CREATE TABLE IF NOT EXISTS account_tokens (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL CHECK(kind IN ('verify', 'reset')),
    digest TEXT NOT NULL UNIQUE,
    expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    team TEXT NOT NULL,
    type TEXT NOT NULL,
    mode TEXT NOT NULL,
    description TEXT NOT NULL,
    skills TEXT NOT NULL,
    experience INTEGER NOT NULL CHECK(experience BETWEEN 0 AND 70),
    open INTEGER NOT NULL CHECK(open IN (0, 1)),
    created TEXT NOT NULL,
    updated TEXT,
    deadline TEXT,
    archived TEXT
);
CREATE INDEX IF NOT EXISTS jobs_owner ON jobs(owner, created);
CREATE TABLE IF NOT EXISTS private_resumes (
    applicant_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    revision TEXT NOT NULL UNIQUE,
    filename TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('pdf', 'docx')),
    resume BLOB NOT NULL,
    uploaded TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS private_reviews (
    applicant_id TEXT PRIMARY KEY REFERENCES private_resumes(applicant_id) ON DELETE CASCADE,
    id TEXT NOT NULL UNIQUE,
    revision TEXT NOT NULL,
    target TEXT NOT NULL,
    processing TEXT NOT NULL DEFAULT 'Queued',
    result TEXT,
    issue TEXT,
    updated TEXT NOT NULL,
    lease TEXT,
    lease_until INTEGER
);
CREATE TABLE IF NOT EXISTS ai_usage (
    provider TEXT PRIMARY KEY,
    day INTEGER NOT NULL DEFAULT 0,
    calls INTEGER NOT NULL DEFAULT 0,
    blocked_until INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS applications (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES jobs(id),
    applicant_id TEXT NOT NULL REFERENCES users(id),
    filename TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('pdf', 'docx')),
    resume BLOB NOT NULL,
    criteria TEXT NOT NULL,
    job_snapshot TEXT,
    experience INTEGER CHECK(experience BETWEEN 0 AND 70),
    status TEXT NOT NULL DEFAULT 'In review'
        CHECK(status IN ('In review', 'Shortlisted', 'On hold', 'Rejected')),
    processing TEXT NOT NULL DEFAULT 'Queued'
        CHECK(processing IN ('Queued', 'Processing', 'Ready', 'Needs attention')),
    score INTEGER CHECK(score BETWEEN 0 AND 100),
    matched TEXT NOT NULL DEFAULT '[]',
    missing TEXT NOT NULL DEFAULT '[]',
    feedback TEXT,
    questions TEXT,
    coaching TEXT,
    profile TEXT,
    evidence TEXT,
    analysis_source TEXT,
    issue TEXT,
    applied TEXT NOT NULL,
    updated TEXT,
    resume_updated TEXT,
    lease_key TEXT,
    lease_until INTEGER,
    UNIQUE(job_id, applicant_id)
);
CREATE INDEX IF NOT EXISTS applications_applicant ON applications(applicant_id, applied);
CREATE INDEX IF NOT EXISTS applications_processing ON applications(processing, lease_until, applied);
CREATE TABLE IF NOT EXISTS application_events (
    id INTEGER PRIMARY KEY,
    application_id TEXT NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    label TEXT NOT NULL,
    occurred TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS application_events_application ON application_events(application_id, id);
CREATE TABLE IF NOT EXISTS outbox (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    next_attempt INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    lease_key TEXT,
    lease_until INTEGER,
    sent_at TEXT
);
CREATE INDEX IF NOT EXISTS outbox_pending ON outbox(sent_at, next_attempt, lease_until);
CREATE TABLE IF NOT EXISTS rate_limits (
    bucket TEXT PRIMARY KEY,
    count INTEGER NOT NULL,
    expires INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS members(
 user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, administrator INTEGER DEFAULT 0,
 suspended INTEGER DEFAULT 0, plan TEXT DEFAULT 'Free', plan_until TEXT, company TEXT DEFAULT '',
 website TEXT DEFAULT '', logo TEXT DEFAULT '', approved INTEGER DEFAULT 0,
 about TEXT DEFAULT '', skills TEXT DEFAULT '', location TEXT DEFAULT '', blind INTEGER DEFAULT 0,
 totp TEXT, last_otp INTEGER DEFAULT 0, google_id TEXT UNIQUE, subscription TEXT UNIQUE, customer TEXT
);
CREATE TABLE IF NOT EXISTS saved_jobs(
 user_id TEXT REFERENCES users(id) ON DELETE CASCADE, job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE,
 PRIMARY KEY(user_id,job_id)
);
CREATE TABLE IF NOT EXISTS teammates(
 owner TEXT REFERENCES users(id) ON DELETE CASCADE, colleague TEXT REFERENCES users(id) ON DELETE CASCADE,
 PRIMARY KEY(owner,colleague)
);
CREATE TABLE IF NOT EXISTS history(
 id TEXT PRIMARY KEY, application_id TEXT REFERENCES applications(id) ON DELETE CASCADE,
 author TEXT REFERENCES users(id) ON DELETE CASCADE, category TEXT, detail TEXT, created TEXT
);
CREATE TABLE IF NOT EXISTS meetings(
 application_id TEXT PRIMARY KEY REFERENCES applications(id) ON DELETE CASCADE,
 start_at TEXT, link TEXT, stage TEXT, offer TEXT, updated TEXT
);
CREATE TABLE IF NOT EXISTS tickets(
 id TEXT PRIMARY KEY, author TEXT REFERENCES users(id) ON DELETE CASCADE,
 job_id TEXT REFERENCES jobs(id) ON DELETE SET NULL, details TEXT, answer TEXT, created TEXT
);
CREATE TABLE IF NOT EXISTS audit(
 id TEXT PRIMARY KEY, actor TEXT, event TEXT, created TEXT
);
CREATE TABLE IF NOT EXISTS preferences(
 name TEXT PRIMARY KEY, setting TEXT
);
CREATE TABLE IF NOT EXISTS usage_log(
 user_id TEXT REFERENCES users(id) ON DELETE CASCADE, feature TEXT, month TEXT, amount INTEGER DEFAULT 0,
 PRIMARY KEY(user_id,feature,month)
);
CREATE TABLE IF NOT EXISTS session_codes(
 id TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
 secret TEXT, purpose TEXT, expires INTEGER, auth_version INTEGER
);
CREATE TABLE IF NOT EXISTS past_reviews(
 user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
 score INTEGER, title TEXT, criteria TEXT, created TEXT
);
CREATE TABLE IF NOT EXISTS bulk_review(
 id TEXT PRIMARY KEY, owner TEXT REFERENCES users(id) ON DELETE CASCADE,
 job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE, label TEXT, result TEXT, created TEXT
);
CREATE TABLE IF NOT EXISTS job_controls(
 job_id TEXT PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE, blocked INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS teammates_colleague ON teammates(colleague);
CREATE INDEX IF NOT EXISTS members_suspension ON members(suspended);
CREATE INDEX IF NOT EXISTS history_application ON history(application_id);
CREATE INDEX IF NOT EXISTS session_codes_expiry ON session_codes(expires);
CREATE INDEX IF NOT EXISTS bulk_owner ON bulk_review(owner);
CREATE INDEX IF NOT EXISTS tickets_author ON tickets(author);
CREATE TABLE IF NOT EXISTS billing_events(id TEXT PRIMARY KEY, processed TEXT);
"""


SCHEMA += SQL + ACCESS_SCHEMA


def connect(path):
    if postgres(path):
        return Postgres(path)
    conn = sqlite3.connect(path, timeout=8, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def retire_legacy_access(conn):
    # Retire all previous remote access, retaining users, submitted files and saved work.
    for table in ("ai_replays","ai_grants","ai_clients","ai_assertions","ai_tasks"):
        conn.execute("DROP TABLE IF EXISTS " + table)
    conn.execute("DELETE FROM ai_settings WHERE name IN ('queue','enabled.chatgpt','enabled.muse') OR name LIKE 'route.%'")
    conn.execute("UPDATE ai_questions SET share=0 WHERE share<>0")


def postgres_schema(conn):
    # SQLite REAL values are 64-bit. Preserve unit prices and metering precision.
    schema = (SCHEMA.replace("INTEGER PRIMARY KEY", "BIGSERIAL PRIMARY KEY")
              .replace(" BLOB", " BYTEA").replace(" REAL", " DOUBLE PRECISION"))
    for statement in schema.split(";"):
        if statement.strip():
            conn.execute(statement)
    conn.execute("ALTER TABLE applications ADD COLUMN IF NOT EXISTS insights TEXT")
    conn.execute(
        "ALTER TABLE applications ADD COLUMN IF NOT EXISTS resume_version INTEGER NOT NULL DEFAULT 1"
    )


def initialize(path):
    if postgres(path):
        with closing(connect(path)) as conn, write(conn):
            postgres_schema(conn)
            retire_legacy_access(conn)
        return
    Path(path).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(connect(path)) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        with write(conn):
            retire_legacy_access(conn)
            additions = {
                "jobs": {"updated": "TEXT", "deadline": "TEXT", "archived": "TEXT"},
                "applications": {
                    "experience": "INTEGER CHECK(experience BETWEEN 0 AND 70)",
                    "insights": "TEXT",
                    "profile": "TEXT",
                    "evidence": "TEXT",
                    "analysis_source": "TEXT",
                    "updated": "TEXT",
                    "resume_updated": "TEXT",
                    "resume_version": "INTEGER NOT NULL DEFAULT 1",
                    "job_snapshot": "TEXT",
                    "coaching": "TEXT",
                },
            }
            for table, definitions in additions.items():
                existing = {column["name"] for column in conn.execute(f"PRAGMA table_info({table})")}
                for column, definition in definitions.items():
                    if column not in existing:
                        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
                if table == "applications" and "analysis_source" not in existing:
                    conn.execute(
                        "UPDATE applications SET processing='Queued' WHERE processing='Ready' AND length(resume)>0"
                    )


@contextmanager
def write(conn):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.rollback()
        raise
    else:
        conn.commit()


def json_text(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def application_event(conn, application_id, label, occurred):
    conn.execute(
        "INSERT INTO application_events(application_id,label,occurred) VALUES (?,?,?)",
        (application_id, label, occurred),
    )
