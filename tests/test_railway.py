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
            RAILWAY_VOLUME_MOUNT_PATH="/data", SH_DATABASE="postgresql://db.test/smarthire", PORT="8080", SH_EXTERNAL_AI="1",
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
        self.assertEqual(settings["SH_RESUME_RETENTION_DAYS"], "0")
        self.assertNotIn("OPENAI_API_KEY", settings)
        self.assertIn("healthcheck.railway.app", settings["SH_TRUSTED_HOSTS"].split(","))

    def test_optional_invite_and_recovery_transport(self):
        del self.env["SH_RECRUITER_INVITE"]
        settings=configured({**self.env,"BREVO_API_KEY":"fictional","SMTP_FROM":"sender@example.test"})
        self.assertNotIn("SH_RECRUITER_INVITE",settings)
        self.assertEqual(settings["SMTP_FROM"],"sender@example.test")
        self.assertEqual(settings["BREVO_API_KEY"],"fictional")
        self.assertNotIn("SMTP_HOST",settings)

    def test_single_sender_and_secret_isolation(self):
        import io
        import os
        import hosted
        from contextlib import redirect_stdout
        key = "xkeysib-" + secrets.token_hex(19)
        sender = dict(active=True, email="fictional@example.test")
        output = io.StringIO()
        with patch("requests.Session.get") as get, redirect_stdout(output):
            get.return_value.status_code=200
            get.return_value.json.return_value={"senders":[sender,dict(active=False,email="old@example.test")]}
            settings=configured({**self.env,"barvo":key})
            self.assertEqual(settings["SMTP_FROM"],sender["email"])
            self.assertFalse(get.call_args.kwargs["allow_redirects"])
            self.assertEqual(get.call_args.args[0],"https://api.brevo.com/v3/senders")
            self.assertNotIn("barvo",settings)
            for items in ([], [sender,dict(active=True,email="different@example.test")]):
                get.return_value.json.return_value={"senders":items}
                self.assertNotIn("BREVO_API_KEY", configured({**self.env,"barvo":key}))
            get.return_value.status_code=401
            self.assertNotIn("BREVO_API_KEY",configured({**self.env,"barvo":key}))
        self.assertNotIn(key,output.getvalue())
        self.assertNotIn(sender["email"],output.getvalue())
        with patch.dict(os.environ,settings,clear=True), patch("signal.signal"), patch("subprocess.Popen") as proc:
            proc.return_value.poll.return_value=0
            with self.assertRaises(SystemExit):
                hosted.supervise()
            web, worker = [call.kwargs["env"] for call in proc.call_args_list]
            self.assertNotIn(key,web.values())
            self.assertEqual(web["SH_RECOVERY_MAIL"],"1")
            self.assertEqual(worker["BREVO_API_KEY"],key)
            self.assertNotIn("SH_SECRET_KEY",worker)

    def test_mail_errors_do_not_log_response_details(self):
        import io
        from contextlib import redirect_stdout
        from railway_start import verified_sender
        key = secrets.token_hex(36)
        with patch("requests.Session.get") as get:
            get.return_value.status_code=401
            for message, label in [
                ("Access from an unrecognised IP address", "IP authorization required"),
                ("Key not found","key rejected"),
                ("Insufficient permissions","sender permission required"),
                ("Unclassified","authentication failed")
            ]:
                get.return_value.json.return_value={"message":message+" "+key}
                output=io.StringIO()
                with redirect_stdout(output):
                    self.assertFalse(verified_sender(key))
                self.assertIn(label,output.getvalue())
                self.assertNotIn(key,output.getvalue())

    def test_ip_approval_recheck_without_redeploy(self):
        import os
        import tempfile
        import worker
        import account_access
        from railway_start import mail_problem
        with patch("requests.Session.get") as get, tempfile.TemporaryDirectory() as folder:
            get.return_value.status_code=401
            get.return_value.json.return_value={"message":"Unrecognised IP address 1.1.1.1"}
            self.assertEqual(mail_problem(get.return_value),"IP authorization required for 1.1.1.1")
            settings=configured({**self.env,"BREVO_API_KEY":"fictional"})
            self.assertEqual(settings["SH_MAIL_PENDING"],"1")
            flag=os.path.join(folder,"ready")
            config={"MAIL_ENABLED":False}
            with patch.dict(os.environ,settings,SH_MAIL_READY=flag):
                self.assertFalse(account_access.email_ready(config))
                self.assertFalse(worker.recheck_mail())
                with open(flag+".probe","w") as probe:
                    probe.write("check")
                get.return_value.status_code=200
                get.return_value.json.return_value={"senders":[dict(active=True,email="sender@example.test")]}
                self.assertTrue(worker.recheck_mail())
                self.assertTrue(account_access.email_ready(config))
                self.assertEqual(os.environ["SMTP_FROM"],"sender@example.test")
                self.assertFalse(worker.recheck_mail())

    def test_no_untrusted_fallback(self):
        for override in [
            {"SH_DATABASE": ""},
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
