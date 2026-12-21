"""Validate the isolated host settings using synthetic keys only."""

import secrets
import unittest
from unittest.mock import patch

from railway_start import configured, prepare_volume


class Railway(unittest.TestCase):
    def setUp(self):
        self.env = {
            k: secrets.token_urlsafe(32)
            for k in ("SH_SECRET_KEY", "SH_FILE_KEY", "SH_SETUP_CODE", "SH_RECRUITER_INVITE")
        }
        self.env.update(
            RAILWAY_PUBLIC_DOMAIN="smart-hire-example.up.railway.app",
            RAILWAY_VOLUME_MOUNT_PATH="/data", PORT="8080", SH_EXTERNAL_AI="1",
            OPENAI_API_KEY="ignored", SH_DEMO_ENABLED="1", SH_AI_DAILY_LIMIT="100",
        )

    def test_cost_and_origin(self):
        settings = configured(self.env)
        self.assertEqual(settings["SH_PUBLIC_URL"], "https://smart-hire-example.up.railway.app")
        self.assertEqual(settings["PORT"], "8080")
        self.assertEqual(settings["SH_EXTERNAL_AI"], "0")
        self.assertEqual(settings["SH_LOCAL_AI"], "0")
        self.assertEqual(settings["SH_AI_DAILY_LIMIT"], "0")
        self.assertEqual(settings["SH_DEMO_ENABLED"], "0")
        self.assertNotIn("OPENAI_API_KEY", settings)
        self.assertIn("healthcheck.railway.app", settings["SH_TRUSTED_HOSTS"].split(","))

    def test_optional_invite_and_recovery_transport(self):
        del self.env["SH_RECRUITER_INVITE"]
        settings=configured({**self.env,"BREVO_API_KEY":"fictional","SMTP_FROM":"sender@example.test"})
        self.assertNotIn("SH_RECRUITER_INVITE",settings)
        self.assertEqual(settings["SMTP_FROM"],"sender@example.test")
        self.assertEqual(settings["BREVO_API_KEY"],"fictional")
        self.assertNotIn("SMTP_HOST",settings)

    def test_no_untrusted_fallback(self):
        for override in [
            {"RAILWAY_PUBLIC_DOMAIN": ""},
            {"RAILWAY_PUBLIC_DOMAIN": "smart.up.railway.app.example.test"},
            {"RAILWAY_VOLUME_MOUNT_PATH": "/tmp"},
            {"SH_SETUP_CODE": ""},
            {"SH_FILE_KEY": self.env["SH_SECRET_KEY"]},
            {"PORT": "443"},
        ]:
            with self.assertRaises(SystemExit):
                configured({**self.env, **override})
        with patch("pathlib.Path.is_mount", return_value=False), patch(
            "pathlib.Path.read_text", return_value=""
        ):
            with self.assertRaisesRegex(SystemExit, "No volume"):
                prepare_volume()
