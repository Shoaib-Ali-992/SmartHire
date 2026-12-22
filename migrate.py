"""Copy a frozen v1 SQLite snapshot into a new PostgreSQL deployment. Never write the source."""
from contextlib import closing
import argparse
import os
from pathlib import Path
import re
import sqlite3

import psycopg
from psycopg import sql
from db import initialize, SCHEMA
from storage import file_key, unlock

# Unfinished sign-in challenges and per-session keys must expire at cutover.
TRANSIENT = set("""login_sessions account_tokens pending_signups signup_receipts recovery_codes
session_codes personal_ai api_limits referral_boosts review_jobs worker_health rate_limits""".split())
FILTERS = {
    "outbox": " WHERE sent_at IS NOT NULL",
    "ai_settings": " WHERE name NOT IN ('queue','enabled.chatgpt','enabled.muse') AND name NOT LIKE 'route.%'",
    "ai_questions": " WHERE response_id IS NOT NULL",
    "hiring_requests": " WHERE result_id IS NOT NULL",
}
PROTECTED={"private_resumes":"resume", "applications":"resume", "ai_results":"payload"}
TABLES=list(dict.fromkeys(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)",SCHEMA)))


def migrate(path, url, commit=False):
    if not url.startswith(("postgresql://","postgres://")) or not file_key():
        raise ValueError("A new PostgreSQL database and original SH_FILE_KEY are required.")
    with closing(sqlite3.connect(Path(path).resolve(strict=True).as_uri()+"?mode=ro",uri=True)) as source:
        source.execute("BEGIN")
        available={x[0] for x in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"users","applications","jobs","private_resumes","ai_results"}.issubset(available):
            raise ValueError("Expected a complete SmartHire SQLite snapshot.")
        if source.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or source.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Check the source database before migration.")
        with psycopg.connect(url) as target:
            if target.execute("SELECT 1 FROM pg_tables WHERE schemaname=current_schema() LIMIT 1").fetchone():
                raise ValueError("Use a fresh empty database. No existing tables can be overwritten.")
        initialize(url)
        counts={}
        with psycopg.connect(url) as target, target.transaction(force_rollback=not commit):
            target.execute("SELECT pg_advisory_xact_lock(725881)")
            for table in TABLES:
                if table not in available or table in TRANSIENT:
                    continue
                name=sql.Identifier(table)
                target.execute(sql.SQL("LOCK TABLE {} IN ACCESS EXCLUSIVE MODE").format(name))
                if target.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1").format(name)).fetchone():
                    raise ValueError("Stop all writers and use a fresh database.")
                fields=[x[0] for x in target.execute("""SELECT column_name FROM information_schema.columns
                    WHERE table_schema=current_schema() AND table_name=%s ORDER BY ordinal_position""",(table,))]
                cols=sql.SQL(",").join(map(sql.Identifier,fields))
                rows=source.execute(f'SELECT * FROM "{table}"'+FILTERS.get(table,""))
                names=[x[0] for x in rows.description]
                if set(fields)!=set(names):
                    raise ValueError(f"Schema differs for {table}. Upgrade the snapshot before importing.")
                indexes=[names.index(k) for k in fields]
                count=0
                with target.cursor() as cur, cur.copy(sql.SQL("COPY {} ({}) FROM STDIN").format(name,cols)) as stream:
                    for record in rows:
                        if table in PROTECTED:
                            value=record[names.index(PROTECTED[table])]
                            if value:
                                unlock(bytes(value))
                        stream.write_row([record[i] for i in indexes])
                        count+=1
                actual=target.execute(sql.SQL("SELECT count(*) FROM {}").format(name)).fetchone()[0]
                if count!=actual:
                    raise ValueError("Row count mismatch in "+table)
                counts[table]=actual
            if commit:
                target.execute("""SELECT setval(pg_get_serial_sequence('application_events','id'),
                    COALESCE(MAX(id),1),COUNT(*)>0) FROM application_events""")
        return counts


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot",type=Path)
    parser.add_argument("--commit",action="store_true",help="Commit verified data. Default creates empty tables and rolls back the imported rows.")
    args=parser.parse_args()
    counts=migrate(args.snapshot,os.environ["SH_DATABASE"],args.commit)
    print("Committed" if args.commit else "Rehearsal only. Rows rolled back.",counts)
