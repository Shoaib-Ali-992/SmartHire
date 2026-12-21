"""Exercise submitted file access with only fictional users and no external AI."""
from contextlib import closing
from io import BytesIO
import unittest

from db import connect
from worker import answer_one
import test_connectors as fixtures


class InlineReview(unittest.TestCase):
    def setUp(self):
        self.f = f = fixtures.Connectors()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.rev, self.aid = f.upload()
        self.rid = f.applicant.get("/api/workspace").json["savedResume"]["review"]["id"]
        self.path = "/api/ai-report/resume/" + self.rid
        self.candidate = "/api/ai-report/application/" + self.aid
        self.question = "Which Python project should I discuss?"

    def test_submitted_copy_requires_ownership_and_current_versions(self):
        f = self.f
        data = {"application": self.aid, "version": "1", "previous": self.rev}
        second = f.register("applicant", "second")
        self.assertEqual(f.mutate(second, "/api/me/resume", data=dict(data, previous="")).status_code, 404)
        for changed in (dict(previous=""), dict(version="3")):
            self.assertEqual(f.mutate(f.applicant, "/api/me/resume", data=dict(data, **changed)).status_code, 409)
        self.assertEqual(f.mutate(f.applicant, "/api/me/resume", data=data).status_code, 201)
        workspace = f.applicant.get("/api/workspace").json
        self.assertNotEqual(workspace["savedResume"]["revision"], self.rev)
        self.assertEqual(workspace["savedResume"]["review"]["target"]["title"], f.job["title"])
        self.assertEqual(workspace["candidates"][0]["resumeVersion"], 1)
        self.assertEqual(workspace["candidates"][0]["id"], self.aid)

