"""Regression coverage for final-year project acceptance workflows."""
from api_test import client_for, cli_for
from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from zipfile import ZipFile

from reportlab.pdfgen import canvas

from db import connect
from screening import analyze_text
from server import create_app
from pgfixture import isolated
from worker import expire_resumes, review_one, screen_one


def document(text):
    source = BytesIO()
    with ZipFile(source, 'w') as package:
        package.writestr('[Content_Types].xml', '<Types/>')
        package.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/'
                         'wordprocessingml/2006/main"><w:body>' + ''.join(
            f'<w:p><w:r><w:t>{line}</w:t></w:r></w:p>' for line in text.splitlines()
        ) + '</w:body></w:document>')
    return source.getvalue()


def pdf(text=''):
    source = BytesIO()
    sheet = canvas.Canvas(source)
    sheet.drawString(40, 740, text)
    sheet.showPage()
    sheet.save()
    return source.getvalue()


class Workflows(unittest.TestCase):
    def setUp(self):
        import os
        legacy=patch.dict(os.environ,SH_API_ONLY_REVIEWS=os.getenv("SH_API_ONLY_REVIEWS","0"))
        legacy.start()
        self.addCleanup(legacy.stop)
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.dbfile = isolated(self,Path(scratch.name) / 'smarthire.sqlite3')
        self.app = create_app({
            'TESTING': True, 'DATABASE': self.dbfile, 'SECRET_KEY': 'a' * 40,
            'SESSION_COOKIE_SECURE': False, 'RECRUITER_INVITE': 'test-invite', 'MAIL_ENABLED': False,
        })
        self.recruiter = self.register('recruiter', 'owner')
        self.other = self.register('recruiter', 'other')
        self.applicant = self.register('applicant', 'applicant')
        self.job = {
            'title': 'Backend Developer', 'team': 'Engineering', 'description': 'Build Flask services',
            'type': 'Full-time', 'mode': 'Remote', 'skills': ['Python', 'Flask', 'SQL'],
            'experience': 2, 'open': True, 'deadline': '2080-01-15',
        }
        response = self.mutate(self.recruiter, '/api/jobs', body=self.job)
        self.assertEqual(response.status_code, 201)
        self.job_id = response.json['id']

    def mutate(self, client, path, *, body=None, data=None, method='POST'):
        csrf = client.get('/api/session').json['csrf']
        return client.open(path, method=method, json=body, data=data, headers={'X-CSRF-Token': csrf})

    def register(self, role, name):
        client = client_for(self.app)
        response = self.mutate(client, '/api/register', body={
            'name': name.title(), 'email': name + '@example.test', 'role': role,
            'invite': 'test-invite', 'password': 'example passphrase',
        })
        self.assertEqual(response.status_code, 201)
        return client

    def submit(self, filename, data):
        return self.mutate(self.applicant, f'/api/jobs/{self.job_id}/applications',
                           data={'resume': (BytesIO(data), filename), 'experience': '3'})

    def test_payload_validation_hides_credentials(self):
        guest = client_for(self.app)
        password = 'secret supplied for invalid request only'
        res = self.mutate(guest, '/api/login', body={'email': ['invalid'], 'password': password})
        self.assertEqual(res.status_code,400)
        self.assertNotIn(password,str(res.json))
        self.assertNotIn('input',res.json)
        res = self.mutate(self.recruiter,'/api/jobs',body={**self.job,'experience': True})
        self.assertEqual(res.status_code,400)

    def test_submission_timeline_report_and_permissions(self):
        self.assertEqual(self.applicant.get('/api/workspace').json['jobs'][0]['deadline'], self.job['deadline'])
        uploaded = self.submit('test.docx', document(
            'Applicant\napplicant@example.test\nSkills\nPython and Flask\nEducation\nBSc Computer Science'
            '\nExperience\nBuilt internal applications\nProjects\nInventory application'
        ))
        self.assertEqual(uploaded.status_code, 202)
        application = uploaded.json['id']
        path = '/api/applications/' + application
        self.assertEqual(self.other.get(path).status_code, 404)
        self.assertEqual(self.other.get(path + '/resume').status_code, 404)
        with closing(connect(self.dbfile)) as conn:
            self.assertTrue(screen_one(conn))
        workspace = self.recruiter.get('/api/workspace').json['candidates']
        self.assertEqual(workspace[0]['score'], 67)
        self.assertEqual(workspace[0]['experience'], 3)
        details = self.applicant.get(path).json
        self.assertEqual(details['profile']['education'], ['BSc Computer Science'])
        self.assertEqual(details['profile']['projects'], ['Inventory application'])
        self.assertEqual([item['label'] for item in details['timeline']], ['Application submitted', 'Resume screened'])
        self.assertEqual(details['coaching']['rating']['score'], 53)
        self.assertEqual([item['type'] for item in details['coaching']['practice'][:3]],
                         ['Technical', 'Role scenario', 'Behavioral'])
        self.assertIn('SQL', details['coaching']['edits'][0]['title'])
        self.assertIsNone(details['interview'])
        self.assertEqual(len(self.recruiter.get(path).json['interview']['probes']), 3)
        self.assertTrue(all(item['outline'] and item['follow_up'] for item in details['coaching']['practice']))
        self.assertEqual(workspace[0]['status'], 'In review')
        self.assertIsNone(self.recruiter.get(path).json['coaching'])
        self.assertIsNone(self.recruiter.get(path).json['feedback'])
        self.assertEqual(self.recruiter.get(path).json['questions'], [])
        self.assertEqual(details['questions'], [])
        with closing(connect(self.dbfile)) as conn:
            conn.execute('UPDATE applications SET coaching=NULL WHERE id=?', (application,))
        self.assertGreaterEqual(len(self.applicant.get(path).json['coaching']['practice']), 5)
        self.app.config['DEMO_ENABLED'] = True
        legacy_preview = self.mutate(client_for(self.app), '/api/demo/coaching', body={
            'title': self.job['title'], 'matched': workspace[0]['skills'], 'missing': workspace[0]['missing'],
            'profile': details['profile'], 'evidence': details['evidence'], 'questions': details['questions'],
        })
        self.assertEqual(legacy_preview.json['coaching']['rating']['score'], 53)
        self.assertEqual(self.recruiter.get(path + '/resume').status_code, 200)
        self.assertEqual(self.mutate(self.other, '/api/reports/pdf', body={'ids': [application]}).status_code, 404)
        report = self.mutate(self.recruiter, '/api/reports/pdf', body={'ids': [application]})
        self.assertEqual(report.mimetype, 'application/pdf')
        self.assertTrue(report.data.startswith(b'%PDF-'))
        updated = self.mutate(self.recruiter, path, method='PATCH', body={'previous': 'In review', 'status': 'Shortlisted'})
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(self.applicant.get(path).json['timeline'][-1]['label'], 'Status changed to shortlisted')
        self.assertEqual(len(self.recruiter.get(path).json['questions']), 3)
        self.assertEqual(self.applicant.get(path).json['questions'], [])
        self.assertTrue(set(self.recruiter.get(path).json['questions']).isdisjoint(
            item['question'] for item in details['coaching']['practice']))
        self.assertEqual(self.mutate(self.recruiter, '/api/jobs/' + self.job_id + '/archive', body={'archived': True}).status_code, 200)
        self.assertFalse(self.applicant.get('/api/workspace').json['jobs'][0]['open'])

    def test_signin_role_is_fixed_and_logout_revokes_only_that_session(self):
        self.app.config['DEMO_ENABLED'] = True
        credentials = {'email': 'applicant@example.test', 'password': 'example passphrase', 'role': 'recruiter'}
        guest = client_for(self.app)
        self.assertEqual(guest.get('/api/workspace').status_code, 401)
        sample = guest.get('/demo?role=recruiter')
        self.assertEqual(sample.status_code, 200)
        no_invite = self.mutate(guest, '/api/register', body={**credentials, 'name': 'New', 'email': 'new@example.test'})
        self.assertEqual(no_invite.status_code, 201)
        self.assertEqual(no_invite.json["user"]["role"], "recruiter")
        guest = client_for(self.app)
        login = self.mutate(guest, '/api/login', body=credentials)
        self.assertEqual(login.json['user']['role'], 'applicant')
        self.assertFalse(login.json['demoEnabled'])
        self.assertFalse(login.json['recruiterSignup'])
        self.assertFalse(login.json['sourceAvailable'])
        self.assertEqual(guest.get('/demo?role=recruiter').location, '/')
        self.assertEqual(guest.get('/api/workspace', headers={'X-CSRF-Token': 'previous-session'}).status_code, 401)
        for path in ('/api/register', '/api/login', '/api/resume', '/api/demo/coaching', '/api/demo/reports/pdf'):
            self.assertEqual(self.mutate(guest, path, body={}).status_code, 409, path)
        cookie = self.app.config['SESSION_COOKIE_NAME']
        signed_in_cookie = guest.get_cookie(cookie).value
        self.assertEqual(self.mutate(guest, '/api/logout').status_code, 200)
        self.assertIsNone(guest.get('/api/session').json['user'])
        guest.set_cookie(cookie, signed_in_cookie)
        self.assertEqual(guest.get('/api/workspace').status_code, 401)
        self.assertEqual(self.applicant.get('/api/workspace').status_code, 200)
        login = self.mutate(guest, '/api/login', body={**credentials, 'email': 'owner@example.test', 'role': 'applicant'})
        self.assertEqual(login.json['user']['role'], 'recruiter')
        self.assertEqual(guest.get('/demo?role=applicant').location, '/')

    def test_only_job_owner_and_applicant_have_application_access(self):
        student = self.register('applicant', 'student')
        endpoint = '/api/jobs/' + self.job_id
        first = self.submit('one.pdf', pdf('Python SQL')).json['id']
        second = self.mutate(student, endpoint + '/applications',
                             data={'resume': (BytesIO(pdf('SQL')), 'two.pdf')}).json['id']
        path = '/api/applications/' + first
        self.assertEqual([x['id'] for x in student.get('/api/workspace').json['candidates']], [second])
        self.assertEqual([x['id'] for x in self.applicant.get('/api/workspace').json['candidates']], [first])
        self.assertEqual(self.other.get('/api/workspace').json, {'jobs': [], 'candidates': []})
        self.assertEqual({x['id'] for x in self.recruiter.get('/api/workspace').json['candidates']}, {first, second})
        for foreign in (self.other, student):
            self.assertEqual(foreign.get(path).status_code, 404)
            self.assertEqual(foreign.get(path + '/resume').status_code, 404)
        self.assertEqual(self.mutate(student, path, method='DELETE').status_code, 404)
        self.assertEqual(self.mutate(student, path + '/resume', method='PATCH',
                                     data={'resume': (BytesIO(pdf('Go')), 'new.pdf')}).status_code, 404)
        self.assertEqual(self.mutate(self.other, endpoint, method='PATCH', body=self.job).status_code, 404)
        self.assertEqual(self.mutate(self.other, endpoint + '/archive', body={'archived': True}).status_code, 404)
        self.assertEqual(self.mutate(self.other, endpoint, method='DELETE').status_code, 404)
        decision = {'status': 'Rejected', 'previous': 'In review'}
        self.assertEqual(self.mutate(self.other, path, method='PATCH', body=decision).status_code, 404)
        self.assertEqual(self.mutate(self.recruiter, endpoint + '/applications').status_code, 403)
        self.assertEqual(self.mutate(self.recruiter, path, method='DELETE').status_code, 403)
        self.assertEqual(self.mutate(self.recruiter, path + '/resume', method='PATCH').status_code, 403)
        self.assertEqual(self.mutate(self.applicant, path, method='PATCH', body=decision).status_code, 403)
        self.assertEqual(self.mutate(self.applicant, '/api/jobs', body=self.job).status_code, 403)
        self.assertEqual(self.mutate(self.applicant, endpoint, method='DELETE').status_code, 403)
        self.assertEqual(self.mutate(student, '/api/reports/pdf', body={'ids': [second]}).status_code, 403)
        self.assertEqual(self.mutate(self.other, '/api/reports/pdf', body={'ids': [first]}).status_code, 404)
        self.assertEqual(self.mutate(self.applicant, path, method='DELETE').status_code, 200)
        self.assertEqual(self.recruiter.get(path + '/resume').status_code, 404)

    def test_private_resume_is_shared_only_as_an_explicit_snapshot(self):
        other = self.register('applicant', 'second')
        path = '/api/me/resume'
        content = pdf('First private copy')
        upload = self.mutate(self.applicant, path, data={'resume': (BytesIO(content), 'first.pdf')})
        self.assertEqual(upload.status_code, 201)
        revision = upload.json['revision']
        source = f'{path}/{revision}'
        self.assertEqual(self.applicant.get(source).data, content)
        self.assertEqual(self.applicant.get('/api/workspace').json['savedResume']['filename'], 'first.pdf')
        self.assertIsNone(other.get('/api/workspace').json['savedResume'])
        self.assertNotIn('savedResume', self.recruiter.get('/api/workspace').json)
        self.assertEqual(self.recruiter.get('/api/workspace').json['candidates'], [])
        self.assertEqual(other.get(source).status_code, 404)
        self.assertEqual(self.mutate(other, source, method='DELETE').status_code, 404)
        self.assertEqual(self.recruiter.get(source).status_code, 403)
        self.assertEqual(self.mutate(self.recruiter, path).status_code, 403)
        self.assertEqual(self.mutate(self.recruiter, source, method='DELETE').status_code, 403)
        endpoint = f'/api/jobs/{self.job_id}/applications'
        self.assertEqual(self.mutate(other, endpoint, data={'savedResume': revision}).status_code, 404)
        self.assertEqual(self.mutate(self.applicant, endpoint, data={
            'savedResume': revision, 'resume': (BytesIO(pdf('Other')), 'other.pdf'),
        }).status_code, 400)
        submitted = self.mutate(self.applicant, endpoint, data={'savedResume': revision})
        self.assertEqual(submitted.status_code, 202)
        copy = '/api/applications/' + submitted.json['id'] + '/resume'
        self.assertEqual(self.recruiter.get(copy).data, content)
        self.assertEqual(self.recruiter.get(source).status_code, 403)
        replacement = self.mutate(self.applicant, path, data={
            'previous': revision, 'resume': (BytesIO(document('Second private copy')), 'second.docx'),
        })
        self.assertEqual(replacement.status_code, 201)
        self.assertEqual(self.applicant.get(source).status_code, 404)
        self.assertEqual(self.mutate(self.applicant, path, data={
            'previous': revision, 'resume': (BytesIO(content), 'stale.pdf'),
        }).status_code, 409)
        newer = path + '/' + replacement.json['revision']
        self.assertEqual(self.mutate(self.applicant, newer, method='DELETE').status_code, 200)
        self.assertEqual(self.applicant.get(newer).status_code, 404)
        self.assertEqual(self.recruiter.get(copy).data, content)
        self.mutate(self.applicant, path, data={'resume': (BytesIO(content), 'first.pdf')})
        with closing(connect(self.dbfile)) as conn:
            conn.execute("UPDATE private_resumes SET uploaded='2020-01-01'")
            expire_resumes(conn, 90)
        self.assertIsNone(self.applicant.get('/api/workspace').json['savedResume'])

    def test_private_review_target_is_owned_cached_and_removed_with_file(self):
        other = self.register('applicant', 'other-student')
        sample = (Path(__file__).resolve().parents[1] / 'static/samples/sample-resume.pdf').read_bytes()
        response = self.mutate(self.applicant, '/api/me/resume', data={
            'resume': (BytesIO(sample), 'demo.pdf'), 'target': '{}',
        })
        revision = response.json['revision']
        endpoint = f'/api/me/resume/{revision}'
        target = endpoint + '/review'
        summary = self.applicant.get('/api/workspace').json['savedResume']['review']
        self.assertEqual(summary['processing'], 'Queued')
        url = '/api/me/reviews/' + summary['id']
        self.assertEqual(self.applicant.get(url).status_code, 409)
        with closing(connect(self.dbfile)) as conn:
            self.assertTrue(review_one(conn))
        data = self.applicant.get(url).json
        self.assertEqual(data['insights']['model'], 'MiniLM')
        self.assertTrue(data['insights']['highlights'])
        self.assertIsNone(data['score'])
        self.assertEqual(data['coaching']['rating']['score'], 80)
        home = self.applicant.get('/api/workspace').json['savedResume']['review']
        self.assertEqual(home['writingScore'], 80)
        self.assertEqual(home['completed'], 0)
        self.assertNotIn('result', home)
        self.assertNotIn('savedResume', self.recruiter.get('/api/workspace').json)
        self.assertIsNone(other.get('/api/workspace').json['savedResume'])
        self.mutate(self.applicant, url + '/progress', body={'step': 'gap', 'done': True})
        self.assertEqual(self.applicant.get('/api/workspace').json['savedResume']['review']['completed'], 1)
        self.assertNotIn('questions', data)
        self.assertGreaterEqual(len(data['coaching']['practice']), 5)
        self.assertNotIn('General resume review task', str(data['coaching']['practice']))
        for client in [self.recruiter, self.other, other]:
            self.assertIn(client.get(url).status_code, (403, 404))
            self.assertIn(self.mutate(client, target, body={}).status_code, (403, 404))
        self.assertEqual(self.mutate(self.applicant, target, body={}).json['id'], summary['id'])
        with closing(connect(self.dbfile)) as conn:
            self.assertFalse(review_one(conn))
        self.assertEqual(self.mutate(self.applicant, target, body={'skills': ['Python']}).status_code, 400)
        selected = self.mutate(self.applicant, target, body={'jobId': self.job_id})
        self.assertEqual(self.applicant.get(url).status_code, 404)
        with closing(connect(self.dbfile)) as conn:
            self.assertTrue(review_one(conn))
        changed = '/api/me/reviews/' + selected.json['id']
        self.assertEqual(self.applicant.get('/api/workspace').json['savedResume']['review']['completed'], 0)
        self.assertEqual(self.applicant.get(changed).json['score'], 100)
        self.assertEqual(self.recruiter.get('/api/workspace').json['candidates'], [])
        self.assertEqual(self.applicant.get('/api/workspace').json['candidates'], [])
        self.assertEqual(self.mutate(self.applicant, endpoint, method='DELETE').status_code, 200)
        self.assertEqual(self.applicant.get(changed).status_code, 404)

    def test_private_review_replacement_and_unreadable_file(self):
        def upload(binary, previous=''):
            response = self.mutate(self.applicant, '/api/me/resume', data={
                'resume': (BytesIO(binary), 'demo.pdf'), 'target': '{}', 'previous': previous,
            })
            return response.json['revision']
        revision = upload(pdf())
        with closing(connect(self.dbfile)) as conn:
            self.assertTrue(review_one(conn))
            review = self.applicant.get('/api/workspace').json['savedResume']['review']
            self.assertEqual(review['processing'], 'Needs attention')
            upload(pdf('Built Python services for an ecommerce store.'), revision)
            self.assertTrue(review_one(conn))
            self.assertEqual(self.applicant.get('/api/me/reviews/' + review['id']).status_code, 404)
            conn.execute("UPDATE private_resumes SET uploaded='2020-01-01'")
            expire_resumes(conn, 5)
            self.assertEqual(conn.execute('SELECT COUNT(*) AS n FROM private_reviews').fetchone()['n'], 0)

    def test_quota_cooldown_and_daily_budget_survive_worker_restart(self):
        environment = {'SH_EXTERNAL_AI': '1', 'GEMINI_API_KEY': 'fixture',
                       'GROQ_API_KEY': 'fixture', 'SH_AI_DAILY_LIMIT': '1'}
        calls = []

        def limited(request, timeout):
            calls.append(request.full_url)
            raise HTTPError(request.full_url, 429, 'rate limited', {'Retry-After': '60'}, None)

        with patch.dict('os.environ', environment), patch('screening.urlopen', limited):
            for _ in range(2):
                with closing(connect(self.dbfile)) as conn:
                    result = analyze_text('Experience\nBuilt Flask services and tests in Python.', self.job, conn=conn)
                    self.assertEqual(result['source'], 'Local AI · MiniLM')
                    self.assertEqual(result['score'], 67)
                    self.assertEqual(conn.execute('SELECT SUM(calls) AS n FROM ai_usage').fetchone()['n'], 2)
                    self.assertTrue(all(row['blocked_until'] > 0 for row in conn.execute('SELECT blocked_until FROM ai_usage')))
            self.assertEqual(len(calls), 2)
            self.assertIn('googleapis.com', calls[0])
            self.assertIn('groq.com', calls[1])
            with closing(connect(self.dbfile)) as conn:
                conn.execute('UPDATE ai_usage SET blocked_until=0')
                analyze_text('SQL', self.job, conn=conn)
                self.assertEqual(len(calls), 2)
                conn.execute('UPDATE ai_usage SET day=0')
                analyze_text('SQL', self.job, conn=conn)
                self.assertEqual(len(calls), 4)
                conn.execute('UPDATE ai_usage SET day=0')
                analyze_text('SQL', self.job, conn=conn)
                self.assertEqual(len(calls), 4)

    def test_keys_alone_do_not_send_private_data(self):
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'fixture', 'SH_EXTERNAL_AI': '0'}), \
                patch('screening.urlopen') as request:
            result = analyze_text('Skills\nSQL and Python', self.job)
            request.assert_not_called()
            self.assertEqual(result['score'], 67)

    def test_bad_upload_and_replacement(self):
        self.assertEqual(self.submit('fake.pdf', b'<html>').status_code, 400)
        response = self.submit('scan.pdf', pdf())
        self.assertEqual(response.status_code, 202)
        application = response.json['id']
        with closing(connect(self.dbfile)) as conn:
            screen_one(conn)
        initial = self.applicant.get('/api/workspace').json['candidates'][0]
        self.assertEqual(initial['processing'], 'Needs attention')
        replaced = self.mutate(self.applicant, f'/api/applications/{application}/resume', method='PATCH',
                               data={'resume': (BytesIO(pdf('Python Flask and SQL')), 'replacement.pdf')})
        self.assertEqual(replaced.status_code, 202)
        with closing(connect(self.dbfile)) as conn:
            screen_one(conn)
        result = self.applicant.get('/api/workspace').json['candidates'][0]
        self.assertEqual(result['score'], 100)
        self.assertEqual(result['applied'], initial['applied'])
        self.assertEqual(len(self.applicant.get(f'/api/applications/{application}').json['timeline']), 4)

    def test_expired_role_stops_accepting_applications(self):
        update = self.mutate(self.recruiter, '/api/jobs/' + self.job_id,
                             method='PATCH', body={**self.job, 'deadline': '2021-01-01'})
        self.assertEqual(update.status_code, 200)
        self.assertEqual(self.applicant.get('/api/workspace').json['jobs'], [])
        self.assertEqual(self.submit('test.pdf', pdf('Python Flask')).status_code, 409)

    def test_provider_retry_fallback_and_contact_redaction(self):
        result = {
            'profile': {'education': ['Computer Science']},
            'feedback': 'Describe the Python project in greater detail.',
            'questions': ['Describe a project.', 'Explain your tests.', 'How did you resolve a disagreement?'],
            'edits': {'gap': 'If you have used SQL, describe the query you wrote and how you verified its result.'},
            'practice': [
                {'question': 'Describe your first Python service.',
                 'outline': 'Explain the service you built and how you tested the API.',
                 'follow_up': 'How did you debug a failing integration test?'},
                {'outline': 'Describe your test strategy and include one edge case.'},
                {'outline': 'Explain the disagreement, your actions, and the outcome.'},
            ],
        }
        answer = BytesIO(json.dumps({'choices': [{'message': {'content': json.dumps(result)}}]}).encode())
        calls = []

        def provider(request, timeout):
            payload = request.data.decode()
            self.assertNotIn('Applicant Smith', payload)
            self.assertNotIn('private@example.test', payload)
            self.assertNotIn('202-555-0123', payload)
            calls.append(request.full_url)
            if 'googleapis.com' in request.full_url:
                raise URLError('simulated provider limit')
            return answer

        with patch.dict('os.environ', {'SH_EXTERNAL_AI': '1', 'GEMINI_API_KEY': 'fixture', 'GROQ_API_KEY': 'fixture'}), patch('screening.urlopen', provider):
            analysis = analyze_text('Applicant Smith\nprivate@example.test\n202-555-0123\n'
                                    'Skills\nPython and Flask\nProjects\nDashboard', self.job, 'Applicant Smith')
        self.assertEqual(analysis['source'], 'Groq-assisted extraction')
        self.assertEqual(analysis['score'], 67)
        self.assertEqual(analysis['profile']['emails'], ['private@example.test'])
        self.assertEqual(len(calls), 3)
        self.assertEqual(analysis['coaching']['edits'][0]['action'], result['edits']['gap'])
        self.assertEqual(analysis['coaching']['practice'][0]['follow_up'], result['practice'][0]['follow_up'])
        self.assertEqual(analysis['coaching']['practice'][0]['question'], result['practice'][0]['question'])
        self.assertNotIn(result['questions'][0], json.dumps(analysis['coaching']))
        self.assertEqual(analysis['coaching']['rating']['criteria'][0]['earned'], 33)
