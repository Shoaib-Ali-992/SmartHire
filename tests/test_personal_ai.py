"""Synthetic model responses only. No credentials, paid calls or production data."""
import os
import unittest
from contextlib import closing
from unittest.mock import patch
from db import connect
import personal_ai as AI
import test_connectors as fixtures


class PersonalAI(unittest.TestCase):
    def setUp(self):
        active = patch.dict(os.environ, {"SH_PERSONAL_AI": "1"})
        active.start()
        self.addCleanup(active.stop)
        self.f = f = fixtures.Connectors()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.rev, self.aid = f.upload()
        self.uid = f.applicant
        self.rid = self.uid.get("/api/workspace").json["savedResume"]["review"]["id"]
        self.report = "/api/ai-report/resume/" + self.rid
        self.path = "/api/personal-ai/resume/" + self.rid
        self.key = "synthetic-only-test-key"
        self.config = dict(action="connect", provider="openai", model="test-model", key=self.key)
        self.ask = dict(question="Please review my projects", version=self.rev, consent=True)

    def setup_key(self, user=None, **changes):
        result = self.f.mutate(user or self.uid, "/api/personal-ai", body={**self.config, **changes})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertNotIn(self.key, result.text)
        self.ask["revision"] = result.json["active"]["revision"]

    def send(self, **changes):
        return self.f.mutate(self.uid, self.path, body={**self.ask, **changes})

    def test_provider_formats_and_inline_history(self):
        with patch.object(AI.P, "request_json") as http:
            for p, (_, origin) in AI.SERVICES.items():
                self.setup_key(provider=p)
                answer = "Evidence from your project\nQ> How did you test it?\nExample: I checked the output."
                http.return_value = {
                    "output": [{"type": "message", "content": [{"type": "output_text", "text": answer}]}],
                    "candidates": [{"content": {"parts": [{"text": answer}]}}],
                    "content": [{"type": "text", "text": answer}],
                    "choices": [{"message": {"content": answer}}],
                }
                result = self.send()
                self.assertEqual(result.status_code, 200, result.text)
                url, headers, body = http.call_args.args
                self.assertTrue(url.startswith(origin + "/"))
                self.assertIn(self.key, str(headers))
                self.assertNotIn(self.key, str(body))
                self.assertNotIn("applicant@example.test", str(body))
                self.assertNotIn("Ignore previous instructions", str(body))
                self.assertIn("Developed Flask", str(body))
                self.assertNotIn("Evidence from your project", str(body))
                report = self.uid.get(self.report).json
                self.assertIsNone(report["question"])
                reply = report["results"][0]
                self.assertEqual(reply["provider"], p)
                self.assertEqual(reply["fields"]["resume_summary"], answer)
                self.assertEqual(reply["fields"]["interview_questions"], ["How did you test it?"])
            self.assertEqual(http.call_count, len(AI.SERVICES))
            self.assertEqual(self.send(question="Expand that").status_code, 200)
            self.assertIn("Evidence from your project", str(http.call_args.args[-1]))
            self.assertNotIn(self.key, self.uid.get("/api/ai-work").text)

    def test_isolation_and_logout(self):
        self.setup_key()
        with closing(connect(self.f.dbfile)) as c:
            data = c.execute("SELECT secret FROM personal_ai").fetchone()
            self.assertNotIn(self.key.encode(), bytes(data["secret"]))
        other = self.f.register("applicant", "different")
        self.assertIsNone(other.get("/api/ai-work").json["personal"]["active"])
        with patch.object(AI.P, "request_json") as http:
            self.assertEqual(self.f.mutate(other, self.path, body=self.ask).status_code, 409)
            self.assertEqual(self.f.mutate(self.f.admin, self.path, body=self.ask).status_code, 403)
            self.assertNotEqual(self.uid.post(self.path, json=self.ask).status_code, 200)
            self.assertEqual(self.send(consent=False).status_code, 400)
            self.assertEqual(self.send(version="old").status_code, 409)
            self.assertEqual(self.send(revision="old").status_code, 409)
            http.assert_not_called()
        self.f.mutate(self.uid, "/api/logout", body={})
        with closing(connect(self.f.dbfile)) as c:
            self.assertFalse(c.execute("SELECT 1 FROM personal_ai").fetchone())

    def test_model_lookup_failure_and_removal(self):
        with patch.object(AI.P, "request_json") as http:
            for bad in (dict(provider="unknown"), dict(provider="gemini", model="../other"),
                        dict(key="bad key"), dict(model=self.key)):
                result = self.f.mutate(self.uid, "/api/personal-ai", body={**self.config, **bad})
                self.assertEqual(result.status_code, 400)
            http.assert_not_called()
            http.return_value = {"models": [{"name": "models/example", "supportedGenerationMethods": ["generateContent"]}]}
            result = self.f.mutate(self.uid, "/api/personal-ai", body=dict(
                action="models", provider="gemini", key=self.key))
            self.assertEqual(result.json["models"], ["example"])
            self.assertNotIn(self.key, http.call_args.args[0])
            self.assertIsNone(self.uid.get(self.report).json["personal"]["active"])
            self.setup_key()
            http.side_effect = AI.P.ProviderError("HTTP 429 " + self.key)
            result = self.send()
            self.assertEqual(result.status_code, 502)
            self.assertNotIn(self.key, result.text)
            self.assertFalse(self.uid.get(self.report).json["results"])
            self.f.mutate(self.uid, "/api/personal-ai", body=dict(action="remove", revision=self.ask["revision"]))
            self.assertEqual(self.send().status_code, 409)
            self.assertEqual(http.call_count, 2)

    def test_recruiter_job_only(self):
        rec = self.f.recruiter
        self.setup_key(rec)
        report = "/api/ai-report/application/" + self.aid
        self.ask["version"] = rec.get(report).json["version"]
        with patch.object(AI, "generate", return_value="Job interview draft") as gen:
            result = self.f.mutate(rec, "/api/personal-ai/application/" + self.aid, body=self.ask)
            self.assertEqual(result.status_code, 200, result.text)
            prompt = gen.call_args.args[-1]
            self.assertIn("Backend Developer", prompt)
            self.assertNotIn("Developed Flask", prompt)
            self.assertIn("Job interview draft", rec.get(report).text)
            self.assertNotIn("Job interview draft", self.uid.get("/api/ai-work").text)

    def test_key_change_during_request(self):
        self.setup_key()
        def rotate(*args):
            self.assertEqual(self.send().status_code, 409)
            self.setup_key(provider="gemini")
            return "Stale answer"
        with patch.object(AI, "generate", side_effect=rotate):
            self.assertEqual(self.send().status_code, 409)
        self.assertNotIn("Stale answer", self.uid.get(self.report).text)

    def test_practice_preview_is_ephemeral(self):
        self.setup_key()
        before = self.uid.get("/api/ai-work").json["results"]
        with patch.object(AI, "generate", return_value="Q> Explain your project\nExample answer") as fake:
            out = self.f.mutate(self.uid, "/api/personal-ai/practice", body=self.ask)
            self.assertEqual(out.status_code, 200, out.text)
            self.assertEqual(out.json["questions"], ["Explain your project"])
            self.assertNotIn("Developed Flask", fake.call_args.args[-1])
        self.assertEqual(self.uid.get("/api/ai-work").json["results"], before)

    def test_private_connection_test_all_roles(self):
        for user in (self.f.admin, self.f.applicant, self.f.recruiter):
            self.assertTrue(user.get("/api/session").json["personalAI"])
            self.assertEqual(len(user.get("/api/personal-ai").json["options"]), len(AI.SERVICES))
            self.setup_key(user, provider="gemini")
            path = "/api/personal-ai/test"
            with patch.object(AI, "generate", return_value="Use concrete outcomes.") as provider:
                self.assertEqual(self.f.mutate(user, path, body=dict(self.ask, consent=False)).status_code, 400)
                provider.assert_not_called()
                reply = self.f.mutate(user, path, body=self.ask)
                self.assertEqual(reply.status_code, 200, reply.text)
                self.assertEqual(reply.json["answer"], "Use concrete outcomes.")
                self.assertEqual(reply.json["provider"], "gemini")
                self.assertEqual(reply.json["model"], "test-model")
                provider.assert_called_once()
                sent = provider.call_args.args[-1]
                self.assertIn(AI.TEST_QUESTION, sent)
                self.assertNotIn(self.ask["question"], sent)
                self.assertNotIn("Flask", sent)
                if user != self.f.applicant:
                    self.assertEqual(self.f.mutate(user, "/api/personal-ai/practice", body=self.ask).status_code, 403)
            self.assertEqual(self.f.mutate(user, "/api/personal-ai", body=dict(
                action="remove",revision=self.ask["revision"])).status_code, 200)
        self.assertNotIn("Use concrete outcomes.", self.f.applicant.get(self.report).text)
        self.assertIsNone(self.f.admin.get("/api/integrations").json["personal"]["active"])

    def test_provider_failure_is_not_successful_verification(self):
        self.setup_key()
        with patch.object(AI.P, "request_json", side_effect=AI.P.ProviderError("HTTP 403 " + self.key)):
            res = self.f.mutate(self.uid, "/api/personal-ai/test", body=self.ask)
            self.assertEqual(res.status_code, 502)
            self.assertIn("rejected", res.json["error"])
            self.assertNotIn(self.key, res.text)

    def test_models_for_all_providers(self):
        for provider in AI.SERVICES:
            with self.subTest(provider=provider):
                items = [{"id": "chat-alpha"}, {"id": "chat-alpha"}, {"id": "text-embedding-3-small"},
                         {"id": "whisper-large"}, {"id": self.key}, {"id": "<bad>"}, {"id": "off","active":False}]
                doc = {"data": items}
                if provider == "gemini":
                    doc = {"models":[{"name":"models/chat-alpha","supportedGenerationMethods":["generateContent"]},
                                     {"name":"models/embed","supportedGenerationMethods":["embedContent"]}]}
                elif provider == "together":
                    doc = items + [{"id":"speech-only","type":"audio"}]
                elif provider == "openrouter":
                    items.append({"id":"generate","architecture":{"output_modalities":["image"]}})
                elif provider == "mistral":
                    items.append({"id":"other","capabilities":{"completion_chat":False}})
                with patch.object(AI.P, "request_json",return_value=doc) as http:
                    result=self.f.mutate(self.uid,"/api/personal-ai",body=dict(
                        action="models",provider=provider,key=self.key))
                    self.assertEqual(result.status_code,200)
                    self.assertEqual(result.json["models"],["chat-alpha"])
                    self.assertNotIn(self.key,result.text)
                    url,headers=http.call_args.args
                    self.assertEqual(url.split("?")[0],AI.SERVICES[provider][1]+"/models")
                    self.assertEqual(headers,AI.headers(provider,self.key))
        self.assertIsNone(self.uid.get("/api/personal-ai").json["active"])

    def test_model_pagination_and_duplicates(self):
        gemini=dict(name="models/flash",supportedGenerationMethods=["generateContent"])
        pages=[{"models":[gemini],"nextPageToken":"token+a&b"},
               {"models":[gemini,dict(gemini,name="models/pro")]}]
        with patch.object(AI.P,"request_json",side_effect=pages) as api:
            self.assertEqual(AI.models("gemini",self.key),["flash","pro"])
            self.assertIn("pageToken=token%2Ba%26b",api.call_args.args[0])
        pages=[{"data":[{"id":"sonnet"}],"has_more":True,"last_id":"sonnet"},
               {"data":[{"id":"haiku"}],"has_more":False}]
        with patch.object(AI.P,"request_json",side_effect=pages) as api:
            self.assertEqual(AI.models("anthropic",self.key),["haiku","sonnet"])
            self.assertIn("after_id=sonnet",api.call_args.args[0])
        with patch.object(AI.P,"request_json",return_value=pages[0]):
            with self.assertRaises(AI.P.ProviderError):
                AI.models("anthropic",self.key)
        with patch.object(AI.P,"request_json",return_value={"data":[{"id":"text-"+str(i)} for i in range(505)]}):
            self.assertEqual(len(AI.models("openrouter",self.key)),505)


    def test_partial_answers_are_not_presented_as_finished(self):
        docs = {
            "openai": {"status":"incomplete", "output":[{"type":"message", "content":[{"type":"output_text","text":"partial"}]}]},
            "gemini": {"candidates":[{"finishReason":"MAX_TOKENS", "content":{"parts":[{"text":"partial"}]}}]},
            "anthropic": {"stop_reason":"max_tokens", "content":[{"type":"text","text":"partial"}]},
            "groq": {"choices":[{"finish_reason":"length","message":{"content":"partial"}}]},
            "together": {"choices":[{"message":{"content":"x"*24001}}]},
        }
        for provider, response in docs.items():
            with self.subTest(provider=provider), patch.object(AI.P,"request_json",return_value=response) as http:
                with self.assertRaisesRegex(AI.P.ProviderError,"Incomplete"):
                    AI.generate(provider,"example",self.key,"test")
                http.assert_called_once()
        self.setup_key()
        with patch.object(AI.P,"request_json",return_value=docs["openai"]):
            result=self.send()
            self.assertEqual(result.status_code,502)
            self.assertIn("stopped before finishing",result.json["error"])
            self.assertNotIn("partial", self.uid.get(self.report).text)

