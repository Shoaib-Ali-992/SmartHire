"""Isolated cutover tests with synthetic accounts, encrypted files and case history."""
import os
import unittest
from unittest.mock import patch
from contextlib import closing
from pathlib import Path
from db import connect
from migrate import migrate
from pgfixture import database
from test_connectors import Connectors
from storage import unlock


@unittest.skipUnless(os.getenv('SH_TEST_POSTGRES'),'Set SH_TEST_POSTGRES to an isolated test cluster')
class Migration(unittest.TestCase):
    def test_copy_and_replay_protection(self):
        dest = self.enterContext(database())
        trial = self.enterContext(database())
        fixture=Connectors()
        self.enterContext(patch.dict(os.environ,SH_TEST_POSTGRES=''))
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        _,aid=fixture.upload()
        original=Path(fixture.dbfile).read_bytes()
        self.assertGreater(migrate(fixture.dbfile, trial)["users"],1)
        with closing(connect(trial)) as c:
            self.assertIsNone(c.execute("SELECT id FROM users").fetchone())
        counts=migrate(fixture.dbfile,dest,True)
        self.assertEqual(counts["applications"],1)
        with closing(connect(dest)) as c:
            self.assertTrue(unlock(bytes(c.execute("SELECT resume FROM applications WHERE id=?",(aid,)).fetchone()["resume"])).startswith(b'PK'))
            self.assertIsNone(c.execute("SELECT * FROM login_sessions").fetchone())
            c.execute("INSERT INTO application_events(application_id,label,occurred) VALUES(?,?,?)",(aid,'Imported','2026-01-01'))
        with self.assertRaises(ValueError):
            migrate(fixture.dbfile,dest,True)
        self.assertEqual(Path(fixture.dbfile).read_bytes(),original)

    def test_railway_rehearsal_commit_and_restart(self):
        import psycopg
        from cutover import ensure_postgres
        from server import create_app
        from api_test import client_for
        dest=self.enterContext(database())
        other=self.enterContext(database())
        fixture=Connectors()
        self.enterContext(patch.dict(os.environ, SH_TEST_POSTGRES=''))
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        _,aid=fixture.upload()
        path=Path(fixture.dbfile)
        original=path.read_bytes()
        with self.assertRaises(ValueError):
            ensure_postgres(path.parent,dest)
        from cryptography.exceptions import InvalidTag
        import secrets
        with patch.dict(os.environ, SH_FILE_KEY=secrets.token_urlsafe(32)):
            with self.assertRaises(InvalidTag):
                ensure_postgres(path.parent,dest,True)
        with psycopg.connect(dest) as pg:
            self.assertIsNone(pg.execute("SELECT to_regclass('public.users')").fetchone()[0])
        ensure_postgres(path.parent,dest,True)
        self.assertEqual(path.read_bytes(),original)
        self.assertTrue(list(path.parent.glob("before-postgres-*.sqlite3")))
        with psycopg.connect(dest) as pg:
            archive=b"".join(unlock(r[0]) for r in pg.execute("SELECT data FROM smarthire_archive.original ORDER BY part"))
            self.assertIn(archive,[f.read_bytes() for f in path.parent.glob("before-postgres-*.sqlite3")])
            self.assertEqual(pg.execute("SELECT count(*) FROM login_sessions").fetchone()[0],0)
            pg.execute("UPDATE applications SET status='Shortlisted' WHERE id=%s",(aid,))
        ensure_postgres(path.parent,dest)
        ensure_postgres(path.parent,dest,True)
        with self.assertRaises(ValueError):
            ensure_postgres(path.parent,other,True)
        app=create_app(dict(TESTING=True,DATABASE=dest,SECRET_KEY="a"*40,SESSION_COOKIE_SECURE=False))
        for who in ('applicant','owner','other'):
            client=client_for(app)
            result=fixture.mutate(client,"/api/login",body=dict(email=who+'@example.test',password='example passphrase'))
            self.assertEqual(result.status_code,200)
            applications=client.get('/api/workspace').json['candidates']
            self.assertEqual(len(applications),0 if who=='other' else 1)
            if applications:
                self.assertEqual(applications[0]['status'],'Shortlisted')
                self.assertEqual(client.get('/api/applications/'+aid+'/resume').status_code,200)

    def test_earlier_release_preserves_rows_and_archives_retired_grants(self):
        from cutover import ensure_postgres, ADDITIVE
        import psycopg
        import sqlite3
        import tempfile
        from db import SCHEMA
        target=self.enterContext(database())
        self.enterContext(patch.dict(os.environ,SH_FILE_KEY=__import__('secrets').token_urlsafe(32)))
        folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        with closing(sqlite3.connect(folder/'smarthire.sqlite3')) as old:
            old.executescript(SCHEMA.split('CREATE TABLE IF NOT EXISTS review_jobs')[0])
            old.execute('ALTER TABLE applications ADD COLUMN insights TEXT')
            old.execute('ALTER TABLE applications ADD COLUMN resume_version INTEGER NOT NULL DEFAULT 1')
            old.execute("CREATE TABLE ai_clients(id TEXT PRIMARY KEY)")
            old.execute("INSERT INTO ai_clients VALUES('inactive')")
            old.execute("INSERT INTO users VALUES('u','Member','u@example.test','hash','applicant',0,1,'2026-01-02')")
            old.execute("INSERT INTO outbox(id,user_id,subject,body,next_attempt,sent_at) VALUES('s','u','sent',char(0),0,'2026-01-01')")
            old.execute("INSERT INTO outbox(id,user_id,subject,body,next_attempt) VALUES('p','u','queued','retain',1)")
            old.commit()
        ensure_postgres(folder,target,True)
        with psycopg.connect(target) as pg:
            self.assertEqual(pg.execute("SELECT id,body FROM outbox ORDER BY id").fetchall(),[("p","retain"),("s","")])
            self.assertEqual(pg.execute("SELECT name FROM users").fetchone(),('Member',))
            self.assertEqual(pg.execute("SELECT count(*) FROM hiring_requests").fetchone(),(0,))
            self.assertIsNone(pg.execute("SELECT to_regclass('public.ai_clients')").fetchone()[0])
            self.assertIn(b'inactive',unlock(pg.execute("SELECT data FROM smarthire_archive.original LIMIT 1").fetchone()[0]))
