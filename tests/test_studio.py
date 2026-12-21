"""Private, provider-only reviews using fictional files and offline provider doubles."""
import io
import json
import os
import unittest
from contextlib import closing
from unittest.mock import patch

import personal_ai
import resume_studio as studio
import review_jobs
import test_personal_ai as fixtures
from db import connect
from worker import review_one
from screening import extract_text

SAMPLE = fixtures.fixtures.fixtures.document(fixtures.fixtures.RESUME)
REPORT = {
    "sources": dict(work="Developed Flask services", projects="Python mock inventory", education="BSc Computer Science"),
    "summary":"The Flask example needs an outcome.",
    "rubric":{key:dict(points=0 if key=="impact" else 9, quote="" if key=="impact" else "Developed Flask services",
                        reason="Describe how the services were tested.") for key,_,_ in studio.RUBRIC},
    "changes":[dict(before="Developed Flask services",after="Built Flask services",why="State the action.")],
    "gaps":["Explain the test strategy."],
    "strengths":[dict(quote="Developed Flask services",why="A concrete example of implementation.")],
    "priorities":[dict(area=area,action=action,why="The scope is unclear.",check=check) for area,action,check in [
        ("Project ownership","Describe your role in the inventory project.","Name one decision you made."),
        ("Service design","Explain how billing queries were handled.","Include the validation method."),
        ("Outcomes","Add a documented result if available.","Check each number against your records.")]],
    "practice":[dict(focus=topic,pitfall="Avoid claiming unmeasured outcomes.",question="How did you test "+topic+"?", outline="Explain an integration test.",
                     follow_up="What failed?") for topic in ["Flask","billing","inventory"]],
    "draft":dict(summary="Developer focused on Flask services.", skills="Flask, Python",
                 work=["Built Flask services for billing queries."],projects=["Python mock inventory"],
                 education=["BSc Computer Science"],certifications=[],achievements=[]),
    "questions":["How did you validate the service?"],"ideas":[]
}


class Studio(unittest.TestCase):
    def setUp(self):
        self.t = fixtures.PersonalAI()
        self.addCleanup(self.t.doCleanups)
        self.t.setUp()
        self.t.setup_key()
        self.f, self.user = self.t.f, self.t.uid
        mode = patch.dict(os.environ, SH_API_ONLY_REVIEWS="1", SH_LOCAL_AI="0")
        mode.start()
        self.addCleanup(mode.stop)
        self.args = dict(autoConsent="yes",autoRevision=self.t.ask["revision"])
        self.base="/api/me/resume"

    def test_reject_unfounded_or_repetitive_coaching(self):
        for field,bad in [
             ("strengths",[dict(quote="Managed eight engineers",why="Leadership")]),
             ("priorities",REPORT["priorities"][:1]*3),
             ("practice",REPORT["practice"][:1]*3),
             ("changes",[dict(before="Developed Flask services",after="Built 12 Flask services",why="Specifics")])]:
            with self.subTest(field=field),self.assertRaises(ValueError):
                studio.report({**REPORT,field:bad},fixtures.fixtures.RESUME+"\n12 courses")

    def upload(self,previous,**kwargs):
        body=dict(self.args,previous=previous,target="{}",resume=(io.BytesIO(SAMPLE),"new.docx"))
        return self.f.mutate(self.user,self.base,data={**body,**kwargs})

    def summary(self):
        return self.user.get("/api/workspace").json["savedResume"]

    def process(self,reply):
        with closing(connect(self.f.dbfile)) as c, patch("worker.ai_providers.analyze",side_effect=AssertionError), \
                patch.object(personal_ai,"generate",return_value=json.dumps(reply)) as provider:
            self.assertTrue(review_one(c))
            self.assertTrue(review_jobs.process(c))
            provider.assert_called_once()
            self.assertIsInstance(provider.call_args.args[-1], review_jobs.ReportPrompt)

    def test_structured_provider_formats(self):
        answer = json.dumps(REPORT)
        response = {
            "output": [{"type":"message","content":[{"type":"output_text","text":answer}]}],
            "candidates": [{"content":{"parts":[{"text":answer}]}}],
            "content": [{"type":"text","text":answer}],
            "choices": [{"message":{"content":answer}}],
        }
        with patch.object(personal_ai.P,"request_json",return_value=response) as http:
            for provider, (_,origin) in personal_ai.SERVICES.items():
                with self.subTest(provider=provider):
                    reply = personal_ai.generate(provider,"fictional","fake-test-secret",
                                                 review_jobs.ReportPrompt('{"data":{}}'))
                    checked = review_jobs.validated(reply,fixtures.fixtures.RESUME)
                    self.assertEqual(checked["studio"]["rating"]["score"],36)
                    url, headers, body = http.call_args.args
                    self.assertTrue(url.startswith(origin + "/"))
                    self.assertIn("rubric", str(body))
                    self.assertNotIn("fake-test-secret", str(body))
                    self.assertEqual(http.call_args.kwargs["read_timeout"],75)
                    if provider=="gemini":
                        self.assertEqual(body["generationConfig"]["responseMimeType"],"application/json")

    def test_save_only_and_general_export(self):
        result=self.f.mutate(self.user,self.base,data=dict(previous=self.t.rev,resume=(io.BytesIO(SAMPLE),"new.docx")))
        self.assertEqual(result.status_code,201,result.text)
        self.assertIsNone(self.summary().get("review"))
        result=self.f.mutate(self.user,"/api/tools/ats",data=dict(resume=(io.BytesIO(SAMPLE),"new.docx")))
        self.assertEqual(result.status_code,200)
        self.assertNotIn("score",result.json)
        self.assertNotIn("match",result.json)
        result=self.f.mutate(self.user,"/api/tools/pdf",body=dict(name="Example",kind="resume",skills="Python"))
        self.assertEqual(result.status_code,200)
        self.assertNotIn("your open position",extract_text("pdf",result.data))
        self.assertEqual(self.f.mutate(self.user,"/api/tools/answer",body={}).status_code,409)

    def test_review_replace_and_export(self):
        self.assertTrue(self.user.get("/api/session").json["apiOnly"])
        self.assertEqual(self.upload(self.t.rev,autoConsent="").status_code,409)
        self.assertEqual(self.summary()["revision"],self.t.rev)
        rev=self.upload(self.t.rev).json["revision"]
        self.assertEqual(self.upload(self.t.rev).status_code,409)
        self.process(REPORT)
        review=self.summary()["review"]
        self.assertEqual(review["automatic"],"Ready")
        self.assertEqual(review["writingScore"],36)
        self.assertNotIn("studio",review)
        path="/api/me/reviews/"+review["id"]
        self.assertEqual(self.f.recruiter.get(path).status_code,403)
        result=self.user.get(path).json
        self.assertNotIn("score",result["ats"])
        self.assertEqual(result["studio"]["rating"]["score"],36)
        fields=dict(result["studio"]["draft"],name="Test Author",target="Engineer",kind="resume")
        for fmt in ["docx","pdf"]:
            exported=self.f.mutate(self.user,"/api/tools/"+fmt,body=fields)
            self.assertEqual(exported.status_code,200)
            raw=extract_text(fmt,exported.data)
            self.assertIn("Projects",raw)
            self.assertIn("mock inventory",raw)
            self.assertNotIn("Certifications",raw)
        self.assertEqual(self.upload(rev,resume=(io.BytesIO(b"bad"),"bad.pdf")).status_code,400)
        self.assertEqual(self.summary()["revision"],rev)
        self.assertEqual(self.upload(rev).status_code,201)
        self.assertEqual(self.user.get(path).status_code,404)
        self.assertEqual(self.user.get("/api/hub").json["versions"][0]["score"],36)

    def test_invalid_output_has_no_local_score(self):
        self.upload(self.t.rev)
        self.process(dict(REPORT, rubric={}))
        review=self.summary()["review"]
        self.assertEqual(review["automatic"],"Unverified response")
        self.assertIsNone(review.get("writingScore"))
        self.assertEqual(self.user.get("/api/me/reviews/"+review["id"]).status_code,409)
        self.assertEqual(self.f.mutate(self.user,self.base+"/"+self.summary()["revision"]+"/review",body=self.args).status_code,202)
        self.assertEqual(self.summary()["review"]["automatic"],"Queued")

    def test_draft_privacy_and_validation(self):
        path="/api/personal-ai/draft"
        body=dict(revision=self.t.ask["revision"],notes=dict(target="Developer",name="Test Author",
                  contact="test@example.test",skills="Python",projects="Python mock inventory"))
        with patch.object(personal_ai,"generate",return_value=json.dumps(REPORT)) as model:
            self.assertEqual(self.f.mutate(self.user,path,body=body).status_code,400)
            model.assert_not_called()
            body["consent"]=True
            result=self.f.mutate(self.user,path,body=body)
            self.assertEqual(result.status_code,200,result.text)
            self.assertNotIn("test@example.test",model.call_args.args[-1])
            self.assertNotIn("Test Author",model.call_args.args[-1])
            self.assertIn("inventory",result.json["draft"]["projects"])
            self.assertFalse(result.json["draft"]["work"])
            self.assertFalse(result.json["draft"]["education"])
            self.assertEqual(result.json["draft"]["skills"], "Python")
            model.return_value=json.dumps(dict(REPORT,draft=dict(REPORT["draft"],work=["Saved 89%"])))
            self.assertEqual(self.f.mutate(self.user,path,body=body).status_code,502)
        with self.assertRaises(ValueError):
            studio.report(dict(REPORT, sources=dict(REPORT["sources"],projects="Invented job")),fixtures.fixtures.RESUME)
        for invalid in [dict(points=True), dict(points=27), dict(quote="Not in file")]:
            data=json.loads(json.dumps(REPORT))
            data["rubric"]["clarity"].update(invalid)
            with self.assertRaises(ValueError):
                studio.report(data,fixtures.fixtures.RESUME)

