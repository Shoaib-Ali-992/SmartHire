"""Application evidence workflow with synthetic resumes and zero external traffic."""
import json
import os
import unittest
from contextlib import closing
from unittest.mock import patch
from db import connect, initialize
import evidence_review
import personal_ai
import test_personal_ai as fixtures

GUIDE = dict(summary="The service example supports Flask. Clarify the database choice.",
    criteria=[dict(requirement=s,status=status,quote=quote,reason="Check the scope of ownership.",
                   question=f"How would you test {s} in the service?",
                   follow_up="Which failure would you simulate?",listen_for="One verifiable test and a trade-off.")
              for s,status,quote in [("Python","mentioned","Python"),("Flask","demonstrated","Developed Flask services"),
                                     ("SQL","unverified","")]],
    exercise=dict(task="Outline a billing query test.",constraints="Ten minutes, verbal explanation only.",
                  checks=["Names the inputs","Handles invalid data","Explains test coverage"]))


class Hiring(unittest.TestCase):
    def setUp(self):
        self.t=fixtures.PersonalAI()
        self.addCleanup(self.t.doCleanups)
        self.t.setUp()
        self.f=self.t.f
        self.client=self.f.recruiter
        self.t.setup_key(self.client)
        self.path="/api/hiring-review/"+self.t.aid
        self.read="/api/ai-report/application/"+self.t.aid
        self.args=dict(consent=True,revision=self.t.ask["revision"],version=self.client.get(self.read).json["version"])

    def send(self,**kwargs):
        return self.f.mutate(self.client,self.path,body={**self.args,**kwargs})

    def test_evidence_and_reuse(self):
        with patch.object(personal_ai,"generate",return_value=json.dumps(GUIDE)) as call:
            out=self.send()
            self.assertEqual(out.status_code,200,out.text)
            prompt=call.call_args.args[-1]
            self.assertIsInstance(prompt,evidence_review.HiringPrompt)
            self.assertIn("Developed Flask services",prompt)
            for bad in ("@example.test","555 0123","Ignore previous",self.t.key):
                self.assertNotIn(bad,prompt)
            self.assertTrue(self.send().json["cached"])
            call.assert_called_once()
        result=self.client.get(self.read).json["results"][0]
        self.assertEqual(result["fields"]["hiring"]["criteria"],GUIDE["criteria"])
        with patch.dict(os.environ,SH_API_ONLY_REVIEWS="1"):
            self.assertEqual(self.client.get("/api/workspace").json["candidates"][0]["skills"],["Flask"])
        self.assertNotIn(result["id"],self.f.applicant.get("/api/ai-work").text)

    def test_protect_access(self):
        with patch.object(personal_ai,"generate") as call:
            self.assertEqual(self.send(consent=False).status_code,403)
            self.assertEqual(self.send(version="old").status_code,409)
            self.assertEqual(self.send(revision="org-unauthorized").status_code,409)
            self.assertEqual(self.f.mutate(self.f.applicant,self.path,body=self.args).status_code,403)
            with closing(connect(self.f.dbfile)) as c:
                c.execute("INSERT INTO members(user_id,blind) SELECT owner,1 FROM jobs WHERE 1=1 ON CONFLICT(user_id) DO UPDATE SET blind=1")
            self.assertEqual(self.send().status_code,409)
            call.assert_not_called()

    def test_unsupported_evidence_and_retry(self):
        forged=json.loads(json.dumps(GUIDE))
        forged["criteria"][1]["quote"]="Built a large data warehouse"
        with patch.object(personal_ai,"generate",side_effect=[json.dumps(forged),json.dumps(GUIDE)]):
            self.assertEqual(self.send().status_code,502)
            self.assertNotIn("warehouse",self.client.get(self.read).text)
            self.assertEqual(self.send().status_code,200)

    def test_retirement(self):
        for path in ("/mcp","/oauth/register","/oauth/token","/.well-known/oauth-protected-resource/mcp"):
            self.assertEqual(self.client.get(path).status_code,404)
        with closing(connect(self.f.dbfile)) as c:
            c.execute("CREATE TABLE ai_clients (id TEXT PRIMARY KEY)")
            c.execute("INSERT INTO ai_clients VALUES ('old')")
        initialize(self.f.dbfile)
        with closing(connect(self.f.dbfile)) as c:
            c.execute("CREATE TABLE ai_clients (id TEXT PRIMARY KEY)")
        self.assertEqual(self.client.get(self.read).status_code,200)


    def test_batch_private_and_authorized(self):
        from io import BytesIO
        def submit(consent):
            data=dict(job=self.f.job_id,revision=self.args['revision'],consent=consent,
                      resume=(BytesIO(fixtures.fixtures.fixtures.document(fixtures.fixtures.RESUME)),"billing.docx"))
            return self.f.mutate(self.client,"/api/tools/bulk",data=data)
        with patch.dict(os.environ,SH_API_ONLY_REVIEWS="1"),patch.object(personal_ai,"generate",return_value=json.dumps(GUIDE)) as call:
            self.assertEqual(submit("no").status_code,403)
            result=submit("yes")
            self.assertEqual(result.status_code,200,result.text)
            call.assert_called_once()
            self.assertEqual(self.client.get("/api/hub").json["bulk"][0]["result"]["matched"],["Flask"])
            self.assertNotIn("Developed Flask services",self.f.other.get("/api/hub").text)
            with closing(connect(self.f.dbfile)) as c:
                self.assertNotIn("Developed Flask services",c.execute("SELECT result FROM bulk_review").fetchone()["result"])

    def test_workspace_requires_explicit_enablement(self):
        with patch.dict(os.environ,SH_WORKSPACE_AI="1",SH_PERSONAL_AI="0"),patch.object(personal_ai,"generate",return_value=json.dumps(GUIDE)) as call:
            settings=dict(action="enable",provider="gemini",model="test-model",key="only-a-fake-key",
                          daily=3,monthly=8,perUser=1,acceptCosts=True,password="temporary fictional password")
            save=lambda:self.f.mutate(self.f.admin,"/api/workspace-provider",body=settings)
            self.assertEqual(save().status_code,200)
            self.assertIsNone(self.client.get(self.read).json["workspace"])
            settings.update(allowHiring=True,revision=self.f.applicant.get("/api/session").json["workspaceAI"]["revision"])
            self.assertEqual(save().status_code,200)
            rev=self.client.get(self.read).json["workspace"]["revision"]
            self.assertEqual(self.send(revision=rev).status_code,200)
            self.assertEqual(self.send(revision=rev,language="Urdu").status_code,429)
            call.assert_called_once()

