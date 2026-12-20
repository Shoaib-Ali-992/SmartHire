"""No paid calls. Separate fictional admin and applicant accounts."""
from contextlib import closing
import os
from unittest import TestCase
from unittest.mock import patch

import personal_ai
import review_jobs
import workspace_ai
import test_connectors as fixtures
from test_release import REPORT
from db import connect


class WorkspaceAI(TestCase):
    def setUp(self):
        env = patch.dict(os.environ, SH_WORKSPACE_AI="1", SH_PERSONAL_AI="0")
        env.start()
        self.addCleanup(env.stop)
        self.f = f = fixtures.Connectors()
        self.addCleanup(f.doCleanups)
        f.setUp()
        rev, _ = f.upload()
        self.user = f.applicant
        self.review = "/api/me/resume/" + rev + "/review"
        self.report = "/api/ai-report/resume/" + self.status()["id"]
        self.settings = dict(action="enable", provider="gemini", model="test-model", key="only-a-fake-key",
                             daily=3, monthly=8, perUser=1, inputPrice=1, outputPrice=2,
                             acceptCosts=True, password="temporary fictional password")

    def status(self):
        return self.user.get("/api/workspace").json["savedResume"]["review"]

    def admin(self, **options):
        return self.f.mutate(self.f.admin,"/api/workspace-provider",body={**self.settings,**options})

    def offer(self):
        return self.user.get("/api/session").json["workspaceAI"]

    def enable(self):
        self.assertEqual(self.admin().status_code,200)
        return self.offer()["revision"]

    def request(self, revision, consent="yes"):
        return self.f.mutate(self.user,self.review,body=dict(autoRevision=revision,autoConsent=consent))

    def test_authorization_and_opt_in(self):
        self.assertIsNone(self.offer())
        for user in (self.user,self.f.recruiter):
            self.assertEqual(self.f.mutate(user,"/api/workspace-provider",body=self.settings).status_code,403)
        self.assertEqual(self.admin(password="wrong").status_code,403)
        self.assertEqual(self.admin(perUser=8).status_code,400)
        self.assertEqual(self.admin(acceptCosts=False).status_code,400)
        rev = self.enable()
        for item in (self.f.admin.get("/api/integrations"),self.user.get("/api/session")):
            self.assertNotIn(self.settings["key"],item.text)
        self.assertEqual(self.request(rev,"").status_code,409)
        self.assertEqual(self.request("org-wrong").status_code,409)
        self.assertIsNone(self.status()["automatic"])
        self.assertEqual(self.request(rev).status_code,202)
        self.assertEqual(self.admin(action="remove",revision=rev).status_code,200)
        with closing(connect(self.f.dbfile)) as c, patch.object(personal_ai,"generate") as provider:
            self.assertTrue(review_jobs.process(c))
            provider.assert_not_called()
            self.assertEqual(self.status()["automatic"],"Cancelled")

    def test_shared_review_persists_and_stays_private(self):
        rev=self.enable()
        self.assertEqual(self.request(rev).status_code,202)
        reply=review_jobs.Reply(REPORT,{"usage":{"input_tokens":100,"output_tokens":50}})
        with closing(connect(self.f.dbfile)) as c, patch.object(personal_ai,"generate",return_value=reply) as gen:
            self.assertNotIn(b"only-a-fake-key",bytes(workspace_ai.current(c)["secret"]))
            self.assertTrue(review_jobs.process(c))
            self.assertEqual(gen.call_args.args[:3],("gemini","test-model","only-a-fake-key"))
            self.assertNotIn("applicant@example.test",gen.call_args.args[-1])
            self.assertEqual(self.status()["automatic"],"Ready")
            self.assertEqual(self.request(rev).status_code,202)
            self.assertFalse(review_jobs.process(c))
            gen.assert_called_once()
            self.assertEqual(self.user.get(self.report).json["results"][0]["mode"],"workspace")
            self.assertNotIn("Built Flask",self.f.recruiter.get("/api/ai-work").text)
            self.assertEqual(c.execute("SELECT COUNT(*) AS n FROM api_meter").fetchone()["n"],0)
            stats=workspace_ai.panel(c)["usage"]
            self.assertEqual(stats["calls"],1)
            self.assertAlmostEqual(stats["cost"],0.0002)
        self.f.mutate(self.user,"/api/logout",body={})
        self.f.mutate(self.user,"/api/login",body=dict(email="applicant@example.test",password="example passphrase"))
        self.assertEqual(self.status()["automatic"],"Ready")
        self.assertIn("Built Flask",self.user.get(self.report).text)

    def test_daily_user_and_monthly_caps(self):
        rev=self.enable()
        with closing(connect(self.f.dbfile)) as c, patch.object(personal_ai,"generate",return_value="OK") as gen:
            self.assertEqual(self.admin(action="test",revision=rev).status_code,200)
            self.assertEqual(self.admin(action="test",revision=rev).status_code,429)
            self.assertEqual(self.admin(revision=rev,daily=1,monthly=1).status_code,200)
            rev=self.offer()["revision"]
            self.assertEqual(self.request(rev).status_code,202)
            self.assertTrue(review_jobs.process(c))
            self.assertEqual(self.status()["automatic"],"Limit reached")
            self.assertEqual(workspace_ai.panel(c)["usage"]["calls"],1)
            gen.assert_called_once()

    def test_no_retry_on_provider_failure(self):
        rev=self.enable()
        self.request(rev)
        with closing(connect(self.f.dbfile)) as c, patch.object(personal_ai,"generate",
                side_effect=personal_ai.P.ProviderError("HTTP 429")) as gen:
            self.assertTrue(review_jobs.process(c))
            self.assertEqual(self.status()["automatic"],"Check provider")
            self.assertFalse(review_jobs.process(c))
            self.assertEqual(self.status()["processing"],"Ready")
            gen.assert_called_once()


    def test_private_action_plan(self):
        path="/api/me/reviews/"+self.status()["id"]
        def save(client, step="gap", done=True):
            return self.f.mutate(client,path+"/progress",body=dict(step=step,done=done))
        self.assertEqual(save(self.f.recruiter).status_code,403)
        self.assertEqual(save(self.f.register("applicant","visitor")).status_code,404)
        self.assertEqual(save(self.user,"other").status_code,400)
        self.assertEqual(save(self.user).json["completedSteps"],["gap"])
        self.assertEqual(save(self.user).json["completedSteps"],["gap"])
        self.assertEqual(self.user.get(path).json["completedSteps"],["gap"])
        self.assertEqual(save(self.user,done=False).json["completedSteps"],[])
        save(self.user)
        self.f.mutate(self.user,self.review,body={"jobId":self.f.job_id})
        self.assertEqual(save(self.user).status_code,404)
        with closing(connect(self.f.dbfile)) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) AS n FROM review_steps").fetchone()["n"],0)

