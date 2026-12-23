"""Production registration, isolated mail transport, and referral accounting."""
from api_test import client_for, cli_for
import os
import re
import unittest
from unittest.mock import patch

import test_connectors as fixtures
import account_access as access
import signup
import worker
from db import connect

PASSWORD = "Synthetic test password"


class Signup(unittest.TestCase):
    def setUp(self):
        self.f = f = fixtures.Connectors()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.app.config.update(SIGNUP_OTP=True, RECOVERY_MAIL=True)
        self.client = client_for(f.app)
        self.db = connect(f.dbfile)
        self.addCleanup(self.db.close)
        self.seed = access.recovery_seed(f.app.secret_key)

    def send(self, path="", client=None, **body):
        return self.f.mutate(client or self.client, "/api/register"+path, body=body)

    def start(self, email="new@example.test", role="applicant", invite=""):
        return self.send(email=email, role=role, invite=invite, name="Test User", password=PASSWORD)

    def inbox(self):
        mail = []
        with patch.dict(os.environ, SH_RECOVERY_SEED=self.seed):
            self.assertTrue(signup.mail_one(self.db, mail.append))
            self.assertFalse(signup.mail_one(self.db, mail.append))
        self.assertEqual(len(mail), 1)
        return re.search(r"\b[0-9]{6}\b",mail[0]["body"]).group()

    def wallet(self, owner=None):
        return (owner or self.f.recruiter).get("/api/hub").json["referral"]

    def test_both_roles_create_once_and_only_on_verification(self):
        for role,owner in (("applicant",self.f.recruiter),("recruiter",self.f.applicant)):
            self.client = client_for(self.f.app)
            email = role+"-new@example.test"
            r = self.start(email,role,self.wallet(owner)["code"].lower())
            self.assertEqual(r.status_code,202)
            self.assertEqual(r.json["pendingSignup"]["role"],role)
            self.assertNotIn(PASSWORD,r.get_data(as_text=True))
            self.assertIsNone(self.db.execute("SELECT id FROM users WHERE email=?",(email,)).fetchone())
            self.assertEqual(self.client.get("/api/workspace").status_code,401)
            self.assertEqual(self.wallet(owner)["balance"],0)
            self.assertEqual(self.wallet(owner)["pending"],1)
            self.assertEqual(self.f.mutate(self.client,"/api/login",body=dict(email=email,password=PASSWORD)).status_code,401)
            otp = self.inbox()
            self.assertEqual(self.send("/verify", client_for(self.f.app),code=otp).status_code,400)
            accepted = self.send("/verify",code=otp,role="admin",email="other@example.test")
            self.assertEqual(accepted.status_code,201)
            self.assertEqual(accepted.json["user"],dict(role=role,email=email,verified=True,name="Test User"))
            self.assertIsNone(accepted.json["pendingSignup"])
            self.assertEqual(self.client.get("/api/workspace").status_code,200)
            self.assertEqual(self.send("/verify",code=otp).status_code,409)
            self.assertEqual(self.wallet(owner)["balance"],5)
            self.assertEqual(self.wallet(owner)["pending"],0)
            self.assertEqual(self.f.mutate(self.client,"/api/logout",body={}).status_code,200)
            self.assertEqual(self.send("/verify",code=otp).status_code,400)
            self.assertEqual(self.f.mutate(self.client,"/api/login",body=dict(email=email,password=PASSWORD)).status_code,200)
            self.assertEqual(self.wallet(owner)["balance"],5)

    def test_expired_locked_and_replaced_codes(self):
        self.start(invite=self.wallet()["code"])
        old = self.inbox()
        self.assertEqual(self.send("/resend").status_code,429)
        self.db.execute("DELETE FROM rate_limits")
        self.db.execute("UPDATE pending_signups SET issued=issued-61")
        self.assertEqual(self.send("/resend").status_code,202)
        pin = self.inbox()
        wrong = old if old!=pin else str((int(pin)+1)%1000000).zfill(6)
        for _ in range(5):
            self.assertEqual(self.send("/verify",code=wrong).status_code,400)
        self.assertEqual(self.send("/verify",code=pin).status_code,400)
        self.assertTrue(self.client.get("/api/session").json["pendingSignup"]["locked"])
        self.assertEqual(self.wallet()["pending"],0)
        self.start("another@example.test")
        pin = self.inbox()
        self.db.execute("UPDATE pending_signups SET expires=0")
        self.assertEqual(self.send("/verify",code=pin).status_code,400)
        self.assertEqual(self.send("/resend").status_code,409)
        self.assertEqual(self.wallet()["balance"],0)

    def test_address_alias_repeat_and_cap(self):
        referral = self.wallet()["code"]
        self.assertEqual(self.start("owner+test@example.test",invite=referral).status_code,400)
        self.assertEqual(self.start(invite="INVALID").status_code,400)
        with patch.object(access,"MONTHLY_MAX",2):
            for email,amount in (("new",5),("new+again",5),("second",10),("third",10)):
                self.client = client_for(self.f.app)
                self.assertEqual(self.start(email+"@example.test",invite=referral).status_code,202)
                self.assertEqual(self.send("/verify",code=self.inbox()).status_code,201)
                self.assertEqual(self.wallet()["balance"],amount)
                self.assertEqual(self.wallet()["earned"],amount)

    def test_outage_cancel_and_no_invite(self):
        self.f.app.config.update(RECOVERY_MAIL=False)
        self.assertEqual(self.start().status_code,503)
        self.f.app.config.update(RECOVERY_MAIL=True)
        self.assertEqual(self.start(invite=self.wallet()["code"]).status_code,202)
        otp = self.inbox()
        self.assertEqual(self.send("/cancel").status_code,200)
        self.assertEqual(self.wallet()["pending"],0)
        self.assertEqual(self.send("/verify",code=otp).status_code,400)
        self.assertEqual(self.start("company@example.test","recruiter").status_code,202)
        self.assertEqual(self.send("/verify",code=self.inbox()).status_code,201)
        self.assertEqual(self.wallet()["balance"],0)
        self.assertEqual(self.wallet(self.client)["balance"],0)

    def test_signup_brevo_and_redeem(self):
        owner = self.f.recruiter
        self.start(invite=self.wallet()["code"])
        with patch.dict(os.environ, SH_RECOVERY_SEED=self.seed, BREVO_API_KEY="synthetic",
                        SMTP_FROM="mail@example.test"), patch("requests.Session.post") as post:
            post.return_value.status_code = 201
            self.assertTrue(signup.mail_one(self.db,worker.dispatch_mail))
            msg = post.call_args.kwargs["json"]
            self.assertEqual(msg["to"],[dict(email="new@example.test")])
            self.assertNotIn("password",msg["subject"].lower())
            otp = re.search(r"[0-9]{6}",msg["textContent"]).group()
        self.assertEqual(self.send("/verify",code=otp).status_code,201)
        self.assertEqual(self.wallet()["balance"],5)
        with patch.dict(os.environ,SH_PERSONAL_AI="1"),patch("personal_ai.generate",return_value="ok"):
            def settings(**body):
                return self.f.mutate(owner,"/api/personal-ai",body=body)
            cfg = settings(action="connect",provider="openai",key="test-reward-credits",
                           model="test-model",dayLimit=1)
            rev = cfg.json["active"]["revision"]
            def run():
                return self.f.mutate(owner,"/api/personal-ai/test",body=dict(revision=rev,consent=True))
            self.assertEqual(run().status_code,200)
            self.assertEqual(run().status_code,429)
            self.assertEqual(settings(action="redeem",revision=rev,confirm=True).json["usage"]["cap"],2)
            self.assertEqual(settings(action="redeem",revision=rev,confirm=True).status_code,409)
            self.assertEqual(run().status_code,200)
            self.assertEqual(run().status_code,429)
            self.assertEqual(self.wallet()["balance"],4)
            self.assertEqual(self.wallet()["earned"],5)

    def test_dispatch_failure_retries_without_plaintext_code(self):
        self.start()
        with patch.dict(os.environ,SH_RECOVERY_SEED=self.seed):
            def fail(mail):
                raise OSError()
            with self.assertLogs("signup",level="WARNING"):
                self.assertTrue(signup.mail_one(self.db,fail))
            self.assertFalse(signup.mail_one(self.db,fail))
            self.db.execute("UPDATE pending_signups SET next_attempt=0")
            row = self.db.execute("SELECT * FROM pending_signups").fetchone()
            self.assertNotEqual(row["password_hash"],PASSWORD)
            self.assertEqual(row["sent"],0)
            self.assertEqual(self.inbox(),signup.code(self.seed,row["challenge"]))


    def test_welcome_is_atomic_role_specific_and_queued_once(self):
        for role in ("applicant","recruiter"):
            self.client = client_for(self.f.app)
            address = role+"-mail@example.test"
            self.start(address,role)
            pin = self.inbox()
            wrong = "111111" if pin!="111111" else "222222"
            self.assertEqual(self.send("/verify",code=wrong).status_code,400)
            def count():
                return self.db.execute("""SELECT count(*) AS n FROM outbox o JOIN users u ON o.user_id=u.id
                    WHERE substr(o.id,1,8)='welcome:' AND u.email=?""",(address,)).fetchone()["n"]
            self.assertEqual(count(),0)
            self.assertEqual(self.send("/verify",code=pin).status_code,201)
            self.assertEqual(self.send("/verify",code=pin).status_code,409)
            self.assertEqual(count(),1)
            with patch.dict(os.environ, BREVO_API_KEY="synthetic",SMTP_FROM="mail@example.test",
                            SH_PUBLIC_URL="https://smart.example.test"),patch("requests.Session.post") as post:
                post.return_value.status_code=201
                self.assertTrue(worker.mail_one(self.db))
                payload = post.call_args.kwargs["json"]
                self.assertIn(role,payload["textContent"])
                self.assertIn("https://smart.example.test/signin",payload["htmlContent"])
                self.assertEqual(payload["to"],[{"email":address}])
                self.assertNotIn(pin,payload["htmlContent"])
                self.assertFalse(worker.mail_one(self.db))

    def test_brevo_receipt_is_private_and_bound_to_current_code(self):
        import account_mail
        self.start()
        def status(client):
            return client.get("/api/register/status").json["pendingSignup"]
        self.assertIsNone(status(client_for(self.f.app)))
        self.assertEqual(status(self.client)["delivery"],"queued")
        with patch.dict(os.environ,SH_RECOVERY_SEED=self.seed,BREVO_API_KEY="synthetic"), \
                patch("requests.Session.get") as get:
            self.assertTrue(signup.mail_one(self.db,lambda mail:"<test-id>"))
            self.assertEqual(status(self.client)["delivery"],"accepted")
            get.return_value.status_code=200
            for event_id,expected in (("<other>","accepted"),("<test-id>","delivered")):
                get.return_value.json.return_value={"events":[dict(messageId=event_id,event="delivered")]}
                self.db.execute("UPDATE signup_receipts SET due=0")
                self.assertTrue(account_mail.check_one(self.db))
                self.assertEqual(status(self.client)["delivery"],expected)
                self.assertNotIn("<test-id>",str(status(self.client)))
            self.assertFalse(account_mail.check_one(self.db))
            self.db.execute("DELETE FROM rate_limits")
            self.db.execute("UPDATE pending_signups SET issued=issued-61")
            self.assertEqual(self.send("/resend").status_code,202)
            self.assertEqual(status(self.client)["delivery"],"queued")
            self.assertTrue(signup.mail_one(self.db,lambda mail:"<new>"))
            self.db.execute("UPDATE signup_receipts SET due=0")
            get.return_value.json.return_value={"events":[dict(messageId="<new>",event="hardBounce")]}
            self.assertTrue(account_mail.check_one(self.db))
            self.assertEqual(status(self.client)["delivery"],"failed")
            self.assertEqual(self.send("/cancel").status_code,200)
            self.assertIsNone(self.db.execute("SELECT * FROM signup_receipts").fetchone())

    def test_reset_sends_security_notice_without_credentials(self):
        email="applicant@example.test"
        self.f.mutate(self.client,"/api/password/request",body=dict(email=email))
        with patch.dict(os.environ,SH_RECOVERY_SEED=self.seed),patch("worker.dispatch_mail") as dispatch:
            self.assertTrue(worker.mail_one(self.db))
            pin = re.search(r"[0-9]{6}",dispatch.call_args.args[0]["body"]).group()
            verified = self.f.mutate(self.client,"/api/password/verify",body=dict(email=email,code=pin))
            self.assertEqual(verified.status_code,200)
            result = self.f.mutate(self.client,"/api/password/reset",body=dict(resetTicket=verified.json["resetTicket"],password=PASSWORD))
            self.assertEqual(result.status_code,200)
            self.assertTrue(worker.mail_one(self.db))
            message=dispatch.call_args.args[0]
            self.assertTrue(message["id"].startswith("changed:"))
            self.assertNotIn(pin,message["body"])
            self.assertNotIn(PASSWORD,message["body"])


    def test_close_other_sessions_preserves_current_and_other_accounts(self):
        second = client_for(self.f.app)
        url = "/api/account/sign-out-others"
        payload = dict(email="applicant@example.test", password="example passphrase")
        self.assertEqual(self.f.mutate(second,"/api/login",body=payload).status_code,200)
        self.assertEqual(self.f.applicant.get("/api/hub").json["profile"]["sessions"],2)
        self.assertEqual(self.f.mutate(self.f.applicant,url,body={}).status_code,400)
        self.assertEqual(self.f.mutate(self.f.applicant,url,body=dict(confirm=True)).status_code,200)
        self.assertEqual(second.get("/api/hub").status_code,401)
        self.assertEqual(self.f.recruiter.get("/api/hub").status_code,200)
        self.assertEqual(self.f.applicant.get("/api/hub").json["profile"]["sessions"],1)
