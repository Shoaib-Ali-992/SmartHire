"""Exercise only a disposable pilot database, never a live Codespace."""

import contextlib
import io
import os
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch

from werkzeug.security import check_password_hash

import ai_records
from db import connect, initialize
from first_setup import create_first_admin, unused
from pilot import host, setup_terminal


class PilotSetup(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "pilot.sqlite3"
        (self.path.parent / "settings.json").write_text("{}")
        initialize(str(self.path))
        self.conn = connect(str(self.path))
        self.addCleanup(self.conn.close)
        self.secret = secrets.token_urlsafe(25)
        self.email = "operator@example.test"

    def test_one_time_and_validation(self):
        self.assertTrue(unused(self.conn))
        for email, password, confirm in [
            ("bad", self.secret, self.secret),
            (self.email, "short", "short"),
            (self.email, self.secret, self.secret + "a"),
        ]:
            with self.assertRaises(ValueError):
                create_first_admin(self.conn, email, password, confirm, chatgpt=True)
        self.assertTrue(unused(self.conn))
        args = self.conn, self.email, self.secret, self.secret
        self.assertTrue(create_first_admin(*args, chatgpt=False))
        self.assertFalse(create_first_admin(*args, chatgpt=True))
        self.assertFalse(ai_records.enabled(self.conn, "chatgpt"))
        self.assertFalse(ai_records.setting(self.conn, "queue"))
        self.assertFalse(unused(self.conn))

    def test_private_setup(self):
        with patch.dict(os.environ, CODESPACES="true", CODESPACE_NAME="example"):
            hostname = host()
        capture = io.StringIO()
        with (
            contextlib.redirect_stdout(capture),
            patch("sys.stdin.isatty", return_value=True),
            patch("sys.stdout.isatty", return_value=True),
            patch("sys.stderr.isatty", return_value=True),
            patch("builtins.input", return_value=self.email.upper()) as email,
            patch("getpass.getpass", side_effect=[self.secret, self.secret]),
        ):
            setup_terminal(self.path, hostname)
            with self.assertRaisesRegex(SystemExit, "Already configured"):
                setup_terminal(self.path, hostname)
            email.assert_called_once()
        self.assertNotIn(self.secret, capture.getvalue())
        self.assertIn("https://example-3000.app.github.dev/mcp", capture.getvalue())
        row = self.conn.execute("SELECT * FROM users JOIN members ON users.id=members.user_id").fetchone()
        self.assertEqual(row["email"], self.email)
        self.assertTrue(row["administrator"])
        self.assertTrue(check_password_hash(row["password_hash"], self.secret))
        self.assertTrue(ai_records.enabled(self.conn, "chatgpt"))
        self.assertEqual(ai_records.setting(self.conn, "queue"), "1")
        for feature in ("private", "application", "interview"):
            self.assertEqual(ai_records.setting(self.conn, "route." + feature), "chatgpt")
        self.assertFalse(ai_records.enabled(self.conn, "openai"))

    def test_refuse_redirected_input(self):
        with patch("sys.stdin.isatty", return_value=False):
            with self.assertRaisesRegex(SystemExit, "interactive"):
                setup_terminal(self.path, "example.test")
        self.assertTrue(unused(self.conn))
