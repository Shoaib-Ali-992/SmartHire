"""One-time Railway migration. Run only before starting the HTTP listener and worker."""
from collections import Counter
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import struct
from uuid import uuid4

import psycopg
from psycopg import sql
from db import postgres_schema
from migrate import TABLES
from storage import protect, unlock, file_key

# These remain in the encrypted archive. Never reactivate credentials or replay model requests.
ARCHIVE_ONLY = frozenset("""login_sessions account_tokens pending_signups signup_receipts
recovery_codes session_codes personal_ai api_limits referral_boosts review_jobs worker_health""".split())
# Tables added after the first API release may be absent on the earlier schema.
ADDITIVE = frozenset("""review_jobs api_meter api_limits review_history worker_health workspace_provider
workspace_meter review_reports review_steps hiring_requests pending_signups signup_receipts recovery_codes
referral_accounts referral_signups referral_awards referral_boosts""".split())
# These v1 access grants are preserved only inside the encrypted backup.
RETIRED = frozenset("ai_replays ai_grants ai_clients ai_assertions ai_tasks".split())
CHUNK = 512 * 1024


def require(condition, message):
    if not condition:
        print("SmartHire migration check failed:", message, flush=True)
        raise ValueError(message)


def read_only(path):
    return sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro", uri=True, timeout=12)


def snapshot(source):
    require(source.is_file() and not source.is_symlink(), "source file unavailable")
    dest = source.parent / ("before-postgres-"+uuid4().hex+".sqlite3")
    with closing(read_only(source)) as old:
        old.execute("BEGIN")
        require(old.execute("PRAGMA quick_check").fetchone()==("ok",), "source integrity")
        with dest.open("xb"):
            dest.chmod(0o600)
        with closing(sqlite3.connect(dest)) as backup:
            old.backup(backup)
            backup.execute("PRAGMA journal_mode=DELETE")
            require(backup.execute("PRAGMA integrity_check").fetchone()==("ok",), "backup integrity")
            require(not backup.execute("PRAGMA foreign_key_check").fetchone(), "source reference integrity")
            require(backup.execute("SELECT count(*) FROM users").fetchone()[0]>0, "unexpected empty source")
    with dest.open("rb") as f:
        os.fsync(f.fileno())
    print("SmartHire migration: SQLite backup verified",dest.name,flush=True)
    return dest


def fingerprint(row):
    h=hashlib.sha256()
    for value in row:
        if isinstance(value,bytes):
            kind, data=b"b",value
        elif isinstance(value,float):
            kind, data=b"f",struct.pack(">d",value)
        else:
            kind, data=b"j",json.dumps(value,ensure_ascii=False).encode()
        h.update(kind+len(data).to_bytes(8,"big"))
        h.update(data)
    return h.digest()


def transfer(source, pg, copy):
    tables={r[0] for r in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing=set(TABLES)-tables
    require(missing<=ADDITIVE, "missing required tables "+",".join(sorted(missing-ADDITIVE)))
    if missing and copy:
        print("SmartHire migration: initializing newer tables",",".join(sorted(missing)),flush=True)
    require(not {t for t in tables-set(TABLES)-RETIRED if not t.startswith("sqlite_")}, "unknown source tables")
    stats={}
    for table in TABLES:
        if table in ARCHIVE_ONLY:
            continue
        if table in missing:
            q=sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table))
            require(pg.execute(q).fetchone()==(0,), "nonempty new table "+table)
            stats[table]=0
            continue
        cols=[r[0] for r in pg.execute("""SELECT column_name FROM information_schema.columns
            WHERE table_schema=current_schema() AND table_name=%s ORDER BY ordinal_position""",(table,))]
        names={r[1] for r in source.execute(f'PRAGMA table_info("{table}")')}
        require(set(cols)==names, "column mismatch "+table)
        selected=sql.SQL(",").join(map(sql.Identifier,cols))
        ref=sql.Identifier(table)
        stmt=sql.SQL("SELECT {} FROM {}").format(selected,ref)
        # v1 clears a delivered message with char(0). PostgreSQL uses an empty
        # string for exactly this marker (see storage.Postgres.execute). The
        # original bytes remain unchanged in both recovery copies.
        source_stmt=stmt.as_string(pg)
        if table=="outbox":
            source_stmt=source_stmt.replace('"body"', """CASE WHEN sent_at IS NOT NULL
                AND body=char(0) THEN '' ELSE body END AS body""")
        rows=source.execute(source_stmt)
        expected=Counter()
        if copy:
            with pg.cursor() as c, c.copy(sql.SQL("COPY {} ({}) FROM STDIN").format(ref,selected)) as stream:
                for row in rows:
                    for value in row:
                        if isinstance(value,bytes) and value:
                            unlock(value)
                    stream.write_row(row)
                    expected[fingerprint(row)]+=1
        else:
            expected.update(map(fingerprint,rows))
        with pg.cursor(name="verify_rows") as check:
            check.itersize=4
            check.execute(stmt)
            actual=Counter(map(fingerprint,check))
        require(actual==expected, "row content mismatch "+table)
        stats[table]=sum(actual.values())
    return stats


def archive(path, pg):
    pg.execute("CREATE SCHEMA smarthire_archive")
    pg.execute("CREATE TABLE smarthire_archive.original(part INTEGER PRIMARY KEY, data BYTEA NOT NULL)")
    pg.execute("""CREATE TABLE smarthire_archive.receipt(id TEXT PRIMARY KEY, digest TEXT NOT NULL,
        counts JSONB NOT NULL, created TIMESTAMPTZ DEFAULT now())""")
    h=hashlib.sha256()
    with path.open("rb") as f:
        for part,data in enumerate(iter(lambda: f.read(CHUNK), b"")):
            h.update(data)
            pg.execute("INSERT INTO smarthire_archive.original VALUES(%s,%s)",(part,protect(data)))
    return h.hexdigest()


def verify_archive(pg,digest):
    h=hashlib.sha256()
    with pg.cursor(name="verify_archive") as reader:
        reader.itersize=2
        reader.execute("SELECT data FROM smarthire_archive.original ORDER BY part")
        for row in reader:
            h.update(unlock(row[0]))
    require(h.hexdigest()==digest,"archive checksum")


def restore_snapshot(path, pg):
    with closing(read_only(path)) as source:
        with pg.transaction(force_rollback=True):
            postgres_schema(pg)
            trial=transfer(source,pg,True)
        print("SmartHire migration: rehearsal verified and rolled back",flush=True)
        postgres_schema(pg)
        stats=transfer(source,pg,True)
        require(stats==trial,"rehearsal mismatch")
        pg.execute("""SELECT setval(pg_get_serial_sequence('application_events','id'),
                    COALESCE(MAX(id),1),COUNT(*)>0) FROM application_events""")
        digest=archive(path,pg)
        verify_archive(pg,digest)
        pg.execute("INSERT INTO smarthire_archive.receipt(id,digest,counts) VALUES('v1',%s,%s)",
                   (digest, json.dumps(stats)))
    return stats,digest


def ensure_postgres(folder, url, allow_import=False):
    source=folder/"smarthire.sqlite3"
    marker=folder/"postgres-v2.receipt"
    if not source.exists() and not marker.exists() and not allow_import:
        return
    require(file_key() is not None, "missing encryption key")
    with psycopg.connect(url,connect_timeout=12) as pg:
        pg.execute("SELECT pg_advisory_xact_lock(725881)")
        if pg.execute("SELECT to_regclass('smarthire_archive.receipt')").fetchone()[0]:
            digest=pg.execute("SELECT digest FROM smarthire_archive.receipt WHERE id='v1'").fetchone()[0]
            require(pg.execute("SELECT to_regclass('public.users')").fetchone()[0], "missing live tables")
            first=pg.execute("SELECT data FROM smarthire_archive.original WHERE part=0").fetchone()
            require(first and unlock(first[0]).startswith(b"SQLite format 3"), "archive key")
            if marker.exists():
                require(marker.read_text().strip()==digest, "wrong database")
                print("SmartHire migration: previous cutover confirmed, no replay",flush=True)
                return
            # Recovery if interrupted between database commit and volume receipt.
            require(source.exists() and allow_import,"missing receipt")
            with closing(read_only(source)) as old:
                stats=transfer(old,pg,False)
        else:
            require(allow_import and not marker.exists(),"missing authorization or wrong target")
            require(not pg.execute("SELECT 1 FROM pg_tables WHERE schemaname=current_schema() LIMIT 1").fetchone(),
                    "destination already in use")
            path=snapshot(source)
            stats,digest=restore_snapshot(path,pg)
    # Read after commit, still before any worker or incoming application request.
    with psycopg.connect(url,connect_timeout=12) as pg, closing(read_only(source)) as old:
        verify_archive(pg,digest)
        require(stats==transfer(old,pg,False),"post-commit comparison")
    temp=folder/("verified-"+uuid4().hex)
    temp.write_text(digest+"\n")
    os.replace(temp,marker)
    print("SmartHire migration: committed and verified",len(stats),"tables",sum(stats.values()),"rows",
          {k:stats[k] for k in ("users","applications","jobs","private_resumes","private_reviews",
                                  "ai_results","referral_accounts","history","meetings")},flush=True)
