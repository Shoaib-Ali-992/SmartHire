"""End-to-end application contracts for the expanded workspaces."""
from api_test import client_for, cli_for

import io
import os
from contextlib import closing
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4
from tempfile import TemporaryDirectory

from cryptography.fernet import Fernet
import pyotp

from db import connect
from server import create_app
from pgfixture import isolated
from worker import review_one, screen_one
from storage import snapshot
from screening import reserve_request

SAMPLE = (Path(__file__).parents[1] / 'static/samples/sample-resume.pdf').read_bytes()
PASSWORD = 'a test password only'


class Suite(TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.path = isolated(self,os.environ.get('SH_INTEGRATION_DATABASE') or self.root / 'suite.db')
        self.suffix = uuid4().hex[:10]
        self.patch = patch.dict(os.environ, SH_FILE_KEY=Fernet.generate_key().decode(), SH_EXTERNAL_AI='0',SH_API_ONLY_REVIEWS='0')
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.app = create_app(
            dict(
                TESTING=True,
                SECRET_KEY='A' * 45,
                SESSION_COOKIE_SECURE=False,
                DATABASE=self.path,
                MAIL_ENABLED=False,
                RECRUITER_INVITE='invitation',
            )
        )
        self.r = self.register('owner', 'recruiter')
        self.a = self.register('student', 'applicant')
        self.job = self.send(
            self.r,
            'jobs',
            dict(
                title='Backend developer',
                team='Engineering',
                skills=['Flask', 'SQL'],
                experience=0,
                description='Write regression tests.',
                type='Full-time',
                mode='Remote',
                open=True,
            ),
            status=201,
        )['id']

    def email(self, name):
        return name + self.suffix + '@example.test'

    def send(self, c, path, values=None, files=None, status=200, method='POST'):
        csrf = c.get('/api/session').json['csrf']
        r = c.open(
            '/api/' + path,
            json=values,
            data=files,
            method=method,
            headers={'X-CSRF-Token': csrf},
            environ_overrides={'REMOTE_ADDR': '2001:db8::' + self.suffix[:4]},
        )
        self.assertEqual(r.status_code, status, (path, r.get_data()[:180]))
        return r.json if r.is_json else r.data

    def register(self, name, role):
        c = client_for(self.app)
        self.send(
            c,
            'register',
            dict(name=name, email=self.email(name), password=PASSWORD, invite='invitation', role=role),
            status=201,
        )
        return c

    def admin(self):
        c = client_for(self.app)
        created = cli_for(self.app).invoke(
            args=['create-admin', self.email('admin'), '--password', PASSWORD]
        )
        self.assertEqual(created.exit_code, 0, created.output)
        result = self.send(c, 'login', dict(email=self.email('admin'), password=PASSWORD))
        self.assertEqual(result['user']['role'], 'admin')
        return c

    def hub(self, c):
        return c.get('/api/hub').json

    def test_ownership_encryption_scheduling_and_withdrawal(self):
        other = self.register('reviewer', 'recruiter')
        self.send(self.r, 'profile', dict(company='Sample Ltd', website='https://example.test'))
        self.assertEqual(self.hub(self.a)['companies'][self.job]['company'], 'Sample Ltd')
        self.send(self.a, 'bookmark', dict(id=self.job, save=True))
        self.assertIn(self.job, self.hub(self.a)['saved'])
        aid = self.send(
            self.a,
            f'jobs/{self.job}/applications',
            files={'resume': (io.BytesIO(SAMPLE), 'My-Full-Name.pdf')},
            status=202,
        )['id']
        with closing(connect(self.path)) as db:
            self.assertTrue(
                db.execute('SELECT resume FROM applications WHERE id=?', (aid,))
                .fetchone()['resume']
                .startswith(b'SH1')
            )
            self.assertTrue(screen_one(db))
        p = 'interview/' + aid
        self.send(self.r, p, dict(action='Private note', detail='Private feedback'))
        self.assertNotIn('Private feedback', str(self.hub(self.a)))
        self.send(other, p, dict(action='Team feedback', detail='Test'), status=403)
        self.send(self.r, 'team', dict(email=self.email('reviewer')))
        self.assertEqual(self.hub(other)['shared'][0]['id'], aid)
        self.assertEqual(other.get('/api/applications/' + aid).status_code, 404)
        self.send(other, p, dict(action='Team feedback', detail='Probe SQL'))
        self.send(self.r, 'team', dict(email=self.email('reviewer'), remove=True))
        self.assertFalse(self.hub(other)['shared'])
        self.send(self.r, 'profile', dict(company='Sample Ltd', blind=True))
        for path in ['workspace', 'applications/' + aid, 'hub']:
            r = self.r.get('/api/' + path)
            self.assertNotIn(self.email('student'), r.get_data(as_text=True))
            self.assertNotIn('My-Full-Name', r.get_data(as_text=True))
        self.assertEqual(self.r.get('/api/applications/' + aid + '/resume').status_code, 403)
        self.assertEqual(self.a.get('/api/applications/' + aid + '/resume').data, SAMPLE)
        self.send(
            self.r, 'applications/' + aid, dict(status='Shortlisted', previous='In review'), method='PATCH'
        )
        self.send(
            self.r,
            p,
            dict(action='Interview scheduled', link='javascript:alert(1)', start='2080-01-01T10:00:00Z'),
            status=400,
        )
        self.send(
            self.r,
            p,
            dict(
                action='Interview scheduled',
                link='https://example.test/interview',
                start='2080-01-01T10:00:00Z',
            ),
        )
        self.assertIn(aid, self.hub(self.a)['meetings'])
        self.send(self.r, p, dict(action='Interview completed'))
        self.send(self.r, p, dict(action='Offer letter', offer='A fictional offer.'))
        self.assertEqual(self.hub(self.a)['meetings'][aid]['offer'], 'A fictional offer.')
        self.send(self.a, 'applications/' + aid, method='DELETE')
        self.assertFalse(self.hub(self.r)['meetings'])

    def test_admin_moderation_and_deletion(self):
        admin = self.admin()
        self.send(self.a, 'manage', dict(action='budget', budget=0, unit=0), status=403)
        self.send(admin, 'tools/documents', {}, status=403)
        self.send(admin, 'manage', dict(action='budget', budget=0, unit=0))
        with closing(connect(self.path)) as conn:
            self.assertFalse(reserve_request(conn, 'Gemini'))
        self.send(self.a, 'tickets', dict(job=self.job, details='Check this role'))
        details = self.hub(admin)['admin']
        user = next(i['id'] for i in details['users'] if i['email'] == self.email('owner'))
        ticket = next(i['id'] for i in details['tickets'] if i['job_id'] == self.job)
        self.send(admin, 'manage', dict(action='answer', id=ticket, answer='Reviewed'))
        self.assertEqual(self.hub(self.a)['tickets'][0]['answer'], 'Reviewed')
        self.send(admin, 'manage', dict(action='block', id=self.job, value=True))
        self.assertNotIn(self.job, str(self.a.get('/api/workspace').json))
        self.send(
            self.a,
            f'jobs/{self.job}/applications',
            files={'resume': (io.BytesIO(SAMPLE), 'test.pdf')},
            status=409,
        )
        self.send(admin, 'manage', dict(action='plan', id=user, value=True, until='2080-01-01'))
        self.assertEqual(self.hub(self.r)['profile']['plan'], 'Premium')
        self.send(admin, 'manage', dict(action='suspended', id=user, value=True))
        self.assertEqual(self.r.get('/api/workspace').status_code, 401)
        self.send(self.a, 'account/delete', dict(confirm='DELETE', password=PASSWORD))
        self.assertEqual(self.a.get('/api/workspace').status_code, 401)

    def test_authenticator_and_otp(self):
        setup = self.send(self.a, 'security/totp', dict(action='start', password=PASSWORD))
        code = pyotp.TOTP(setup['secret']).now()
        self.send(self.a, 'security/totp', dict(action='enable', code=code))
        c = client_for(self.app)
        self.assertTrue(
            self.send(c, 'login', dict(email=self.email('student'), password=PASSWORD))['challenge']
        )
        self.send(c, 'auth/confirm', dict(code=code), status=400)
        import time

        with patch('identity.time') as clock:
            clock.time.return_value = time.time() + 31
            self.send(c, 'auth/confirm', dict(code=pyotp.TOTP(setup['secret']).at(clock.time())))
        self.assertTrue(self.hub(c)['profile']['twoFactor'])
        self.app.config.update(MAIL_ENABLED=True, PUBLIC_URL='https://example.test')
        guest = self.register('guest', 'applicant')
        self.send(guest, 'verify/code', {})
        with closing(connect(self.path)) as db:
            msg = db.execute(
                """SELECT body FROM outbox JOIN users u ON u.id=outbox.user_id
                WHERE u.email=? AND subject=?""",
                (self.email('guest'), 'SmartHire verification code'),
            ).fetchone()['body']
        import re

        self.send(guest, 'verify/code', dict(code=re.search(r'\d{6}', msg).group()))
        self.assertEqual(guest.get('/api/workspace').status_code, 200)

    def test_urlsafe_file_key(self):
        from storage import protect, unlock
        import secrets

        key = secrets.token_urlsafe(32)
        with patch.dict(os.environ, SH_FILE_KEY=key):
            encrypted = protect(SAMPLE)
            self.assertNotEqual(encrypted, SAMPLE)
        with patch.dict(os.environ, SH_FILE_KEY=key + '='):
            self.assertEqual(unlock(encrypted), SAMPLE)

    def test_skill_context(self):
        from screening import find_evidence

        result = find_evidence(
            'No experience with Python. Learned structured query language. Never used React.',
            ['SQL', 'React', 'Python'],
        )
        self.assertEqual(result[1], ['SQL'])
        result = find_evidence('I had never used Python before. Later I built a Python API.', ['Python'])
        self.assertEqual(result[0], 100)
        self.assertEqual(find_evidence('NoSQL, TypeScript', ['SQL', 'JavaScript'])[0], 0)

    def test_upload_tools_and_comparison(self):
        def resume():
            return (io.BytesIO(SAMPLE), 'resume.pdf')

        ats = self.send(self.a, 'tools/ats', files={'resume': resume(), 'skills': 'Python,Flask,SQL'})
        self.assertIn('Python', ats['matched'])
        self.send(self.r, 'tools/ats', files={'resume': resume()}, status=403)
        self.send(
            self.a,
            'tools/ats',
            files={'resume': (io.BytesIO(SAMPLE + b'EICAR-STANDARD-ANTIVIRUS-TEST-FILE'), 'test.pdf')},
            status=400,
        )
        bulk = self.send(self.r, 'tools/bulk', files={'resume': resume(), 'job': self.job})
        self.assertIn(bulk['id'], str(self.hub(self.r)['bulk']))
        self.send(self.r, 'bulk/' + bulk['id'], method='DELETE')
        self.assertFalse(self.hub(self.r)['bulk'])
        upload = self.send(self.a, 'me/resume', files={'resume': resume(), 'target': '{}'}, status=201)
        with closing(connect(self.path)) as db:
            self.assertTrue(review_one(db))
        self.send(self.a, 'me/resume', files={'previous': upload['revision'], 'resume': resume()}, status=201)
        self.assertIn('score', self.hub(self.a)['previous'])
        self.assertTrue(
            self.send(self.a, 'tools/pdf', dict(name='Demo', target='Python', kind='resume')).startswith(
                b'%PDF'
            )
        )
        if isinstance(self.path, Path):
            with closing(connect(self.path)) as db:
                snapshot(db, self.path, self.root / 'backup.db')
            with closing(connect(self.root / 'backup.db')) as restored:
                self.assertTrue(restored.execute('SELECT 1 FROM users').fetchone())

    def test_billing_signature_and_idempotency(self):
        import hmac
        import json
        import time
        import stripe

        with closing(connect(self.path)) as db:
            uid = db.execute('SELECT id FROM users WHERE email=?', (self.email('student'),)).fetchone()['id']
        secret = 'whsec_demo'
        sub = dict(
            id='sub_' + self.suffix,
            object='subscription',
            status='active',
            customer='cus_' + self.suffix,
            metadata={'user': uid},
            items={'object': 'list', 'data': [{'price': {'id': 'price_1'}}]},
        )
        event = dict(
            id='evt_' + self.suffix,
            object='event',
            type='customer.subscription.created',
            data={'object': sub},
        )

        def send_event():
            content = json.dumps(event)
            ts = str(int(time.time()))
            signature = hmac.new(secret.encode(), (ts + '.' + content).encode(), 'sha256').hexdigest()
            return self.a.post(
                '/api/billing/webhook', data=content, headers={'Stripe-Signature': f't={ts},v1={signature}'}
            )

        with patch.dict(
            os.environ,
            STRIPE_SECRET_KEY='sk_test_example',
            STRIPE_WEBHOOK_SECRET=secret,
            STRIPE_PRICE_APPLICANT='price_1',
        ):
            self.assertEqual(self.a.post('/api/billing/webhook', data=b'{}').status_code, 400)
            with patch(
                'stripe.Subscription.retrieve', return_value=stripe.Subscription.construct_from(sub, 'test')
            ):
                self.assertEqual(send_event().status_code, 204)
                self.assertEqual(send_event().status_code, 204)
            self.assertTrue(self.hub(self.a)['profile']['subscribed'])
            self.assertEqual(self.hub(self.a)['profile']['plan'], 'Premium')
            self.assertEqual(self.hub(self.r)['profile']['plan'], 'Free')
            event.update(id='evt_end_' + self.suffix, type='customer.subscription.deleted')
            sub['status'] = 'canceled'
            self.assertEqual(send_event().status_code, 204)
            self.assertEqual(self.hub(self.a)['profile']['plan'], 'Free')

    def test_google_identity_stays_in_assigned_role(self):
        from urllib.parse import urlsplit, parse_qs

        client = client_for(self.app)
        email = self.email('student')
        with closing(connect(self.path)) as db:
            db.execute('UPDATE users SET verified=1 WHERE email=?', (email,))
        self.app.config['PUBLIC_URL'] = 'https://example.test'
        with patch.dict(
            os.environ,
            GOOGLE_CLIENT_ID='test',
            GOOGLE_CLIENT_SECRET='test',
            SH_PUBLIC_URL='https://example.test',
        ):
            client.get('/auth/google')
            self.assertIn('google-error', client.get('/auth/google/callback?state=wrong').location)
            state = parse_qs(urlsplit(client.get('/auth/google').location).query)
            claims = dict(
                email=email,
                email_verified=True,
                sub='user' + self.suffix,
                hd='example.test',
                nonce=state['nonce'][0],
                role='admin',
            )
            with (
                patch('requests.post') as token,
                patch('google.oauth2.id_token.verify_oauth2_token', return_value=claims),
            ):
                token.return_value.json.return_value = {'id_token': 'sample'}
                result = client.get(
                    '/auth/google/callback', query_string={'state': state['state'][0], 'code': 'test'}
                )
                self.assertEqual(result.location, '/')
            self.assertEqual(client.get('/api/session').json['user']['role'], 'applicant')
