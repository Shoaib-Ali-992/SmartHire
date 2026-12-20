"""Fictional records and synthetic provider replies only."""
import io
import json
from contextlib import closing
from unittest.mock import patch
from unittest import TestCase

import personal_ai
import review_jobs
import test_personal_ai as fixtures
from db import connect
from screening import extract_text
from worker import review_one


REPORT = json.dumps({
    "summary":"Review your Flask project.",
    "changes":[{"before":"Developed Flask services", "after":"Built Flask services", "why":"Clear action."}],
    "gaps":["Show test coverage."],
    "practice":[{"question":"How did you verify the service?", "outline":"Describe the tests.", "follow_up":"What failed?"}]
})


class Release(TestCase):
    def setUp(self):
        self.t = t = fixtures.PersonalAI()
        self.addCleanup(t.doCleanups)
        t.setUp()
        t.setup_key(dayLimit=8,inputPrice=2,outputPrice=4)
        self.f = t.f
        self.user = t.uid
        self.body = dict(autoConsent="yes",autoLanguage="English",autoRevision=t.ask["revision"])

    def request_review(self, **overrides):
        return self.f.mutate(self.user, "/api/me/resume/"+self.t.rev+"/review",
                             body={**self.body,**overrides})

    def job(self):
        return self.user.get('/api/workspace').json['savedResume']['review']['automatic']

    def test_structured_report_consent_retry_cache_and_meter(self):
        self.assertEqual(self.request_review(autoConsent="").status_code,409)
        self.assertEqual(self.request_review(autoRevision="old").status_code,409)
        self.assertEqual(self.request_review().status_code,202)
        self.assertEqual(self.job(),"Queued")
        with closing(connect(self.f.dbfile)) as c:
            with patch.object(personal_ai,"generate",side_effect=personal_ai.P.ProviderError("HTTP 429")):
                self.assertTrue(review_jobs.process(c))
                self.assertEqual(self.job(),"Retrying")
                self.assertFalse(review_jobs.process(c))
            c.execute("UPDATE review_jobs SET wait_until=0")
            reply=review_jobs.Reply(REPORT,{"usage":{"input_tokens":100,"output_tokens":50}})
            with patch.object(personal_ai,"generate",return_value=reply) as provider:
                self.assertTrue(review_jobs.process(c))
                prompt=provider.call_args.args[-1]
                self.assertIn("Developed Flask",prompt)
                self.assertNotIn("applicant@example.test",prompt)
                self.assertEqual(self.job(),"Ready")
                self.assertEqual(self.request_review().status_code,202)
                self.assertFalse(review_jobs.process(c))
                provider.assert_called_once()
            answer=self.user.get(self.t.report).json["results"][0]
            self.assertIn("Built Flask",answer["fields"]["resume_summary"])
            self.assertNotIn("Built Flask",self.f.recruiter.get("/api/ai-work").text)
            stats=self.user.get("/api/personal-ai").json["usage"]
            self.assertEqual(stats["sent"],100)
            self.assertEqual(stats["calls"],2)
            self.assertAlmostEqual(stats["cost"],0.0004)

    def test_budget_and_repeated_question(self):
        self.t.setup_key(dayLimit=1)
        with patch.object(personal_ai,"generate",return_value="Focus on a project.") as provider:
            self.assertEqual(self.t.send().status_code,200)
            self.assertTrue(self.t.send(reuse=True).json['cached'])
            self.assertEqual(self.t.send(question="Anything else?").status_code,429)
            provider.assert_called_once()

    def test_refuse_invented_quotes(self):
        self.request_review()
        with closing(connect(self.f.dbfile)) as c:
            with patch.object(personal_ai,"generate",return_value=REPORT.replace('Developed Flask','Invented career')):
                review_jobs.process(c)
        self.assertEqual(self.job(),"Unverified response")
        self.assertFalse(self.user.get(self.t.report).json['results'])

    def test_revoke_before_processing(self):
        self.request_review()
        self.t.setup_key()
        with closing(connect(self.f.dbfile)) as c, patch.object(personal_ai,"generate") as provider:
            review_jobs.process(c)
            provider.assert_not_called()
        self.assertEqual(self.job(),"Cancelled")

    def test_private_upload_history_and_erase(self):
        sample=fixtures.fixtures.fixtures.document(fixtures.fixtures.RESUME)
        data=dict(self.body,previous=self.t.rev,target='{}',resume=(io.BytesIO(sample),'new.docx'))
        result=self.f.mutate(self.user,'/api/me/resume',data=data)
        self.assertEqual(result.status_code,201)
        self.assertEqual(self.job(),"Queued")
        with closing(connect(self.f.dbfile)) as c, patch.object(personal_ai,'generate',return_value=REPORT):
            self.assertFalse(review_jobs.process(c))
            self.assertTrue(review_one(c))
            self.assertTrue(review_jobs.process(c))
        self.assertEqual(self.job(),"Ready")
        self.assertEqual(len(self.user.get("/api/hub").json["versions"]),1)
        self.f.mutate(self.user,"/api/me/resume/"+result.json["revision"],method="DELETE")
        self.assertFalse(self.user.get("/api/hub").json["versions"])

    def test_docx_and_plans(self):
        data=dict(name='Example Author',contact='writer@example.test',target='Engineer',
                  work='Developed Flask services for customers',skills='Python, SQL',kind='resume')
        doc=self.f.mutate(self.user,'/api/tools/docx',body=data)
        self.assertEqual(doc.status_code,200)
        self.assertIn('Developed Flask',extract_text('docx',doc.data))
        with closing(connect(self.f.dbfile)) as c:
            uid=c.execute("SELECT id FROM users WHERE email='applicant@example.test'").fetchone()['id']
        grant=dict(action='plan',id=uid,tier='Student',value=True)
        self.assertEqual(self.f.mutate(self.f.admin,'/api/manage',body=grant).status_code,200)
        self.assertEqual(self.user.get('/api/hub').json['profile']['plan'],'Student')
        self.assertEqual(self.f.mutate(self.f.admin,'/api/manage',body=dict(grant,tier='Enterprise')).status_code,400)

    def test_employer_drafts_and_readiness(self):
        self.t.setup_key(self.f.recruiter)
        with patch.object(personal_ai,'generate',return_value="Role description") as model:
            reply=self.f.mutate(self.f.recruiter,'/api/personal-ai/job',body=self.t.ask)
            self.assertEqual(reply.status_code,200)
            self.assertNotIn("Developed Flask",model.call_args.args[-1])
            self.assertEqual(self.f.mutate(self.user,'/api/personal-ai/job',body=self.t.ask).status_code,403)
        self.assertEqual(self.user.get('/readyz').status_code,503)
        with closing(connect(self.f.dbfile)) as c:
            c.execute("INSERT INTO worker_health VALUES ('main',?)",(int(review_jobs.time.time()),))
        self.assertEqual(self.user.get('/readyz').status_code,200)

