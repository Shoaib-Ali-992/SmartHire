"""Regression tests for the no-API ChatGPT workflow and ATS checklist."""
import os
from unittest import TestCase
from unittest.mock import patch
from contextlib import closing

import ai_providers
import ai_records
import career
from db import connect
from worker import review_one, answer_one
import test_connectors as fixtures


class ChatCoach(TestCase):
    def setUp(self):
        f = self.f = fixtures.Connectors()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.rev, self.aid = f.upload()
        env = patch.dict(os.environ, {"SH_LOCAL_AI": "0", "SH_EXTERNAL_AI": "0"})
        env.start()
        self.addCleanup(env.stop)

    def test_legacy_mini_and_connector_routes_use_no_model_in_worker(self):
        f = self.f
        self.assertTrue(f.applicant.get("/api/session").json["chatFirst"])
        with closing(connect(f.dbfile)) as c:
            for feature in ai_providers.FEATURES:
                self.assertEqual(ai_providers.preference(c, feature), "chatgpt")
                self.assertEqual(ai_providers.active(c, feature), "rules")
            with patch("screening.insights") as mini, patch("screening.suggestions") as paid:
                result = ai_providers.analyze(c, "private", fixtures.RESUME,
                                              dict(title="Developer", description="", skills=["Flask"]), "Alex")
                mini.assert_not_called()
                paid.assert_not_called()
                self.assertEqual(result["source"], "Local rules")
            ai_records.put(c, "enabled.chatgpt", "0")
            self.assertEqual(ai_providers.preference(c, "private"), "rules")

    def test_ats_shared_only_on_request_and_chat_waits_for_saved_answer(self):
        f = self.f
        token = f.link(f.applicant)
        route = "/api/me/resume/" + self.rev + "/review"
        settings = dict(title="Developer", skills=["Flask", "SQL"],
                        description="Build APIs. Contact owner@example.test")
        rid = f.mutate(f.applicant, route, body=settings).json["id"]
        report = "/api/ai-report/resume/" + rid
        with closing(connect(f.dbfile)) as c:
            self.assertTrue(review_one(c))
        data = f.applicant.get("/api/me/reviews/" + rid).json
        self.assertEqual(data["ats"]["in_examples"], ["Flask"])
        self.assertEqual(data["ats"]["missing"], ["SQL"])
        self.assertNotIn("preview", data["ats"])
        self.assertNotIn("review_request", f.call(token, "get_applicant_resume"))
        key = f.mutate(f.applicant, report, body=dict(
            action="ask", question="انٹرویو کی تیاری", share=True)).json["id"]
        with closing(connect(f.dbfile)) as c:
            self.assertFalse(answer_one(c))
        req = f.call(token, "get_applicant_resume")["review_request"]
        self.assertNotIn("owner@example.test", str(req))
        self.assertIn("Build APIs", req["requirements"])
        self.assertEqual(req["screening_checks"]["missing"], ["SQL"])
        self.assertEqual(f.applicant.get(report).json["question"]["local_answer"], None)
        f.call(token, "save_resume_feedback", resume_version=self.rev, request_id=key,
               resume_summary="Your example", improvement_suggestions=["Add evidence."],
               relevant_skills=["Flask"], skills_to_verify=["SQL"],
               interview_questions=["Why Flask?"], guidance="Compare requirements and trade-offs.")
        response = f.applicant.get(report).json
        self.assertIsNone(response["question"])
        self.assertEqual(response["results"][0]["fields"]["interview_questions"], ["Why Flask?"])
        self.assertEqual(f.other.get(report).status_code, 403)

    def test_old_review_stays_readable_without_rewriting_stored_details(self):
        import json
        f = self.f
        with closing(connect(f.dbfile)) as c:
            row = c.execute("SELECT id,result FROM private_reviews WHERE revision=?", (self.rev,)).fetchone()
            original = json.loads(row["result"])
            del original["ats"]
            c.execute("UPDATE private_reviews SET result=? WHERE id=?", (json.dumps(original), row["id"]))
            c.commit()
            path = "/api/me/reviews/" + row["id"]
            result = f.applicant.get(path).json
            self.assertIn("checks", result["ats"])
            self.assertNotIn("preview", result["ats"])
            self.assertEqual(f.recruiter.get(path).status_code, 403)
            stored = c.execute("SELECT result FROM private_reviews WHERE id=?", (row["id"],)).fetchone()
            self.assertEqual(json.loads(stored["result"]), original)

    def test_description_boundary(self):
        f = self.f
        path = "/api/me/resume/" + self.rev + "/review"
        for value in ["x" * 4501, {}, None]:
            self.assertEqual(f.mutate(f.applicant, path, body=dict(
                title="Backend", skills=["Python"], description=value)).status_code, 400)


class TextChecks(TestCase):
    def test_mentions_examples_and_unverified_skills(self):
        result = career.compatibility("Skills\nPython, Excel\nProjects\nBuilt a Python service.",
                                      ["Python", "Excel", "SQL"], preview=False)
        self.assertEqual(result["in_examples"], ["Python"])
        self.assertEqual(result["listed_only"], ["Excel"])
        self.assertEqual(result["missing"], ["SQL"])
        self.assertNotIn("preview", result)
