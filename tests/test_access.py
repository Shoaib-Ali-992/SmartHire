"""Fictional inbox, accounts and provider. No external delivery."""
from api_test import client_for, cli_for
import os
import re
import unittest
from unittest.mock import patch
import test_connectors as fixtures
import account_access as access
import worker
from db import connect

EMAIL="applicant@example.test"
PASSWORD="completely new passphrase"


class Access(unittest.TestCase):
    def setUp(self):
        self.f=f=fixtures.Connectors()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.app.config["RECOVERY_MAIL"]=True
        self.c=client_for(f.app)
        self.db=connect(f.dbfile)
        self.addCleanup(self.db.close)
        self.send=lambda client,path,**kw:f.mutate(client,"/api/"+path,body=kw)

    def issue(self,email=EMAIL):
        r=self.send(self.c,"password/request",email=email)
        self.assertEqual(r.json,dict(ok=True))
        row=self.db.execute("SELECT * FROM recovery_codes JOIN users ON user_id=id WHERE email=?",(email,)).fetchone()
        return access.pin(access.recovery_seed(self.f.app.secret_key),row["challenge"])

    def reset(self,code,email=EMAIL):
        verified=self.send(self.c,"password/verify",email=email,code=code)
        if verified.status_code!=200:
            return verified
        return self.send(self.c,"password/reset",resetTicket=verified.json["resetTicket"],password=PASSWORD)

    def test_verification_is_required_and_bound_to_browser(self):
        code=self.issue()
        self.assertEqual(self.send(self.c,"password/reset",email=EMAIL,code=code,password=PASSWORD).status_code,400)
        verified=self.send(self.c,"password/verify",email=EMAIL,code=code)
        self.assertEqual(verified.status_code,200)
        ticket=verified.json["resetTicket"]
        self.assertEqual(self.send(self.c,"password/verify",email=EMAIL,code=code).status_code,400)
        self.assertEqual(self.f.applicant.get("/api/workspace").status_code,200)
        def save(client,pw=PASSWORD):
            return self.send(client,"password/reset",resetTicket=ticket,password=pw)
        self.assertEqual(save(client_for(self.f.app)).status_code,410)
        self.assertEqual(save(self.c,"short").status_code,400)
        self.assertEqual(save(self.c).status_code,200)
        self.assertEqual(save(self.c).status_code,410)
        self.assertEqual(self.f.applicant.get("/api/workspace").status_code,401)

    def test_verification_expires_and_is_invalidated_by_resend(self):
        def verify():
            return self.send(self.c,"password/verify",email=EMAIL,code=self.issue()).json["resetTicket"]
        ticket=verify()
        self.db.execute("DELETE FROM rate_limits")
        replacement=verify()
        self.assertEqual(self.send(self.c,"password/reset",resetTicket=ticket,password=PASSWORD).status_code,410)
        self.db.execute("UPDATE recovery_codes SET expires=0")
        self.assertEqual(self.send(self.c,"password/reset",resetTicket=replacement,password=PASSWORD).status_code,410)

    def test_reset_dispatch_sessions_and_replay(self):
        self.assertEqual(self.send(self.c,"password/request",email="unknown@example.test").json,dict(ok=True))
        otp=self.issue()
        self.assertEqual(self.send(self.c,"password/request",email=EMAIL).status_code,429)
        with patch.dict(os.environ,SH_RECOVERY_SEED=access.recovery_seed(self.f.app.secret_key),BREVO_API_KEY="synthetic",SMTP_FROM="test@example.test"), \
                patch("requests.Session.post") as post:
            post.return_value.status_code=201
            self.assertTrue(worker.mail_one(self.db))
            msg=post.call_args.kwargs["json"]
            self.assertIn(otp,msg["textContent"])
            self.assertEqual(msg["to"],[dict(email=EMAIL)])
            self.assertNotIn("synthetic",str(msg))
        self.assertEqual(self.reset(otp,'other@example.test').status_code,400)
        self.assertEqual(self.reset(otp).status_code,200)
        self.assertEqual(self.f.applicant.get("/api/workspace").status_code,401)
        self.assertEqual(self.reset(otp).status_code,400)
        self.assertEqual(self.send(self.c,"login",email=EMAIL,password="example passphrase").status_code,401)
        self.assertEqual(self.send(self.c,"login",email=EMAIL,password=PASSWORD).status_code,200)

    def test_expiry_resend_and_lock(self):
        code=self.issue()
        wrong="111111" if code!="111111" else "222222"
        for _ in range(5):
            self.assertEqual(self.reset(wrong).status_code,400)
        self.assertEqual(self.reset(code).status_code,400)
        self.db.execute("DELETE FROM rate_limits")
        new=self.issue()
        self.db.execute("UPDATE recovery_codes SET expires=0")
        self.assertEqual(self.reset(new).status_code,400)
        with patch("worker.dispatch_mail") as mail:
            self.assertTrue(worker.mail_one(self.db))
            mail.assert_not_called()
        self.f.app.config.update(RECOVERY_MAIL=False,MAIL_ENABLED=False)
        self.assertEqual(self.send(self.c,"password/request",email=EMAIL).status_code,503)

    def test_referral_verification_and_boost(self):
        f=self.f
        def wallet():
            return f.recruiter.get("/api/hub").json["referral"]
        code=wallet()["code"]
        args=dict(name="New recruiter",email="new@example.test",role="recruiter",password=PASSWORD)
        self.assertEqual(self.send(self.c,"register",**args,invite="INVALID").status_code,400)
        self.assertEqual(self.send(self.c,"register",**args,invite=code.lower()).status_code,201)
        self.assertEqual(wallet()["balance"],0)
        self.assertEqual(wallet()["pending"],1)
        self.assertEqual(self.c.get("/api/workspace").json["jobs"],[])
        self.assertEqual(self.send(self.c,"verify/code").status_code,200)
        msg=self.db.execute("SELECT body FROM outbox WHERE subject='SmartHire verification code'").fetchone()
        otp=re.search(r"\d{6}",msg["body"]).group()
        self.assertEqual(self.send(self.c,"verify/code",code=otp).status_code,200)
        self.assertEqual(self.send(self.c,"verify/code",code=otp).status_code,403)
        self.assertEqual(wallet()["balance"],5)
        self.assertEqual(wallet()["pending"],0)
        self.assertEqual(self.reset(self.issue(args["email"]),args["email"]).status_code,200)
        self.assertEqual(wallet()["balance"],5)
        with patch.dict(os.environ,SH_PERSONAL_AI="1"),patch("personal_ai.generate",return_value="ok"):
            cfg=self.send(f.recruiter,"personal-ai",action="connect",provider="openai",
                          key="test-rewards-key",model="test-model",dayLimit=1)
            revision=cfg.json["active"]["revision"]
            redeem=lambda:self.send(f.recruiter,"personal-ai",action="redeem",revision=revision,confirm=True)
            run=lambda:self.send(f.recruiter,"personal-ai/test",revision=revision,consent=True)
            self.assertEqual(redeem().status_code,409)
            self.assertEqual(run().status_code,200)
            self.assertEqual(run().status_code,429)
            self.assertEqual(redeem().json["usage"]["cap"],2)
            self.assertEqual(redeem().status_code,409)
            self.assertEqual(run().status_code,200)
            self.assertEqual(run().status_code,429)
            self.assertEqual(wallet()["balance"],4)

    def test_email_probe_is_throttled(self):
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,SH_MAIL_READY=folder+"/ready"):
            self.f.app.config.update(RECOVERY_MAIL=False,MAIL_ENABLED=False)
            self.assertEqual(self.send(self.c,"password/availability").status_code,202)
            self.assertTrue(Path(folder,"ready.probe").is_file())
            self.assertEqual(self.send(self.c,"password/availability").status_code,429)
            Path(folder,"ready").touch()
            self.assertTrue(self.send(self.c,"password/availability").json["ready"])

    def test_optional_invite(self):
        self.f.app.config.update(RECRUITER_INVITE="",RECOVERY_MAIL=False)
        self.assertTrue(self.c.get("/api/session").json["recruiterSignup"])
        r=self.send(self.c,"register",name="New recruiter",email="new@example.test",role="recruiter",password=PASSWORD)
        self.assertEqual(r.status_code,201)
        self.assertEqual(r.json["user"]["role"],"recruiter")
        self.assertEqual(self.c.get("/api/hub").json["referral"]["balance"],0)
        self.assertNotIn("admin",self.c.get("/api/hub").json)

    def test_only_latest_code_and_correct_domain(self):
        old=self.issue()
        self.db.execute("DELETE FROM rate_limits")
        new=self.issue()
        self.assertEqual(self.db.execute("SELECT count(*) n FROM outbox WHERE subject=?",(access.SUBJECT,)).fetchone()["n"],1)
        if new!=old:
            self.assertEqual(self.reset(old).status_code,400)
        self.assertEqual(self.reset(new).status_code,200)

    def test_real_email_confirmation_credit_only_once(self):
        wallet=lambda:self.f.recruiter.get("/api/hub").json["referral"]
        code=wallet()["code"]
        for alias in ("example.person@example.test","example.person+again@example.test"):
            c=client_for(self.f.app)
            signup=self.send(c,"register",email=alias,name="Referral test",role="applicant",password=PASSWORD,invite=code)
            self.assertEqual(signup.status_code,201)
            self.assertEqual(self.reset(self.issue(alias),alias).status_code,200)
        self.assertEqual(wallet()["balance"],5)
        self.assertEqual(wallet()["earned"],5)

