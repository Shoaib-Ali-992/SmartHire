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
        self.addCleanup(fixture.doCleanups)
        self.enterContext(patch.dict(os.environ,SH_TEST_POSTGRES=''))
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
