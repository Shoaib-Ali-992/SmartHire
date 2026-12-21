"""Regression tests for the saved history and ATS checklist."""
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
