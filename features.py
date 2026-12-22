"""Career tools, collaboration and administration."""
from fastapi import Depends
from uuid import UUID

import base64
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import os
import re
import time
from urllib.parse import urlsplit
from uuid import uuid4
from fastapi.responses import Response
from transport import json_response, request, send_file, session
from werkzeug.security import check_password_hash
from PIL import Image
import career
import account_access as access
import resume_studio as studio
from db import write, json_text, application_event
from identity import member
from storage import unlock, protect
import evidence_review
from screening import analyze_text, extract_text, ResumeError, find_evidence

CAPS = {
    'Reviews': (10, 100),
    'Practice answers': (30, 300),
    'Bulk files': (10, 500),
    'Writing drafts': (20, 200),
}
PUBLIC = ('company', 'website', 'logo', 'approved', 'about', 'location')


TIERS = {"applicant": ("Student", "Professional"), "recruiter": ("Recruiter", "Enterprise")}
SCALE = {"Student": 0.5, "Professional": 1.5, "Recruiter": 1, "Enterprise": 4, "Premium": 1}


def quota(feature, tier):
    free, premium = CAPS[feature]
    return free if tier == "Free" else int(premium * SCALE[tier])


def prices(role):
    choices = {"Premium": os.getenv("STRIPE_PRICE_" + role.upper())}
    for name in TIERS.get(role, ()):
        choices[name] = os.getenv("STRIPE_TIER_" + name.upper())
    return {k: v for k,v in choices.items() if v and list(choices.values()).count(v) == 1}


def plan(p):
    return (
        p['plan']
        if p['plan'] in SCALE
        and (not p['plan_until'] or p['plan_until'] >= datetime.now(timezone.utc).date().isoformat())
        else 'Free'
    )


def consume(conn, uid, feature):
    from server import ApiError, now

    cap = quota(feature,plan(member(conn,uid)))
    row = conn.execute(
        """INSERT INTO usage_log(user_id,feature,month,amount) VALUES(?,?,?,1)
        ON CONFLICT(user_id,feature,month) DO UPDATE SET amount=usage_log.amount+1 RETURNING amount""",
        (uid, feature, now()[:7]),
    ).fetchone()
    if row['amount'] > cap:
        raise ApiError('Monthly allowance reached for ' + feature.lower() + '. Resets next month (UTC).', 429)


def archive_rating(conn, uid):
    row = conn.execute(
        "SELECT id,result,target,updated FROM private_reviews WHERE applicant_id=? AND processing='Ready'",
        (uid,),
    ).fetchone()
    if row:
        report = json.loads(row['result'])
        rating = report.get("coaching", {}).get("rating")
        if not rating or studio.enabled() and not report.get('apiOnly'):
            return
        conn.execute('''INSERT INTO review_history VALUES(?,?,?,?,?,?) ON CONFLICT(review_id) DO NOTHING''',
                     (row['id'], uid, rating['score'], json.loads(row['target'])['title'],
                      row['updated'], json_text(rating['criteria'])))
        conn.execute('DELETE FROM past_reviews WHERE user_id=?', (uid,))
        conn.execute(
            'INSERT INTO past_reviews VALUES(?,?,?,?,?)',
            (
                uid,
                rating['score'],
                json.loads(row['target'])['title'],
                json_text(rating['criteria']),
                row['updated'],
            ),
        )


def blocked(conn, job):
    return bool(
        conn.execute(
            """SELECT 1 FROM job_controls WHERE job_id=? AND blocked=1
        UNION ALL SELECT 1 FROM members WHERE user_id=? AND suspended=1""",
            (job['id'], job['owner']),
        ).fetchone()
    )


def setup(app, db, require, account, limit, require_demo):
    from server import (
        ApiError as Error,
        now,
        get_upload,
        required_string as need,
        json_body as body,
        accessible_application,
        owned_job,
        accepting,
        queue_email,
    )

    def rows(query, *args):
        return [dict(i) for i in db().execute(query, args).fetchall()]

    def field(values, key, n=200):
        value = values.get(key, '')
        if not isinstance(value, str) or len(value) > n or '\0' in value:
            raise Error(f'Check {key}. Use up to {n} characters.')
        return value.strip()

    def url(values, key):
        value = field(values, key, 500)
        if value:
            try:
                parts = urlsplit(value)
                if parts.scheme != 'https' or not parts.hostname or parts.username:
                    raise ValueError()
            except ValueError:
                raise Error('Enter a complete HTTPS address.')
        return value

    def log(actor, label):
        db().execute('INSERT INTO audit VALUES(?,?,?,?)', (str(uuid4()), actor, label, now()))

    def listed(jid):
        job = db().execute('SELECT * FROM jobs WHERE id=?', (jid,)).fetchone()
        if not job or not accepting(job) or blocked(db(), job):
            raise Error('This job is unavailable.', 404)
        return job

    def operations():
        beat = db().execute("SELECT updated FROM worker_health WHERE id='main'").fetchone()
        return {
            'Worker heartbeat': 'Fresh' if beat and time.time()-beat['updated']<180 else 'Check worker',
            'Queued API reports': rows("SELECT COUNT(*) AS n FROM review_jobs WHERE status IN ('Queued','Retrying','Running')")[0]['n'],
            'API reports needing attention': rows("SELECT COUNT(*) AS n FROM review_jobs WHERE status IN ('Limit reached','Unverified response','Check provider','Unavailable','Incomplete response')")[0]['n'],
            'Email verification': 'Configured' if access.email_ready(app.config) else 'Not configured',
            'Sign-up email failures': rows("SELECT COUNT(*) AS n FROM pending_signups p LEFT JOIN signup_receipts r ON r.ticket=p.id WHERE p.expires>? AND r.state='failed'", int(time.time()))[0]['n'],
            'Unsent account notices after a failed attempt': rows("SELECT COUNT(*) AS n FROM outbox WHERE sent_at IS NULL AND attempts>0 AND (substr(id,1,8)='welcome:' OR substr(id,1,8)='changed:')")[0]['n'],
            'Daily backup destination': 'Configured' if os.getenv('SH_BACKUP_DIR') else 'Not configured',
            'Database': 'PostgreSQL' if str(app.config['DATABASE']).startswith(('postgres://','postgresql://')) else 'SQLite',
            'Original file retention': (os.getenv('SH_RESUME_RETENTION_DAYS') or '0')+' days (0 disables expiry)',
        }

    def admin_view():
        users = rows("""SELECT u.id,u.name,u.email,u.role,u.created,m.company,m.website,m.approved,m.suspended,m.plan,m.plan_until
            FROM users u LEFT JOIN members m ON m.user_id=u.id WHERE COALESCE(m.administrator,0)=0 ORDER BY u.created DESC""")
        jobs = rows("""SELECT j.id,j.title,j.description,j.created,u.email,c.blocked FROM jobs j JOIN users u ON j.owner=u.id
            LEFT JOIN job_controls c ON j.id=c.job_id ORDER BY j.created DESC""")
        for job in jobs:
            job['flag'] = bool(
                re.search(
                    r'\b(?:upfront fee|pay to apply|registration fee|credit card|send money|crypto payment|guaranteed income|bank password)\b',
                    job['title'] + ' ' + job['description'],
                    re.I,
                )
            )
        config = {r['name']: r['setting'] for r in rows('SELECT * FROM preferences')}
        providers = rows('SELECT * FROM ai_usage')
        for item in providers:
            if item['day'] != int(time.time()) // 86400:
                item['calls'] = 0
        return dict(
            operations=operations(),
            users=users,
            jobs=jobs,
            providers=providers,
            budget=config.get('budget', os.getenv('SH_AI_DAILY_LIMIT', '50')),
            unit=config.get('unit', '0'),
            usage=rows(
                'SELECT feature,SUM(amount) AS total FROM usage_log WHERE month=? GROUP BY feature', now()[:7]
            ),
            tickets=rows(
                'SELECT t.*,u.email FROM tickets t JOIN users u ON u.id=t.author ORDER BY t.created DESC'
            ),
            audit=rows(
                'SELECT a.*,u.email FROM audit a LEFT JOIN users u ON u.id=a.actor ORDER BY a.created DESC LIMIT 150'
            ),
            applications=rows('SELECT COUNT(*) AS n FROM applications')[0]['n'],
        )

    def billing_ready(role):
        return bool(
            app.config['PUBLIC_URL'].startswith('https://')
            and os.getenv('STRIPE_SECRET_KEY')
            and os.getenv('STRIPE_WEBHOOK_SECRET')
            and prices(role)
        )

    @app.post('/api/account/sign-out-others')
    def sign_out_others(user: dict = Depends(require())):
        if body().get("confirm") is not True:
            raise Error("Confirm signing out other sessions.",400)
        uid = user["id"]
        limit("revoke-others",uid,6,3600)
        current = sha256(session["sid"].encode()).hexdigest()
        with write(db()):
            if not db().execute("SELECT 1 FROM login_sessions WHERE digest=? AND user_id=? AND expires>?",
                                (current,uid,int(time.time()))).fetchone():
                raise Error("Sign in again.",401)
            db().execute("DELETE FROM login_sessions WHERE user_id=? AND digest<>?",(uid,current))
            db().execute("DELETE FROM session_codes WHERE user_id=? AND purpose='login'",(uid,))
            log(uid,"Signed out other sessions")
        return json_response(ok=True)

    @app.get('/api/hub')
    def hub(user: dict = Depends(require())):
        uid = user['id']
        p = member(db(), uid)
        profile = {k: p[k] for k in PUBLIC + ('skills', 'blind', 'plan_until')}
        profile.update(
            created=user['created'],
            sessions=rows("SELECT COUNT(*) AS n FROM login_sessions WHERE user_id=? AND expires>?",
                          uid,int(time.time()))[0]['n'],
            plan=plan(p),
            twoFactor=bool(p['totp']),
            billing=billing_ready(user['role']),
            subscribed=bool(p['subscription']),
            checkout=list(prices(user['role'])) if billing_ready(user['role']) else [],
        )
        if user['role'] == 'admin':
            return json_response(profile=profile, admin=admin_view())
        recruiting = user['role'] == 'recruiter'
        data = dict(
            profile=profile,
            referral=dict(access.profile(db(),uid),confirmed=bool(user["verified"]),
                          joined=bool(db().execute("SELECT 1 FROM referral_signups WHERE invitee=?",(uid,)).fetchone())),
            tickets=rows('SELECT * FROM tickets WHERE author=? ORDER BY created DESC', uid),
            limits={
                k: (v[0], quota(k, profile['plan']) if profile['plan']!='Free' else v[1])
                for k, v in CAPS.items()
                if k
                in (
                    ('Bulk files', 'Writing drafts')
                    if recruiting
                    else ('Reviews', 'Practice answers', 'Writing drafts')
                )
            },
            usage={
                r['feature']: r['amount']
                for r in rows('SELECT * FROM usage_log WHERE user_id=? AND month=?', uid, now()[:7])
            },
        )
        scope = 'j.owner=?' if recruiting else 'a.applicant_id=?'
        data['meetings'] = {
            r['application_id']: r
            for r in rows(
                """SELECT m.* FROM meetings m JOIN applications a ON a.id=m.application_id
            JOIN jobs j ON a.job_id=j.id WHERE """
                + scope,
                uid,
            )
        }
        data['events'] = rows(
            """SELECT e.application_id,e.label,e.occurred,j.title FROM application_events e
            JOIN applications a ON a.id=e.application_id JOIN jobs j ON j.id=a.job_id WHERE """
            + scope
            + ' ORDER BY e.id DESC LIMIT 60',
            uid,
        )
        data["tiers"] = {tier: {feature:quota(feature,tier) for feature in data["limits"]}
                         for tier in ("Free", *TIERS[user["role"]], "Premium")}
        if recruiting:
            data['team'] = rows(
                'SELECT u.name,u.email FROM teammates t JOIN users u ON u.id=t.colleague WHERE t.owner=?', uid
            )
            data['shared'] = rows(
                """SELECT a.id,j.title,a.matched,a.missing,a.status,a.processing,m.company FROM teammates t
               JOIN jobs j ON j.owner=t.owner JOIN applications a ON j.id=a.job_id JOIN members m ON m.user_id=t.owner
               WHERE t.colleague=? AND m.suspended=0 ORDER BY a.applied DESC""",
                uid,
            )
            for r in data['shared']:
                for k in ['matched', 'missing']:
                    r[k] = json.loads(r[k])
            data['notes'] = (
                []
                if p['blind']
                else rows(
                    """SELECT h.*,u.name FROM history h JOIN applications a ON a.id=h.application_id
                JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=h.author WHERE j.owner=? ORDER BY h.created DESC""",
                    uid,
                )
            )
            data['bulk'] = rows('SELECT * FROM bulk_review WHERE owner=? ORDER BY created DESC', uid)
            for entry in data['bulk']:
                saved = json.loads(entry['result'])
                if 'sealed' in saved:
                    saved = (dict(matched=[],missing=[],questions=[]) if p['blind'] else
                             json.loads(unlock(base64.b64decode(saved['sealed']))))
                entry['result'] = saved
                if p['blind']:
                    entry['label'] = 'File ' + entry['id'][:8]
            data['blocked'] = [
                x['job_id']
                for x in rows(
                    'SELECT c.job_id FROM job_controls c JOIN jobs j ON j.id=c.job_id WHERE j.owner=? AND c.blocked=1',
                    uid,
                )
            ]
        else:
            data['saved'] = [x['job_id'] for x in rows('SELECT job_id FROM saved_jobs WHERE user_id=?', uid)]
            data['companies'] = {
                row.pop('id'): row
                for row in rows(
                    """SELECT j.id,m.company,m.website,m.logo,m.approved,m.about,m.location
               FROM jobs j JOIN members m ON m.user_id=j.owner LEFT JOIN job_controls c ON c.job_id=j.id
               WHERE m.company<>'' AND j.open=1 AND m.suspended=0 AND COALESCE(c.blocked,0)=0 AND j.archived IS NULL AND (j.deadline IS NULL OR j.deadline>=?)""",
                    now()[:10],
                )
            }
            data['versions'] = rows('SELECT * FROM review_history WHERE owner=? ORDER BY created DESC LIMIT 10', uid)
            for item in data['versions']:
                item['criteria'] = json.loads(item['criteria'])
            history = rows('SELECT * FROM past_reviews WHERE user_id=?', uid)
            if history:
                data['previous'] = history[0]
                data['previous']['criteria'] = json.loads(history[0]['criteria'])
            if studio.enabled():
                labels = [entry[1] for entry in studio.RUBRIC]
                data['versions'] = [v for v in data['versions'] if [i['label'] for i in v['criteria']] == labels]
                if history and [i['label'] for i in data['previous']['criteria']] != labels:
                    data.pop('previous', None)
        return json_response(data)

    @app.post('/api/profile')
    def profile(user: dict = Depends(require())):
        uid = user['id']
        values = body()
        company = field(values, 'company', 100) if user['role'] == 'recruiter' else ''
        site = url(values, 'website') if company else ''
        logo = field(values, 'logo', 160000) if company else ''
        if logo:
            try:
                encoded = base64.b64decode(logo.split(',', 1)[1], validate=True)
                with Image.open(io.BytesIO(encoded), formats=['JPEG', 'PNG']) as img:
                    if max(img.size) > 768:
                        raise ValueError()
                    img.thumbnail((160, 160))
                    buf = io.BytesIO()
                    img.convert('RGBA').save(buf, 'PNG')
                    logo = 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()
            except Exception:
                raise Error('Choose a PNG or JPEG logo up to 110 KB and 768 px per side.')
        with write(db()):
            p = member(db(), uid)
            approval = (
                p['approved'] if (company, site, logo) == (p['company'], p['website'], p['logo']) else 0
            )
            db().execute(
                """UPDATE members SET company=?,website=?,logo=?,approved=?,location=?,about=?,skills=?,blind=? WHERE user_id=?""",
                (
                    company,
                    site,
                    logo,
                    approval,
                    field(values, 'location'),
                    field(values, 'about', 1200),
                    field(values, 'skills', 800),
                    int(user['role'] == 'recruiter' and values.get('blind') is True),
                    uid,
                ),
            )
            log(uid, 'Updated profile')
        return json_response(ok=True)

    @app.post('/api/bookmark')
    def bookmark(user: dict = Depends(require('applicant'))):
        jid = need(body(), 'id', 50)
        with write(db()):
            if body().get('save'):
                listed(jid)
                db().execute('INSERT OR IGNORE INTO saved_jobs VALUES(?,?)', (user['id'], jid))
            else:
                db().execute('DELETE FROM saved_jobs WHERE user_id=? AND job_id=?', (user['id'], jid))
        return json_response(ok=True)

    @app.post('/api/tickets')
    def ticket(user: dict = Depends(require())):
        limit('ticket', user['id'], 12, 3600)
        jid = field(body(), 'job', 50) or None
        with write(db()):
            if jid:
                listed(jid)
            db().execute(
                'INSERT INTO tickets VALUES(?,?,?,?,NULL,?)',
                (str(uuid4()), user['id'], jid, need(body(), 'details', 1500), now()),
            )
        return json_response(ok=True)

    @app.post('/api/manage')
    def manage(user: dict = Depends(require('admin'))):
        values = body()
        action = need(values, 'action', 25)
        uid = field(values, 'id', 50)
        flag = int(values.get('value') is True)
        with write(db()):
            if action in ('suspended', 'approved', 'plan'):
                target = db().execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
                if not target or member(db(), uid)['administrator']:
                    raise Error('Choose a member account.')
                if action == 'plan':
                    if member(db(), uid)['subscription']:
                        raise Error('Manage this subscription through billing.')
                    tier = values.get("tier", "Premium")
                    if tier not in ("Premium", *TIERS[target["role"]]):
                        raise Error("Choose a plan for this account type.")
                    expiry = field(values, 'until', 10) or None
                    if flag and expiry:
                        try:
                            datetime.strptime(expiry, '%Y-%m-%d')
                        except ValueError:
                            raise Error('Check the expiration date.')
                    db().execute(
                        'UPDATE members SET plan=?,plan_until=? WHERE user_id=?',
                        (tier if flag else 'Free', expiry if flag else None, uid),
                    )
                else:
                    if action == 'approved' and (
                        target['role'] != 'recruiter' or not member(db(), uid)['company']
                    ):
                        raise Error('A company profile is required.')
                    db().execute('UPDATE members SET ' + action + '=? WHERE user_id=?', (flag, uid))
                    if action == 'suspended' and flag:
                        db().execute('DELETE FROM login_sessions WHERE user_id=?', (uid,))
                        db().execute('DELETE FROM session_codes WHERE user_id=?', (uid,))
                        db().execute('UPDATE users SET auth_version=auth_version+1 WHERE id=?', (uid,))
            elif action == 'budget':
                try:
                    amount = int(values.get('budget'))
                    unit = float(values.get('unit'))
                    if not 0 <= amount <= 1000000 or not 0 <= unit <= 1000:
                        raise ValueError()
                except (TypeError, ValueError, OverflowError):
                    raise Error('Enter a valid daily cap and estimated cost per call.')
                for k, v in [('budget', amount), ('unit', unit)]:
                    db().execute(
                        'INSERT INTO preferences VALUES(?,?) ON CONFLICT(name) DO UPDATE SET setting=excluded.setting',
                        (k, str(v)),
                    )
            elif action == 'block':
                if not rows('SELECT id FROM jobs WHERE id=?', uid):
                    raise Error('Job not found.', 404)
                db().execute(
                    'INSERT INTO job_controls VALUES(?,?) ON CONFLICT(job_id) DO UPDATE SET blocked=excluded.blocked',
                    (uid, flag),
                )
            elif action == 'answer':
                db().execute('UPDATE tickets SET answer=? WHERE id=?', (need(values, 'answer', 1200), uid))
            else:
                raise Error('Choose an available action.')
            log(
                user['id'],
                f'{action} {uid} {flag}'
                if action not in ('answer', 'budget')
                else action + ' updated ' + uid,
            )
        return json_response(ok=True)

    @app.post('/api/account/delete')
    def delete_account(user: dict = Depends(require())):
        if user['role'] == 'admin':
            raise Error('An operator must manage administrator access.', 403)
        uid = user['id']
        limit('account-delete', uid, 5, 3600)
        with write(db()):
            record = db().execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
            if (
                not check_password_hash(record['password_hash'], str(body().get('password', '')))
                or body().get('confirm') != 'DELETE'
            ):
                raise Error('Confirm your password and type DELETE.')
            p = member(db(), uid)
            if p['subscription']:
                raise Error('End your paid subscription before closing this account.')
            if p['totp']:
                app.extensions['verify_totp'](db(), user, body().get('code'))
            db().execute('DELETE FROM account_tokens WHERE user_id=?', (uid,))
            for row in rows(
                'SELECT a.id FROM applications a JOIN jobs j ON j.id=a.job_id WHERE j.owner=?', uid
            ):
                db().execute(
                    'DELETE FROM outbox WHERE id=? OR id LIKE ?',
                    ('received:' + row['id'], 'decision:' + row['id'] + ':%'),
                )
            db().execute('DELETE FROM outbox WHERE user_id=?', (uid,))
            db().execute(
                'DELETE FROM applications WHERE applicant_id=? OR job_id IN (SELECT id FROM jobs WHERE owner=?)',
                (uid, uid),
            )
            db().execute('DELETE FROM jobs WHERE owner=?', (uid,))
            db().execute('UPDATE audit SET actor=NULL WHERE actor=?', (uid,))
            db().execute('DELETE FROM users WHERE id=?', (uid,))
            log(None, 'Account deleted')
        session.clear()
        return json_response(ok=True)

    @app.post('/api/team')
    def team(user: dict = Depends(require('recruiter'))):
        uid = user['id']
        limit('team', uid, 25, 3600)
        with write(db()):
            colleague = (
                db()
                .execute(
                    "SELECT * FROM users WHERE role='recruiter' AND email=? AND id<>?",
                    (need(body(), 'email', 254).lower(), uid),
                )
                .fetchone()
            )
            if (
                not colleague
                or member(db(), colleague['id'])['suspended']
                or (app.config['MAIL_ENABLED'] and not colleague['verified'])
            ):
                raise Error('Enter the email of another active recruiter.')
            if body().get('remove'):
                db().execute('DELETE FROM teammates WHERE owner=? AND colleague=?', (uid, colleague['id']))
                log(uid, 'Revoked reviewer access')
            else:
                db().execute('INSERT OR IGNORE INTO teammates VALUES(?,?)', (uid, colleague['id']))
                log(uid, 'Granted reviewer access')
        return json_response(ok=True)

    @app.post('/api/interview/{aid:uuid}')
    def interview(aid: UUID, user: dict = Depends(require('recruiter'))):
        uid = user['id']
        aid = str(aid)
        v = body()
        action = need(v, 'action', 40)
        stamp = now()
        with write(db()):
            if action == 'Team feedback':
                if not rows(
                    """SELECT a.id FROM applications a JOIN jobs j ON j.id=a.job_id JOIN teammates t ON t.owner=j.owner
                        JOIN members m ON m.user_id=t.owner WHERE t.colleague=? AND a.id=? AND m.suspended=0""",
                    uid,
                    aid,
                ):
                    raise Error('Review access required.', 403)
                db().execute(
                    'INSERT INTO history VALUES(?,?,?,?,?,?)',
                    (str(uuid4()), aid, uid, action, need(v, 'detail', 2400), stamp),
                )
            else:
                row = accessible_application(db(), aid, user)
                if action in ('Private note', 'Evaluation'):
                    db().execute(
                        'INSERT INTO history VALUES(?,?,?,?,?,?)',
                        (str(uuid4()), aid, uid, action, need(v, 'detail', 8000), stamp),
                    )
                elif action in (
                    'Interview scheduled',
                    'Interview completed',
                    'Final decision',
                    'Offer letter',
                    'Interview cancelled',
                ):
                    if row['status'] != 'Shortlisted':
                        raise Error('Shortlist the applicant first.', 409)
                    old = rows('SELECT * FROM meetings WHERE application_id=?', aid)
                    prev = old[0] if old else {}
                    start, link, offer = prev.get('start_at'), prev.get('link'), None
                    if action == 'Interview scheduled':
                        try:
                            date = datetime.fromisoformat(need(v, 'start', 40).replace('Z', '+00:00'))
                            if date.tzinfo is None or date <= datetime.now(timezone.utc):
                                raise ValueError()
                            start = date.astimezone(timezone.utc).isoformat(timespec='seconds')
                        except ValueError:
                            raise Error('Choose a future interview time.')
                        link = url(v, 'link')
                        if not link:
                            raise Error('Include an HTTPS meeting link.')
                    elif action == 'Offer letter':
                        offer = need(v, 'offer', 7000)
                    elif (
                        action in ('Interview completed', 'Interview cancelled')
                        and prev.get('stage') != 'Interview scheduled'
                    ):
                        raise Error('Schedule an interview first.')
                    if action != 'Interview scheduled':
                        link = None
                    if action == 'Interview cancelled':
                        start = None
                    db().execute('DELETE FROM meetings WHERE application_id=?', (aid,))
                    db().execute(
                        'INSERT INTO meetings VALUES(?,?,?,?,?,?)', (aid, start, link, action, offer, stamp)
                    )
                    label = action + (' · ' + start if action == 'Interview scheduled' else '')
                    application_event(db(), aid, label, stamp)
                    db().execute('UPDATE applications SET updated=? WHERE id=?', (stamp, aid))
                    if app.config['MAIL_ENABLED']:
                        queue_email(
                            db(),
                            f'decision:{aid}:{uuid4()}',
                            row['applicant_id'],
                            action,
                            f'{row["title"]} — {label}. Sign in to SmartHire to see the details.',
                        )
                else:
                    raise Error('Choose an interview action.')
            log(uid, action + ' saved')
        return json_response(ok=True)

    def read_resume(user):
        if request.files.get('resume'):
            filename, kind, data = get_upload()
        elif user and user['role'] == 'applicant':
            row = (
                db()
                .execute(
                    'SELECT filename,kind,resume FROM private_resumes WHERE applicant_id=?', (user['id'],)
                )
                .fetchone()
            )
            if not row:
                raise Error('Choose a resume first.')
            filename, kind, data = row['filename'], row['kind'], unlock(row['resume'])
        else:
            raise Error('Choose a resume first.')
        try:
            return filename, extract_text(kind, data)
        except ResumeError as exc:
            raise Error(str(exc), 422) from exc

    @app.post('/api/tools/{tool}')
    def tools(tool):
        user = account()
        role = 'recruiter' if tool in ('description', 'bulk') else 'applicant'
        if user:
            if user['role'] != role or (app.config['MAIL_ENABLED'] and not user['verified']):
                raise Error('Permission denied.', 403)
        else:
            require_demo()
        uid = user['id'] if user else None
        limit('tools-' + tool, uid or request.remote_addr, (120 if tool == 'bulk' else 60) if uid else 30, 600)

        def count(feature):
            if uid:
                with write(db()):
                    consume(db(), uid, feature)

        if tool == 'bulk':
            jid = request.form.get('job', '')
            if uid:
                job = owned_job(db(), jid, uid)
                target = {**dict(job), 'skills': json.loads(job['skills'])}
            else:
                target = dict(
                    title=request.form.get('title', '')[:100],
                    skills=request.form.get('skills', '')[:800].split(',')[:25],
                    description='',
                )
            filename, text = read_resume(user)
            if uid and studio.enabled():
                summary=evidence_review.bulk(db(),app,user,target,text,request.form,consume)
                saved=dict(sealed=base64.b64encode(protect(json_text(summary).encode())).decode())
            else:
                count('Bulk files')
                result = analyze_text(text, target, allow_providers=False)
                summary = {k: result[k] for k in ('matched', 'missing', 'questions', 'score', 'source')}
                saved=summary
            key = str(uuid4())
            created = now()
            if uid:
                with write(db()):
                    owned_job(db(), jid, uid)
                    if studio.enabled() and member(db(),uid)['blind']:
                        raise Error('Blind screening is active.',409)
                    db().execute(
                        'INSERT INTO bulk_review VALUES(?,?,?,?,?,?)',
                        (key, uid, jid, filename, json_text(saved), created),
                    )
                    if member(db(), uid)['blind']:
                        filename = 'File ' + key[:8]
            return json_response(id=key, job_id=jid, label=filename, result=summary, created=created)
        if tool == 'ats':
            _, text = read_resume(user)
            terms = list(
                dict.fromkeys(
                    i.strip()[:65] for i in request.form.get('skills', '')[:1600].split(',') if i.strip()
                )
            )[:25]
            findings = career.compatibility(text, terms)
            if studio.enabled() and uid:
                for key in ("score", "match"):
                    findings.pop(key, None)
            return json_response(findings)
        if request.content_length and request.content_length > 350000:
            raise Error('Shorten your input and try again.', 413)
        v = body()
        if tool == 'description':
            title = need(v, 'title', 100)
            count('Writing drafts')
            return json_response(career.suggest(title))
        if tool == 'answer' and studio.enabled() and uid:
            raise Error('Use your personal API for interview feedback.', 409)
        if tool == 'answer':
            question, answer = need(v, 'question', 800), need(v, 'answer', 5000)
            count('Practice answers')
            return json_response(career.evaluate(question, answer, field(v, 'topic', 200)))
        if tool == 'recommend':
            text = field(v, 'skills', 3000)
            if uid and v.get('include'):
                _, resume = read_resume(user)
                text += ' ' + resume
            jobs = v.get('jobs')
            if not text.strip() or not isinstance(jobs, list) or len(jobs) > 150:
                raise Error('Add skills and choose up to 150 roles.')
            results = []
            for job in jobs:
                if not isinstance(job, dict):
                    raise Error('Check job data.')
                skills = job.get('skills')
                if (
                    not isinstance(skills, list)
                    or len(skills) > 25
                    or any(not isinstance(i, str) or not 0 < len(i) <= 65 for i in skills)
                ):
                    raise Error('Check skills.')
                score, matched, missing, _ = find_evidence(text, skills)
                results.append(
                    dict(id=field(job, 'id', 60), score=score or 0, matched=matched, missing=missing)
                )
            return json_response(results=sorted(results, key=lambda i: -i['score']))
        if tool in ('documents', 'pdf', 'docx'):
            details = {
                k: field(v, k, n)
                for k, n in dict(
                    name=120,
                    contact=220,
                    skills=1000,
                    target=100,
                    work=4500,
                    projects=4000,
                    certifications=1000,
                    achievements=1500,
                    education=1000,
                    summary=1000,
                    motivation=800,
                    company=100,
                ).items()
            }
            general_resume = studio.enabled() and tool in ('pdf', 'docx') and v.get('kind') == 'resume'
            if not details['name'] or not (details['target'] or general_resume):
                raise Error('Enter your name and a target role.')
            if tool == 'documents':
                count('Writing drafts')
            draft = career.documents(details)
            if tool == 'documents':
                return json_response(draft)
            kind = 'resume' if v.get('kind') == 'resume' else 'cover'
            if kind == 'cover' and v.get('cover'):
                draft['cover'] = need(v, 'cover', 10000)
            if tool == 'docx':
                return send_file(career.render_docx(draft,kind,field(v,'theme')),
                    mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                    as_attachment=True, download_name='SmartHire-' + kind + '.docx')
            return send_file(
                career.render_pdf(draft, kind, field(v, 'theme')),
                mimetype='application/pdf',
                as_attachment=True,
                download_name='SmartHire-' + kind + '.pdf',
            )
        raise Error('Tool unavailable.', 404)

    @app.delete('/api/bulk/{key:uuid}')
    def remove_bulk(key: UUID, user: dict = Depends(require('recruiter'))):
        db().execute('DELETE FROM bulk_review WHERE id=? AND owner=?', (str(key), user['id']))
        return json_response(ok=True)

    @app.post('/api/billing')
    def billing(user: dict = Depends(require())):
        import stripe

        uid = user['id']
        if not billing_ready(user['role']):
            raise Error('Online billing is not configured.', 503)
        limit('billing', uid, 8, 3600)
        p = member(db(), uid)
        base = app.config['PUBLIC_URL'] + '/#settings'
        try:
            if p['customer'] and p['subscription']:
                result = stripe.billing_portal.Session.create(
                    api_key=os.environ['STRIPE_SECRET_KEY'], customer=p['customer'], return_url=base
                )
            else:
                tier = field(body(), 'tier', 30) or 'Premium'
                selected = prices(user['role']).get(tier)
                if not selected:
                    raise Error('This checkout is not available.', 409)
                result = stripe.checkout.Session.create(
                    api_key=os.environ['STRIPE_SECRET_KEY'],
                    mode='subscription',
                    success_url=base,
                    cancel_url=base,
                    client_reference_id=uid,
                    customer_email=user['email'],
                    subscription_data={'metadata': {'user': uid}},
                    line_items=[{'price': selected, 'quantity': 1}],
                    idempotency_key='smart-' + uid + '-' + str(int(time.time()) // 900),
                )
        except stripe.StripeError:
            raise Error('The payment service is temporarily unavailable.', 503)
        return json_response(url=result.url)

    @app.post('/api/billing/webhook')
    def webhook():
        import stripe

        if not os.getenv('STRIPE_WEBHOOK_SECRET') or not os.getenv('STRIPE_SECRET_KEY'):
            raise Error('Unavailable.', 404)
        try:
            event = stripe.Webhook.construct_event(
                request.data, request.headers.get('Stripe-Signature', ''), os.environ['STRIPE_WEBHOOK_SECRET']
            )
        except (ValueError, stripe.SignatureVerificationError):
            raise Error('Invalid payment signature.')
        if event.type not in (
            'customer.subscription.created',
            'customer.subscription.updated',
            'customer.subscription.deleted',
        ):
            return Response(status_code=204)
        sub = event.data.object
        uid = sub.metadata.get('user')
        if not uid:
            return Response(status_code=204)
        if event.type != 'customer.subscription.deleted':
            sub = stripe.Subscription.retrieve(sub.id, api_key=os.environ['STRIPE_SECRET_KEY'])
        with write(db()):
            if (
                not db()
                .execute('INSERT OR IGNORE INTO billing_events VALUES(?,?)', (event.id, now()))
                .rowcount
            ):
                return Response(status_code=204)
            user = db().execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
            if not user:
                return Response(status_code=204)
            choices = prices(user['role'])
            tier = next((name for name, price in choices.items()
                         if any(line.price.id == price for line in sub['items'].data)), None)
            if not tier and not (member(db(),uid)['subscription']==sub.id and sub.status=='canceled'):
                return Response(status_code=204)
            if member(db(), uid)['subscription'] not in (sub.id, None):
                return Response(status_code=204)
            active = sub.status in ('active', 'trialing')
            db().execute(
                'UPDATE members SET plan=?,plan_until=NULL,subscription=?,customer=? WHERE user_id=?',
                (
                    tier if active else 'Free',
                    None if sub.status in ('canceled', 'incomplete_expired') else sub.id,
                    sub.customer,
                    uid,
                ),
            )
            log(uid, 'Subscription ' + sub.status)
        return Response(status_code=204)
