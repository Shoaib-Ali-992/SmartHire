"""SmartHire web application and authenticated JSON API."""
from fastapi import Depends
from fastapi.exceptions import RequestValidationError
import contracts

from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import account_access as access
import signup
import account_mail
import io
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from uuid import UUID, uuid4

import click
import identity as auth
import features
import review_jobs
import resume_studio as studio
import workspace_ai
import ai_web, ai_records, ai_providers
from storage import file_key, protect, unlock, scan, snapshot as backup_database
from transport import SmartHire, script_policy, g, json_response, redirect, request, send_file, session
from starlette.exceptions import HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from account_tokens import consume_token, create_token
from coaching import build_coaching
from intelligence import finish_coaching
from db import application_event, connect, initialize, json_text, write
from reports import candidate_report
from screening import MAX_RESUME, ResumeError, analyze_text, extract_text, verify_envelope

STATUSES = ("In review", "Shortlisted", "On hold", "Rejected")
JOB_TYPES = ("Full-time", "Part-time", "Contract", "Internship")
JOB_MODES = ("Hybrid", "Remote", "On-site")
EMAIL = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
ROOT = Path(__file__).resolve().parent
APPLICATION_LIST = """SELECT a.id,a.job_id,a.score,a.status,a.processing,a.applied,a.updated,a.resume_updated,
    a.matched,a.missing,a.issue,a.experience,a.resume_version,length(a.resume)>0 AS has_resume,j.title,u.name,u.email
    FROM applications a JOIN jobs j ON a.job_id=j.id JOIN users u ON a.applicant_id=u.id"""


class ApiError(Exception):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def queue_email(conn, event_id, user_id, subject, body):
    conn.execute(
        "INSERT OR IGNORE INTO outbox (id,user_id,subject,body,next_attempt) VALUES (?,?,?,?,?)",
        (event_id, user_id, subject, body, int(time.time())),
    )


def required_string(body, key, maximum):
    value = body.get(key)
    if not isinstance(value, str) or "\x00" in value or not value.strip() or len(value.strip()) > maximum:
        raise ApiError(f"Enter a valid {key}.")
    return value.strip()


def json_body():
    body = request.payload
    if not isinstance(body, dict):
        raise ApiError("Send a valid request body.")
    return body


def job_json(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "team": row["team"],
        "type": row["type"],
        "mode": row["mode"],
        "description": row["description"],
        "skills": json.loads(row["skills"]),
        "experience": row["experience"],
        "created": row["created"],
        "updated": row["updated"] or row["created"],
        "deadline": row["deadline"],
        "archived": row["archived"],
        "open": accepting(row),
        "accepting": bool(row["open"]),
        "icon": "briefcase",
        "tone": "purple",
    }


def candidate_json(row, is_applicant):
    return {
        "id": row["id"],
        "jobId": row["job_id"],
        "jobTitle": row["title"],
        "name": row["name"],
        "email": None if is_applicant else row["email"],
        "mine": is_applicant,
        "skills": json.loads(row["matched"]),
        "missing": json.loads(row["missing"]),
        "processing": row["processing"],
        "issue": row["issue"],
        "score": row["score"],
        "status": row["status"],
        "experience": row["experience"],
        "applied": row["applied"],
        "tone": "purple",
        "updated": row["updated"] or row["applied"],
        "resumeUpdated": row["resume_updated"] or row["applied"],
        "canDownload": bool(row["has_resume"]),
        "resumeVersion": row["resume_version"],
    }


def accepting(job):
    return bool(
        job["open"] and not job["archived"] and (not job["deadline"] or job["deadline"] >= now()[:10])
    )


def report_response(rows):
    return send_file(
        candidate_report(rows),
        download_name=f"smarthire-candidates-{now()[:10]}.pdf",
        mimetype="application/pdf",
        as_attachment=True,
    )


def get_upload():
    file = request.files.get("resume")
    if file is None:
        raise ApiError("Choose a PDF or DOCX file up to 5 MB.")
    kind = Path(file.filename or "").suffix.lower().lstrip(".")
    data = file.stream.read(MAX_RESUME + 1)
    if not data or len(data) > MAX_RESUME or kind not in ("pdf", "docx"):
        raise ApiError("Choose a PDF or DOCX file up to 5 MB.")
    try:
        verify_envelope(kind, data)
        scan(data, kind)
    except (ValueError, ResumeError) as error:
        raise ApiError(str(error)) from error
    return f"{secure_filename(Path(file.filename).stem)[:75] or 'resume'}.{kind}", kind, data


def create_app(overrides=None):
    app = SmartHire()
    development = os.getenv("SH_DEVELOPMENT") == "1"
    app.config.update(
        SECRET_KEY=os.getenv("SH_SECRET_KEY"),
        DATABASE=os.getenv("SH_DATABASE"),
        SESSION_COOKIE_NAME="smarthire",
        SESSION_COOKIE_SECURE=not development,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_REFRESH_EACH_REQUEST=False,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        MAX_CONTENT_LENGTH=MAX_RESUME + 64 * 1024,
        MAX_FORM_PARTS=20,
        DEMO_ENABLED=os.getenv("SH_DEMO_ENABLED") == "1",
        PREVIEW_EMBED=os.getenv("SH_PREVIEW_EMBED") == "1",
        RECOVERY_MAIL=bool((os.getenv("BREVO_API_KEY") or os.getenv("SH_RECOVERY_MAIL") == "1") and os.getenv("SMTP_FROM")),
        RECRUITER_INVITE=os.getenv("SH_RECRUITER_INVITE", ""),
        MAIL_ENABLED=bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM")),
        PUBLIC_URL=os.getenv("SH_PUBLIC_URL", "").rstrip("/"),
        DOWNLOADS=os.getenv("SH_DOWNLOADS"),
    )
    if overrides:
        app.config.update(overrides)
    # Only offline development and test fixtures can create accounts without email.
    app.config["SIGNUP_OTP"] = (not (development or app.testing) or access.email_ready(app.config)
                                or os.getenv("SH_DEPLOYMENT") == "railway")
    embedded_preview = app.config["DEMO_ENABLED"] and app.config["PREVIEW_EMBED"]
    if embedded_preview:
        app.config.update(
            SESSION_COOKIE_NAME="smarthire_preview",
            SESSION_COOKIE_SAMESITE="None",
            SESSION_COOKIE_PARTITIONED=True,
        )
    if not app.config["SECRET_KEY"] or len(app.config["SECRET_KEY"]) < 32:
        raise RuntimeError("Set SH_SECRET_KEY to a random value of at least 32 characters.")
    if access.email_ready(app.config) and not app.config["PUBLIC_URL"].startswith("https://"):
        raise RuntimeError("Set SH_PUBLIC_URL to the public HTTPS URL when SMTP is configured.")
    if not development and os.getenv("SH_TRUSTED_HOSTS"):
        app.config["TRUSTED_HOSTS"] = os.environ["SH_TRUSTED_HOSTS"].split(",")
    if not app.testing and not str(app.config["DATABASE"]).startswith(("postgres://","postgresql://")):
        raise RuntimeError("Set SH_DATABASE to a PostgreSQL connection URL.")
    file_key()
    initialize(app.config["DATABASE"])
    dummy_hash = generate_password_hash(secrets.token_hex(24))

    def db():
        if "db" not in g:
            g.db = connect(app.config["DATABASE"])
        return g.db

    hashes = script_policy()
    def headers(response):
        if request.is_secure and not development:
            response.headers["Strict-Transport-Security"] = "max-age=15552000"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        allow_frame = embedded_preview and request.path in ("/", "/demo", "/signin")
        if not allow_frame:
            response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(self), geolocation=()"
        frame_policy = "" if allow_frame else "; frame-ancestors 'none'"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' " + hashes + "; "
            "img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'" + frame_policy
        )
        if request.path.startswith(("/api/", "/auth/")) or request.path in ("/", "/demo", "/signin"):
            response.headers["Cache-Control"] = "no-store"
        if request.path == "/signin":
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    app.secure(headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_, error):
        # Never echo a password, verification code, document or provider credential.
        return json_response(error="Check the required fields and try again.", status_code=400)

    @app.exception_handler(ApiError)
    async def api_error(_, error):
        return json_response(error=str(error), status_code=error.code)

    @app.exception_handler(HTTPException)
    async def http_error(_, error):
        return json_response(error=str(error.detail), status_code=error.status_code)

    def check_csrf():
        if request.path == "/api/billing/webhook":
            return
        if request.path.startswith("/api/") and request.method in ("POST", "PATCH", "DELETE"):
            token = session.get("csrf")
            supplied = request.headers.get("X-CSRF-Token", "")
            if not token or not secrets.compare_digest(token.encode(), supplied.encode()):
                raise ApiError("Session expired. Refresh the page and try again.", 403)

    app.router.dependencies.append(Depends(check_csrf))

    def session_digest():
        return sha256(session.get("sid", "").encode()).hexdigest()

    def account():
        if "user" not in g:
            identity = session.get("uid")
            g.user = (
                db()
                .execute(
                    """SELECT u.id,u.name,u.email,u.role,u.auth_version,u.verified,u.created
                   FROM users u JOIN login_sessions s ON s.user_id=u.id
                   WHERE u.id=? AND s.digest=? AND s.expires>? AND u.auth_version=?""",
                    (identity, session_digest(), int(time.time()), session.get("version")),
                )
                .fetchone()
                if identity
                else None
            )
            g.user = auth.resolve(db(), g.user)
            if identity and not g.user:
                session.clear()
        return g.user

    def require_signed_out():
        if account():
            raise ApiError("Sign out before opening another workspace.", 409)

    def require_demo():
        if not app.config["DEMO_ENABLED"]:
            raise ApiError("Not found.", 404)
        require_signed_out()

    def require(role=None):
        def authenticated():
            user = account()
            if user is None:
                raise ApiError("Sign in to continue.", 401)
            current = request.headers.get("X-CSRF-Token")
            if current is not None and not secrets.compare_digest(current.encode(), session["csrf"].encode()):
                raise ApiError("Your sign-in has changed. Refresh this page.", 401)
            if app.config["MAIL_ENABLED"] and not user["verified"]:
                raise ApiError("Verify your email address to use your workspace.", 403)
            if role and user["role"] != role:
                raise ApiError("Your account cannot perform this action.", 403)
            return user
        return authenticated

    def limit(action, identity, maximum, seconds):
        stamp = int(time.time())
        key = sha256(f"{action}\0{identity}".encode()).hexdigest()
        with write(db()):
            db().execute("DELETE FROM rate_limits WHERE expires<=?", (stamp,))
            counter = (
                db()
                .execute(
                    """INSERT INTO rate_limits(bucket,count,expires) VALUES (?,1,?)
                ON CONFLICT(bucket) DO UPDATE SET count=rate_limits.count+1 RETURNING count""",
                    (key, stamp + seconds),
                )
                .fetchone()
            )
        if counter["count"] > maximum:
            raise ApiError("Too many requests. Please try again later.", 429)

    def session_payload(user):
        session.setdefault("csrf", secrets.token_urlsafe(32))
        details = {key: user[key] for key in ("name", "email", "role")} if user else None
        if details:
            details["verified"] = bool(user["verified"]) or not app.config["MAIL_ENABLED"]
        return {
            "apiOnly": studio.enabled(),
            "googleEnabled": auth.google_enabled(),
            "mailEnabled": app.config["MAIL_ENABLED"],
            "user": details,
            "csrf": session["csrf"],
            "demoEnabled": not user and app.config["DEMO_ENABLED"],
            "aiEnabled": ai_providers.external(db()),
            "personalAI": bool(user and ai_web.personal.enabled(app)),
            "workspaceAI": workspace_ai.choice(db(),app) if user and user["role"]=="applicant" else None,
            "recruiterSignup": not user,
            "signupOtp": app.config["SIGNUP_OTP"],
            "pendingSignup": signup.status(db(), session.get("signup")) if not user else None,
            "recoveryEnabled": access.email_ready(app.config),
            "canRetryMail": bool(os.getenv("SH_MAIL_READY")),
            "sourceAvailable": not user and bool(app.config["DOWNLOADS"]),
        }

    def log_in(user):
        session.clear()
        session["uid"] = user["id"]
        session["sid"] = secrets.token_urlsafe(32)
        session["version"] = user["auth_version"]
        stamp = int(time.time())
        with write(db()):
            db().execute("DELETE FROM login_sessions WHERE expires<=?", (stamp,))
            db().execute(
                "INSERT INTO audit VALUES(?,?,?,?)", (str(uuid4()), user["id"], "Signed in", now())
            )
            db().execute(
                "INSERT INTO login_sessions (digest,user_id,expires) VALUES (?,?,?)",
                (
                    session_digest(),
                    user["id"],
                    stamp + int(app.permanent_session_lifetime.total_seconds()),
                ),
            )
        return session_payload(user)

    @app.get("/")
    def index():
        return app.frontend()

    @app.get("/signin")
    def sign_in():
        return app.frontend()

    @app.get("/demo")
    def demo():
        if account():
            return redirect("/")
        return app.frontend() if app.config["DEMO_ENABLED"] else PlainTextResponse("Not found", 404)

    @app.get("/readyz")
    def readiness():
        beat = db().execute("SELECT updated FROM worker_health WHERE id='main'").fetchone()
        ready = bool(beat and time.time() - beat["updated"] < 180)
        return json_response(status="ready" if ready else "waiting",status_code=200 if ready else 503)

    @app.get("/healthz")
    def health():
        db().execute("SELECT 1 FROM users LIMIT 1").fetchone()
        return json_response(status="ok")

    @app.get("/downloads/SmartHire.zip")
    def source():
        download = app.config["DOWNLOADS"]
        if not download or not Path(download).is_file():
            raise ApiError("Source download is unavailable.", 404)
        return send_file(
            download, download_name="SmartHire.zip", mimetype="application/zip", as_attachment=True
        )

    @app.get("/api/session")
    def get_session():
        return json_response(session_payload(account()))

    @app.post("/api/login", dependencies=[Depends(require_signed_out)])
    def login(payload: contracts.Credentials):
        body = payload.model_dump()
        email = required_string(body, "email", 254).lower()
        password = required_password(body, minimum=1)
        limit("login-ip", request.remote_addr or "", 20, 900)
        limit("login-email", email, 10, 900)
        user = db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        good = check_password_hash(user["password_hash"] if user else dummy_hash, password)
        if not user or not good:
            raise ApiError("Email or password is incorrect.", 401)
        return json_response(login_step(user))

    def signup_limits(email):
        if not access.email_ready(app.config):
            raise ApiError("Sign-up email is temporarily unavailable. Please try again later.",503)
        try:
            limit("signup-wait", email, 1, signup.COOLDOWN)
        except ApiError as error:
            raise ApiError("Please wait one minute between code requests for this email.",429) from error
        limit("signup-email", access.canonical(email), 4, 3600)

    @app.get("/api/register/status")
    def registration_status():
        require_signed_out()
        pending = signup.status(db(), session.get("signup"))
        return json_response(pendingSignup=pending)

    @app.post("/api/register/resend")
    def resend_signup():
        require_signed_out()
        limit("signup-resend-ip", request.remote_addr or "", 20, 3600)
        ticket = session.get("signup")
        pending = signup.status(db(), ticket)
        if not pending:
            raise ApiError("Start sign-up again to get a new code.",409)
        signup_limits(pending["email"])
        signup.resend(db(), ticket, ApiError)
        return json_response(pendingSignup=signup.status(db(), ticket), status_code=202)

    @app.post("/api/register/cancel")
    def cancel_signup():
        require_signed_out()
        ticket = session.pop("signup", None)
        if ticket:
            with write(db()):
                db().execute("DELETE FROM pending_signups WHERE id=?", (ticket,))
        return json_response(session_payload(None))

    @app.post("/api/register/verify", dependencies=[Depends(require_signed_out)])
    def verify_signup(payload: contracts.Verification):
        limit("verify-signup-ip", request.remote_addr or "", 40, 900)
        supplied = required_string(payload.model_dump(), "code", 6)
        if not re.fullmatch(r"[0-9]{6}", supplied):
            raise ApiError("Enter a six-digit code.")
        user = signup.complete(db(), session.get("signup"), supplied, app.secret_key, now(), ApiError, queue_email)
        if not user:
            raise ApiError(signup.INVALID)
        return json_response(log_in(user), status_code=201)

    @app.post("/api/register", dependencies=[Depends(require_signed_out)])
    def register(payload: contracts.Registration):
        if app.config.get("RESERVE_SETUP") and first_setup.unused(db()):
            raise ApiError("The operator must complete workspace setup before registration.",403)
        limit("register-ip", request.remote_addr or "", 12, 3600)
        body = payload.model_dump()
        name = required_string(body, "name", 100)
        email = required_string(body, "email", 254).lower()
        password = required_password(body)
        role = body.get("role", "applicant")
        if not EMAIL.fullmatch(email):
            raise ApiError("Enter a valid email address.")
        if role not in ("applicant", "recruiter"):
            raise ApiError("Select a valid role.")
        promoter = access.referrer(db(), body.get("invite", ""), email,
                                   app.config["RECRUITER_INVITE"], ApiError)
        if app.config["SIGNUP_OTP"]:
            signup_limits(email)
            ticket = signup.begin(db(),session.get("signup"),email,role,name,
                                  generate_password_hash(password),promoter,ApiError)
            session["signup"] = ticket
            return json_response(pendingSignup=signup.status(db(), ticket), status_code=202)
        identity = str(uuid4())
        password_hash = generate_password_hash(password)
        try:
            with write(db()):
                db().execute(
                    "INSERT INTO users(id,name,email,password_hash,role,created) VALUES (?,?,?,?,?,?)",
                    (identity, name, email, password_hash, role, now()),
                )
                if promoter:
                    db().execute("INSERT INTO referral_signups VALUES(?,?,'pending')",(identity,promoter))
                if app.config["MAIL_ENABLED"]:
                    send_verification(identity)
        except sqlite3.IntegrityError as error:
            raise ApiError(
                "Unable to register this address. Try signing in or contacting your administrator.", 409
            ) from error
        user = db().execute("SELECT * FROM users WHERE id=?", (identity,)).fetchone()
        return json_response(log_in(user), status_code=201)

    @app.post("/api/logout")
    def logout():
        if session.get("sid"):
            with write(db()):
                db().execute("DELETE FROM login_sessions WHERE digest=?", (session_digest(),))
        session.clear()
        return json_response(session_payload(None))

    def send_verification(user_id):
        stamp = int(time.time())
        token = create_token(db(), user_id, "verify", 86400)
        subject = "Verify your SmartHire email address"
        link = f"{app.config['PUBLIC_URL']}/#verify={token}"
        db().execute(
            "DELETE FROM outbox WHERE user_id=? AND subject=? AND sent_at IS NULL",
            (user_id, subject),
        )
        queue_email(
            db(),
            f"verify:{user_id}:{stamp}:{uuid4()}",
            user_id,
            subject,
            f"{subject} with this link:\n\n{link}\n\nIf you did not request this, you can ignore this email.",
        )

    @app.post("/api/verification/resend")
    def resend_verification():
        user = account()
        if not app.config["MAIL_ENABLED"] or not user:
            raise ApiError("Sign in to request a verification link.", 401)
        if not user["verified"]:
            limit("verify-user", user["id"], 4, 3600)
            with write(db()):
                send_verification(user["id"])
        return json_response(ok=True)

    @app.post("/api/verification")
    def verify_email():
        token = required_string(json_body(), "token", 100)
        limit("verify-ip", request.remote_addr or "", 20, 3600)
        with write(db()):
            identity = consume_token(db(), token, "verify")
            if not identity:
                raise ApiError("This verification link is invalid or has expired.")
            db().execute("UPDATE users SET verified=1 WHERE id=?", (identity,))
            access.verified(db(),identity,app.secret_key)
        if session.get("uid") == identity:
            g.pop("user", None)
        return json_response(session_payload(account()))

    @app.post("/api/password/availability")
    def availability():
        # One provider metadata request at most per two minutes per deployment.
        # No email address or message is supplied, and only the worker contacts Brevo.
        if access.email_ready(app.config):
            return json_response(ready=True)
        flag = os.getenv("SH_MAIL_READY")
        if not flag:
            return json_response(ready=False)
        limit("mail-availability", "worker", 1, 120)
        with open(flag + ".probe", "w", encoding="ascii") as probe:
            probe.write("check")
        return json_response(ready=False,pending=True, status_code=202)

    @app.post("/api/password/request")
    def request_password():
        if not access.email_ready(app.config):
            raise ApiError("Email delivery is not configured. Please contact support.", 503)
        email = required_string(json_body(), "email", 254).lower()
        if not EMAIL.fullmatch(email):
            raise ApiError("Enter a valid email address.")
        limit("reset-ip", request.remote_addr or "", 15, 3600)
        limit("reset-email", email, 4, 3600)
        limit("reset-wait", email, 1, 60)
        with write(db()):
            access.issue(db(),email,queue_email)
        return json_response(ok=True)

    @app.post("/api/password/verify")
    def verify_password_code():
        body = json_body()
        limit("reset-use-ip", request.remote_addr or "", 15, 3600)
        email = required_string(body, "email", 254).lower()
        code = required_string(body, "code", 6)
        if not re.fullmatch("[0-9]{6}", code):
            raise ApiError("Enter the six-digit email code.")
        limit("reset-use-email",email,15,3600)
        with write(db()):
            ticket = access.verify_reset_code(db(), email, code, app.secret_key, session["csrf"])
        if not ticket:
            raise ApiError("The code is invalid or expired. Request a new code after five attempts.")
        return json_response(resetTicket=ticket)

    @app.post("/api/password/reset")
    def reset_password():
        body = json_body()
        ticket = required_string(body, "resetTicket", 43)
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", ticket):
            raise ApiError("Verify your email code first.")
        password = required_password(body)
        limit("reset-save-ip", request.remote_addr or "", 15, 3600)
        password_hash = generate_password_hash(password)
        with write(db()):
            uid = access.redeem_reset(db(), ticket, session["csrf"])
            if uid:
                db().execute(
                    "UPDATE users SET password_hash=?,verified=1,auth_version=auth_version+1 WHERE id=?",
                    (password_hash, uid),
                )
                access.verified(db(),uid,app.secret_key)
                for table in ("account_tokens","session_codes","recovery_codes"):
                    db().execute(f"DELETE FROM {table} WHERE user_id=?", (uid,))
                db().execute("DELETE FROM outbox WHERE user_id=? AND sent_at IS NULL AND substr(id,1,8)='recover:'",(uid,))
                db().execute("DELETE FROM login_sessions WHERE user_id=? OR digest=?", (uid, session_digest()))
                account_mail.password_changed(queue_email, db(), uid, str(uuid4()))
        if not uid:
            raise ApiError("Verification expired. Request a new email code.", 410)
        session.clear()
        return json_response(session_payload(None))

    @app.get("/api/workspace")
    def get_workspace(user: dict = Depends(require())):
        if user["role"] == "admin":
            return json_response(jobs=[], candidates=[])
        recruiter = user["role"] == "recruiter"
        if recruiter:
            jobs = (
                db()
                .execute("SELECT * FROM jobs WHERE owner=? ORDER BY created DESC", (user["id"],))
                .fetchall()
            )
            condition = "j.owner=?"
        else:
            jobs = (
                db()
                .execute(
                    """SELECT j.* FROM jobs j
                WHERE (NOT EXISTS (SELECT 1 FROM job_controls b WHERE b.job_id=j.id AND b.blocked=1)
                AND NOT EXISTS (SELECT 1 FROM members m WHERE m.user_id=j.owner AND m.suspended=1) AND j.open=1 AND j.archived IS NULL AND (j.deadline IS NULL OR j.deadline>=?)) OR EXISTS
                (SELECT 1 FROM applications a WHERE a.job_id=j.id AND a.applicant_id=?) ORDER BY j.created DESC""",
                    (now()[:10], user["id"]),
                )
                .fetchall()
            )
            condition = "a.applicant_id=?"
        candidates = (
            db()
            .execute(
                APPLICATION_LIST + " WHERE " + condition + " ORDER BY a.applied DESC",
                (user["id"],),
            )
            .fetchall()
        )
        data = {
            "jobs": [job_json(row) for row in jobs],
            "candidates": [candidate_json(row, not recruiter) for row in candidates],
        }
        if studio.enabled():
            for item in data["candidates"]:
                item.update(score=None,skills=[],missing=[])
        if recruiter and auth.member(db(), user["id"])["blind"]:
            for row in data["candidates"]:
                row.update(name="Candidate " + row["id"][:8], email=None, canDownload=False)
        elif recruiter and studio.enabled():
            import evidence_review
            evidence_review.annotate(db(),user["id"],data["candidates"])
        if not recruiter:
            data["workspaceAI"] = workspace_ai.choice(db(),app)
            saved = (
                db()
                .execute(
                    "SELECT revision,filename,uploaded,length(resume) AS size FROM private_resumes WHERE applicant_id=?",
                    (user["id"],),
                )
                .fetchone()
            )
            data["savedResume"] = dict(saved) if saved else None
            if saved:
                review = (
                    db()
                    .execute(
                        """SELECT id,processing,target,issue,updated,result,
                               (SELECT COUNT(*) FROM review_steps WHERE review_id=private_reviews.id) AS completed
                               FROM private_reviews
                       WHERE applicant_id=? AND revision=?""",
                        (user["id"], saved["revision"]),
                    )
                    .fetchone()
                )
                if review:
                    job = db().execute("""SELECT status FROM review_jobs WHERE review_id=?
                        UNION ALL SELECT 'Ready' AS status FROM review_reports WHERE review_id=?""",
                        (review["id"],review["id"])).fetchone()
                    # Only this applicant's current revision. Keep report text out of workspace polls.
                    summary = dict(review)
                    report = summary.pop("result")
                    if report and review["processing"] == "Ready":
                        metadata = json.loads(report)
                        if not studio.enabled() or metadata.get("apiOnly") and job and job["status"] == "Ready":
                            summary["writingScore"] = metadata.get("coaching", {}).get("rating", {}).get("score")
                    data["savedResume"]["review"] = {
                        "automatic": job["status"] if job else None,
                        **summary,
                        "target": json.loads(review["target"]),
                    }
        return json_response(data)

    @app.post("/api/me/resume")
    def save_private_resume(user: dict = Depends(require("applicant"))):
        limit("resume-user", user["id"], 15, 3600)
        source = request.form.get("application")
        if not source:
            filename, kind, data = get_upload()
            if studio.enabled():
                try:
                    extract_text(kind, data)
                except ResumeError as exc:
                    raise ApiError(str(exc)) from None
        previous = request.form.get("previous", "")
        revision = str(uuid4())
        with write(db()):
            current = (
                db()
                .execute("SELECT revision FROM private_resumes WHERE applicant_id=?", (user["id"],))
                .fetchone()
            )
            if previous != (current["revision"] if current else ""):
                raise ApiError("Your saved resume changed. Refresh the page before replacing it.", 409)
            if source:
                submitted = db().execute(
                    """SELECT a.kind,a.filename,a.resume,a.job_snapshot,a.resume_version FROM applications a
                    LEFT JOIN job_controls b ON b.job_id=a.job_id
                    WHERE a.id=? AND a.applicant_id=? AND length(a.resume)>0 AND COALESCE(b.blocked,0)=0""",
                    (source, user["id"]),
                ).fetchone()
                if not submitted or not submitted["job_snapshot"]:
                    raise ApiError("This submission is no longer available.", 404)
                if str(submitted["resume_version"]) != request.form.get("version"):
                    raise ApiError("The submitted file has changed. Refresh the page.", 409)
                filename, kind = submitted["filename"], submitted["kind"]
                data = unlock(bytes(submitted["resume"]))
                target = json.loads(submitted["job_snapshot"])
            features.archive_rating(db(), user["id"])
            if current:
                db().execute(
                    "INSERT INTO ai_versions(owner,revision,uploaded,kind) SELECT applicant_id,revision,uploaded,kind FROM private_resumes WHERE applicant_id=?",
                    (user["id"],),
                )
                db().execute("DELETE FROM ai_results WHERE private_owner=?", (user["id"],))
            db().execute(
                """INSERT INTO private_resumes (applicant_id,revision,filename,kind,resume,uploaded)
                   VALUES (?,?,?,?,?,?) ON CONFLICT(applicant_id) DO UPDATE SET revision=excluded.revision,
                   filename=excluded.filename,kind=excluded.kind,resume=excluded.resume,uploaded=excluded.uploaded""",
                (user["id"], revision, filename, kind, protect(data), now()),
            )
            db().execute("DELETE FROM private_reviews WHERE applicant_id=?", (user["id"],))
            if source:
                if not studio.enabled():
                    schedule_review(user["id"], revision, target)
            elif "target" in request.form:
                try:
                    target = review_target(json.loads(request.form["target"]))
                except ValueError as error:
                    raise ApiError("Choose a valid review target.") from error
                review_id = schedule_review(user["id"], revision, target)
                review_jobs.schedule(db(), app, user, review_id, request.form)
        return json_response(revision=revision, status_code=201)

    def private_resume(user, revision):
        saved = (
            db()
            .execute(
                "SELECT filename,kind,resume FROM private_resumes WHERE applicant_id=? AND revision=?",
                (user["id"], str(revision)),
            )
            .fetchone()
        )
        if not saved:
            raise ApiError("Saved resume unavailable. Refresh and choose a resume again.", 404)
        return {**dict(saved), "resume": unlock(saved["resume"])}

    @app.get("/api/me/resume/{revision:uuid}")
    def download_private_resume(revision: UUID, user: dict = Depends(require("applicant"))):
        saved = private_resume(user, revision)
        return send_file(
            io.BytesIO(saved["resume"]),
            mimetype="application/octet-stream",
            download_name=saved["filename"],
            as_attachment=True,
        )

    @app.delete("/api/me/resume/{revision:uuid}")
    def delete_private_resume(revision: UUID, user: dict = Depends(require("applicant"))):
        with write(db()):
            db().execute("DELETE FROM past_reviews WHERE user_id=?", (user["id"],))
            deleted = (
                db()
                .execute(
                    "DELETE FROM private_resumes WHERE applicant_id=? AND revision=?",
                    (user["id"], str(revision)),
                )
                .rowcount
            )
            if not deleted:
                raise ApiError("Saved resume unavailable. Refresh the page.", 404)
        return json_response(ok=True)

    def review_target(body):
        if not isinstance(body, dict):
            raise ApiError("Choose a review target.")
        if body.get("jobId"):
            job_id = required_string(body, "jobId", 50)
            row = db().execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not row or not accepting(row) or features.blocked(db(), row):
                raise ApiError("This job is no longer open. Choose another role.", 409)
            return {
                "title": row["title"],
                "job_id": row["id"],
                "skills": json.loads(row["skills"]),
                "description": row["description"],
                "experience": row["experience"],
            }
        skills = body.get("skills", [])
        if (
            not isinstance(skills, list)
            or len(skills) > 25
            or any(not isinstance(item, str) or not 1 <= len(item.strip()) <= 65 for item in skills)
        ):
            raise ApiError("Use up to 25 skills of at most 65 characters each.")
        skills = list({item.strip().casefold(): item.strip() for item in skills}.values())
        if skills or (studio.enabled() and body.get("title")):
            title = required_string(body, "title", 100)
        elif body.get("title"):
            raise ApiError("Add at least one required skill for this role.")
        else:
            title = "General resume review"
        description = body.get("description", "")
        if not isinstance(description, str) or len(description) > 4500:
            raise ApiError("Use a job description of up to 4,500 characters.")
        return {"title": title, "skills": skills, "description": description.strip()}

    def schedule_review(user_id, revision, target):
        target = json_text(target)
        existing = (
            db()
            .execute(
                "SELECT id,processing,result FROM private_reviews WHERE applicant_id=? AND revision=? AND target=?",
                (user_id, revision, target),
            )
            .fetchone()
        )
        if existing and existing["processing"] != "Needs attention":
            if not studio.enabled() or existing["processing"] != "Ready" or json.loads(existing["result"]).get("apiOnly"):
                return existing["id"]
        features.consume(db(), user_id, "Reviews")
        review_id = str(uuid4())
        db().execute("DELETE FROM private_reviews WHERE applicant_id=?", (user_id,))
        db().execute(
            "INSERT INTO private_reviews (applicant_id,id,revision,target,updated) VALUES (?,?,?,?,?)",
            (user_id, review_id, revision, target, now()),
        )
        return review_id

    @app.post("/api/me/resume/{revision:uuid}/review")
    def review_saved(revision: UUID, user: dict = Depends(require("applicant"))):
        limit("review-user", user["id"], 15, 3600)
        with write(db()):
            private_resume(user, revision)
            body = json_body()
            identity = schedule_review(user["id"], str(revision), review_target(body))
            review_jobs.schedule(db(), app, user, identity, body)
        return json_response(id=identity, status_code=202)

    @app.get("/api/me/reviews/{review_id:uuid}")
    def get_review(review_id: UUID, user: dict = Depends(require("applicant"))):
        row = (
            db()
            .execute(
                """SELECT r.result,r.processing,r.target,r.revision FROM private_reviews r JOIN private_resumes p
               ON r.applicant_id=p.applicant_id AND p.revision=r.revision WHERE r.applicant_id=? AND r.id=?""",
                (user["id"], str(review_id)),
            )
            .fetchone()
        )
        if not row:
            raise ApiError("This review is unavailable.", 404)
        if row["processing"] != "Ready":
            raise ApiError("This review is not ready yet.", 409)
        report = json.loads(row["result"])
        if studio.enabled():
            detail = studio.read_report(db(), user["id"], str(review_id))
            if not detail:
                raise ApiError("No completed API review for this file. Run an AI review first.", 409)
            from screening import resume_name, EMAIL, phone_numbers
            file = private_resume(user, row["revision"])
            raw = extract_text(file["kind"], file["resume"])
            report = dict(studio=detail, ats=report.get("ats", {}), matched=report.get("ats", {}).get("matched", []),
                          profile=dict(name=resume_name(raw,user["name"]), emails=EMAIL.findall(raw)[:2],
                                       phones=phone_numbers(raw)[:2]))
        # Older reviews lack the checklist. Never substitute a newer resume or overwrite a saved review.
        if "ats" not in report:
            from career import compatibility
            file = db().execute(
                "SELECT kind,resume FROM private_resumes WHERE applicant_id=? AND revision=?",
                (user["id"], row["revision"]),
            ).fetchone()
            if file:
                try:
                    text = extract_text(file["kind"], unlock(bytes(file["resume"])))
                    report["ats"] = compatibility(text, json.loads(row["target"])["skills"], preview=False)
                except ResumeError:
                    pass  # A previously saved review remains readable if extraction fails.
        report["completedSteps"] = [r["step"] for r in db().execute(
            "SELECT step FROM review_steps WHERE review_id=? ORDER BY step", (str(review_id),)).fetchall()]
        return json_response(report)

    @app.post("/api/me/reviews/{review_id:uuid}/progress")
    def review_progress(review_id: UUID, payload: contracts.Progress, user: dict = Depends(require("applicant"))):
        rid = str(review_id)
        step, done = payload.step, payload.done
        if step not in ("gap","evidence","presentation","practice","followup","verify") or type(done) is not bool:
            raise ApiError("Choose a valid review step.")
        limit("review-progress",user["id"],120,600)
        with write(db()):
            if not db().execute("""SELECT 1 FROM private_reviews r JOIN private_resumes p
                    ON p.applicant_id=r.applicant_id AND p.revision=r.revision
                    WHERE r.id=? AND r.applicant_id=? AND r.processing='Ready'""",
                    (rid,user["id"])).fetchone():
                raise ApiError("This review is unavailable.",404)
            if done:
                db().execute("INSERT INTO review_steps VALUES(?,?,?) ON CONFLICT(review_id,step) DO NOTHING",
                             (rid,step,now()))
            else:
                db().execute("DELETE FROM review_steps WHERE review_id=? AND step=?", (rid,step))
            saved = db().execute("SELECT step FROM review_steps WHERE review_id=? ORDER BY step", (rid,)).fetchall()
        return json_response(completedSteps=[r["step"] for r in saved])

    @app.post("/api/demo/review")
    def demo_review():
        require_demo()
        limit("demo-upload", request.remote_addr or "", 12, 3600)
        filename, kind, data = get_upload()
        try:
            settings = json.loads(request.form.get("target", "{}"))
        except ValueError as error:
            raise ApiError("Choose a valid target.") from error
        if not isinstance(settings, dict) or "jobId" in settings:
            raise ApiError("Choose a demo role.")
        target = review_target(settings)
        try:
            text = extract_text(kind, data)
        except ResumeError as error:
            raise ApiError(str(error), 422) from error
        from career import compatibility
        result = analyze_text(text, target, allow_providers=False)
        result["ats"] = compatibility(text, target["skills"], preview=False)
        result.pop("questions", None)
        return json_response(result=result, target=target, filename=filename, size=len(data), id=str(uuid4()))

    @app.post("/api/jobs")
    def create_job(payload: contracts.Posting, user: dict = Depends(require("recruiter"))):
        details = job_details(payload.model_dump())
        identity = str(uuid4())
        stamp = now()
        with write(db()):
            db().execute(
                """INSERT INTO jobs
                (id,owner,title,team,type,mode,description,skills,experience,open,deadline,created,updated)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (identity, user["id"], *details, stamp, stamp),
            )
        return json_response(id=identity, status_code=201)

    @app.patch("/api/jobs/{job_id:uuid}")
    def update_job(job_id: UUID, payload: contracts.Posting, user: dict = Depends(require("recruiter"))):
        details = job_details(payload.model_dump())
        with write(db()):
            row = owned_job(db(), str(job_id), user["id"])
            if row["archived"]:
                raise ApiError("Restore this posting before editing it.", 409)
            db().execute(
                """UPDATE jobs SET title=?,team=?,type=?,mode=?,description=?,skills=?,
                experience=?,open=?,deadline=?,updated=? WHERE id=?""",
                (*details, now(), str(job_id)),
            )
        return json_response(ok=True)

    @app.post("/api/jobs/{job_id:uuid}/archive")
    def archive_job(job_id: UUID, payload: contracts.Publication, user: dict = Depends(require("recruiter"))):
        archived = payload.archived
        if type(archived) is not bool:
            raise ApiError("Choose whether to archive or restore this posting.")
        stamp = now()
        with write(db()):
            row = owned_job(db(), str(job_id), user["id"])
            if bool(row["archived"]) != archived:
                db().execute(
                    "UPDATE jobs SET archived=?,open=0,updated=? WHERE id=?",
                    (stamp if archived else None, stamp, str(job_id)),
                )
        return json_response(ok=True)

    @app.delete("/api/jobs/{job_id:uuid}")
    def delete_job(job_id: UUID, user: dict = Depends(require("recruiter"))):
        with write(db()):
            identity = str(job_id)
            owned_job(db(), identity, user["id"])
            if db().execute("SELECT 1 FROM applications WHERE job_id=? LIMIT 1", (identity,)).fetchone():
                raise ApiError("Archive this job to keep its application history.", 409)
            db().execute("DELETE FROM jobs WHERE id=?", (identity,))
        return json_response(ok=True)

    @app.post("/api/jobs/{job_id:uuid}/applications")
    def submit(job_id: UUID, user: dict = Depends(require("applicant"))):
        limit("apply-user", user["id"], 15, 3600)
        years = request.form.get("experience", "")
        if years and (not re.fullmatch(r"[0-9]{1,2}", years) or int(years) > 70):
            raise ApiError("Enter relevant experience in whole years from 0 to 70.")
        experience = int(years) if years else None
        revision = request.form.get("savedResume")
        if revision and "resume" in request.files:
            raise ApiError("Choose either a saved resume or a new upload.")
        if not revision:
            filename, kind, data = get_upload()
        identity = str(uuid4())
        stamp = now()
        with write(db()):
            job = db().execute("SELECT * FROM jobs WHERE id=?", (str(job_id),)).fetchone()
            if not job or not accepting(job) or features.blocked(db(), job):
                raise ApiError("This job is no longer accepting applications.", 409)
            previous = (
                db()
                .execute(
                    "SELECT id FROM applications WHERE job_id=? AND applicant_id=?",
                    (str(job_id), user["id"]),
                )
                .fetchone()
            )
            if previous:
                raise ApiError("You’ve already applied for this job.", 409)
            if revision:
                # Copy the explicitly selected revision. Changes to the private file stay private.
                saved = private_resume(user, revision)
                filename, kind, data = saved["filename"], saved["kind"], saved["resume"]
            snapshot = json_text(
                {
                    "title": job["title"],
                    "description": job["description"],
                    "experience": job["experience"],
                    "skills": json.loads(job["skills"]),
                }
            )
            db().execute(
                """INSERT INTO applications
                (id,job_id,applicant_id,filename,kind,resume,criteria,job_snapshot,experience,applied,updated,resume_updated)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    identity,
                    job["id"],
                    user["id"],
                    filename,
                    kind,
                    protect(data),
                    job["skills"],
                    snapshot,
                    experience,
                    stamp,
                    stamp,
                    stamp,
                ),
            )
            application_event(db(), identity, "Application submitted", stamp)
            if app.config["MAIL_ENABLED"]:
                queue_email(
                    db(),
                    "received:" + identity,
                    user["id"],
                    "Application received",
                    f"Your application for {job['title']} was received. Sign in to SmartHire for updates.",
                )
        return json_response(id=identity, status_code=202)

    @app.get("/api/applications/{application_id:uuid}")
    def application_details(application_id: UUID, user: dict = Depends(require())):
        identity = str(application_id)
        row = accessible_application(db(), identity, user, include_analysis=True)
        events = (
            db()
            .execute(
                "SELECT label,occurred FROM application_events WHERE application_id=? ORDER BY id",
                (identity,),
            )
            .fetchall()
        )
        timeline = [dict(event) for event in events]
        if not timeline or timeline[0]["label"] != "Application submitted":
            timeline.insert(0, {"label": "Application submitted", "occurred": row["applied"]})
        if studio.enabled():
            hidden=user["role"]=="recruiter" and auth.member(db(), user["id"])["blind"]
            return json_response(profile={},evidence={},feedback=None,insights={},interview=None,
                           questions=[],coaching=None,source=None,timeline=timeline,
                           filename="Hidden" if hidden else row["filename"])
        profile = json.loads(row["profile"] or "{}")
        evidence = json.loads(row["evidence"] or "{}")
        questions = json.loads(row["questions"] or "[]")
        coaching = None
        if not studio.enabled() and user["role"] == "applicant" and row["processing"] == "Ready":
            if row["coaching"]:
                coaching = json.loads(row["coaching"])
            else:
                matched = json.loads(row["matched"])
                missing = json.loads(row["missing"])
                job = (
                    json.loads(row["job_snapshot"])
                    if row["job_snapshot"]
                    else {
                        "title": row["title"],
                        "skills": matched + missing,
                    }
                )
                coaching = build_coaching(job, profile, matched, missing, evidence, [])
                finish_coaching(job, profile, coaching, json.loads(row["insights"] or "{}"))
        reviewer = user["role"] == "recruiter"
        target = (
            json.loads(row["job_snapshot"])
            if row["job_snapshot"]
            else {
                "title": row["title"],
                "skills": json.loads(row["matched"]) + json.loads(row["missing"]),
            }
        )
        if reviewer and auth.member(db(), user["id"])["blind"]:
            return json_response(
                profile={"skills": json.loads(row["matched"])},
                evidence={},
                feedback=None,
                insights={},
                interview={"skills": target["skills"], "title": target["title"], "probes": []}
                if row["processing"] == "Ready"
                else None,
                questions=[],
                coaching=None,
                source=row["analysis_source"],
                timeline=timeline,
                filename="Hidden",
            )
        return json_response(
            profile=profile,
            evidence=evidence,
            feedback=None if reviewer else row["feedback"],
            insights=json.loads(row["insights"] or "{}"),
            interview={"skills": target["skills"], "title": target["title"], "probes": questions}
            if reviewer and row["processing"] == "Ready"
            else None,
            questions=questions if reviewer and row["status"] == "Shortlisted" else [],
            coaching=coaching,
            source=row["analysis_source"],
            timeline=timeline,
            filename=row["filename"],
        )

    @app.get("/api/applications/{application_id:uuid}/resume")
    def download_resume(application_id: UUID, user: dict = Depends(require())):
        row = accessible_application(db(), str(application_id), user, include_resume=True)
        if user["role"] == "recruiter" and auth.member(db(), user["id"])["blind"]:
            raise ApiError("Turn off blind screening to access personal information.", 403)
        if not row["resume"]:
            raise ApiError("This resume is no longer available.", 404)
        return send_file(
            io.BytesIO(unlock(row["resume"])),
            mimetype="application/octet-stream",
            download_name=row["filename"],
            as_attachment=True,
        )

    @app.patch("/api/applications/{application_id:uuid}/resume")
    def replace_resume(application_id: UUID, user: dict = Depends(require("applicant"))):
        limit("apply-user", user["id"], 15, 3600)
        filename, kind, data = get_upload()
        identity = str(application_id)
        stamp = now()
        with write(db()):
            row = accessible_application(db(), identity, user)
            if row["processing"] != "Needs attention" or row["status"] not in ("In review", "On hold"):
                raise ApiError(
                    "You can replace a resume that needs manual review while the application is still under review.",
                    409,
                )
            db().execute(
                """UPDATE applications SET filename=?,kind=?,resume=?,processing='Queued',resume_version=resume_version+1,
                issue=NULL,coaching=NULL,updated=?,resume_updated=? WHERE id=?""",
                (filename, kind, protect(data), stamp, stamp, identity),
            )
            db().execute("DELETE FROM ai_results WHERE application_id=?", (identity,))
            application_event(db(), identity, "Replacement resume uploaded", stamp)
        return json_response(ok=True, status_code=202)

    @app.patch("/api/applications/{application_id:uuid}")
    def decide(application_id: UUID, payload: contracts.Decision, user: dict = Depends(require("recruiter"))):
        status, previous = payload.status, payload.previous
        if status not in STATUSES or previous not in STATUSES:
            raise ApiError("Choose a valid application status.")
        identity = str(application_id)
        with write(db()):
            row = accessible_application(db(), identity, user)
            if row["status"] != previous:
                raise ApiError("The status changed in another session. Refresh and review it again.", 409)
            if row["status"] != status:
                stamp = now()
                db().execute(
                    "UPDATE applications SET status=?,updated=? WHERE id=?", (status, stamp, identity)
                )
                if status != "Shortlisted":
                    db().execute("DELETE FROM meetings WHERE application_id=?", (identity,))
                application_event(db(), identity, f"Status changed to {status.lower()}", stamp)
                if app.config["MAIL_ENABLED"] and status in ("Shortlisted", "Rejected"):
                    queue_email(
                        db(),
                        f"decision:{identity}:{uuid4()}",
                        row["applicant_id"],
                        "Application update",
                        f"Your application for {row['title']} was marked {status.lower()}. Sign in to SmartHire for details.",
                    )
        return json_response(ok=True)

    @app.delete("/api/applications/{application_id:uuid}")
    def withdraw(application_id: UUID, user: dict = Depends(require("applicant"))):
        identity = str(application_id)
        with write(db()):
            accessible_application(db(), identity, user)
            db().execute(
                "DELETE FROM outbox WHERE (id=? OR id LIKE ?) AND sent_at IS NULL",
                ("received:" + identity, f"decision:{identity}:%"),
            )
            db().execute("DELETE FROM applications WHERE id=?", (identity,))
        return json_response(ok=True)

    @app.post("/api/resume")
    def demo_extract():
        require_demo()
        limit("demo-upload", request.remote_addr or "", 12, 3600)
        _, kind, data = get_upload()
        try:
            job = json.loads(request.form.get("job", "null"))
        except ValueError as error:
            raise ApiError("Choose an open job before applying.") from error
        if not isinstance(job, dict):
            raise ApiError("Choose an open job before applying.")
        title, _, _, _, description, skills, experience, _, _ = job_details(job)
        name = required_string(request.form, "name", 100)
        try:
            text = extract_text(kind, data)
        except ResumeError as error:
            raise ApiError(str(error), 422) from error
        result = analyze_text(
            text,
            {
                "title": title,
                "description": description,
                "experience": experience,
                "skills": json.loads(skills),
            },
            name,
            allow_providers=False,
        )
        result.pop("questions", None)
        return json_response(result)

    @app.get("/demo/sample-resume.pdf")
    def sample_resume():
        require_demo()
        return FileResponse(ROOT/"static/samples/sample-resume.pdf")

    @app.post("/api/demo/coaching")
    def demo_coaching():
        require_demo()
        limit("demo-coaching", request.remote_addr or "", 30, 3600)
        payload = json_body()
        title = required_string(payload, "title", 100)

        def excerpts(values, count, length):
            if not isinstance(values, list):
                return []
            return [
                value.strip()[:length]
                for value in values[:count]
                if isinstance(value, str) and value.strip()
            ]

        profile_fields = payload.get("profile")
        profile = (
            {
                name: excerpts(profile_fields.get(name), 12, 280)
                for name in ("skills", "education", "experience", "projects")
            }
            if isinstance(profile_fields, dict)
            else {}
        )
        matched = excerpts(payload.get("matched"), 25, 65)
        missing = excerpts(payload.get("missing"), 25, 65)
        evidence_fields = payload.get("evidence")
        evidence = (
            {
                skill: evidence_fields[skill][:180]
                for skill in matched
                if isinstance(evidence_fields.get(skill), str)
            }
            if isinstance(evidence_fields, dict)
            else {}
        )
        questions = excerpts(payload.get("questions"), 3, 420)
        job = {"title": title, "skills": matched + missing}
        return json_response(coaching=build_coaching(job, profile, matched, missing, evidence, questions))

    @app.post("/api/reports/pdf")
    def export_report(user: dict = Depends(require("recruiter"))):
        if auth.member(db(), user["id"])["blind"]:
            raise ApiError("Exports are disabled in blind mode.", 403)
        ids = json_body().get("ids")
        if not isinstance(ids, list) or not 1 <= len(ids) <= 5000:
            raise ApiError("Select between 1 and 5,000 applications to export.")
        try:
            identifiers = list(dict.fromkeys(str(UUID(item)) for item in ids if isinstance(item, str)))
        except ValueError as error:
            raise ApiError("The candidate list is invalid.") from error
        if len(identifiers) != len(ids):
            raise ApiError("The candidate list is invalid.")
        limit("reports-user", user["id"], 30, 3600)
        rows = db().execute(APPLICATION_LIST + " WHERE j.owner=?", (user["id"],)).fetchall()
        owned = {row["id"]: candidate_json(row, False) for row in rows}
        if any(identity not in owned for identity in identifiers):
            raise ApiError("An application in this report is no longer available.", 404)
        return report_response([owned[identity] for identity in identifiers])

    @app.post("/api/demo/reports/pdf")
    def export_demo_report():
        require_demo()
        limit("demo-report", request.remote_addr or "", 20, 3600)
        payload = json_body().get("rows")
        if not isinstance(payload, list) or not 1 <= len(payload) <= 100:
            raise ApiError("Choose between 1 and 100 sample candidates.")
        rows = []
        for row in payload:
            if not isinstance(row, dict) or row.get("status") not in STATUSES:
                raise ApiError("The candidate list is invalid.")
            item = {
                key: required_string(row, key, maximum)
                for key, maximum in {
                    "name": 100,
                    "jobTitle": 100,
                    "status": 25,
                    "applied": 40,
                }.items()
            }
            score = row.get("score")
            item["score"] = score if type(score) is int and 0 <= score <= 100 else None
            item["processing"] = "Unscored"
            for key in ("skills", "missing"):
                values = row.get(key)
                item[key] = (
                    [value[:65] for value in values[:25] if isinstance(value, str)]
                    if isinstance(values, list)
                    else []
                )
            rows.append(item)
        return report_response(rows)

    @app.cli.command("set-password")
    @click.argument("email")
    @click.password_option()
    def set_password(email, password):
        """Set an account password and invalidate its current sessions."""
        if not 12 <= len(password) <= 128:
            raise click.ClickException("Use 12 to 128 characters.")
        with write(db()):
            updated = (
                db()
                .execute(
                    "UPDATE users SET password_hash=?, auth_version=auth_version+1 WHERE email=?",
                    (generate_password_hash(password), email.strip().lower()),
                )
                .rowcount
            )
            if not updated:
                raise click.ClickException("Account not found.")
            db().execute(
                "DELETE FROM login_sessions WHERE user_id IN (SELECT id FROM users WHERE email=?)",
                (email.strip().lower(),),
            )
        click.echo("Password updated and other sessions revoked.")

    @app.cli.command("ai-usage")
    def ai_usage():
        """Show provider request attempts for the current UTC day without logging resumes or keys."""
        current = int(time.time())
        click.echo("External assistance " + ("enabled" if ai_providers.external(db()) else "disabled"))
        click.echo("Configured daily attempts per provider " + os.getenv("SH_AI_DAILY_LIMIT", "50"))
        for row in db().execute("SELECT * FROM ai_usage ORDER BY provider"):
            calls = row["calls"] if row["day"] == current // 86400 else 0
            wait = max(0, row["blocked_until"] - current)
            click.echo(f"{row['provider']}  |  {calls} attempts today  |  cooldown {wait}s")

    @app.cli.command("backup")
    @click.argument("destination", type=click.Path(path_type=Path))
    def backup(destination):
        """Write a database backup to a new file."""
        if destination.exists():
            raise click.ClickException("Choose a backup destination that does not exist.")
        backup_database(db(), app.config["DATABASE"], destination)
        click.echo(f"Backup written to {destination}.")

    login_step = auth.setup(
        app, db, account, require, limit, log_in, now, queue_email, ApiError, json_body, EMAIL
    )
    import first_setup

    first_setup.setup(app, db, account, limit)
    ai_web.setup(app, db, account, require, limit)
    features.setup(app, db, require, account, limit, require_demo)
    return app


def required_password(body, minimum=12):
    password = body.get("password")
    if not isinstance(password, str) or not minimum <= len(password) <= 128:
        raise ApiError(f"Use a password with {minimum} to 128 characters.")
    return password


def owned_job(conn, identity, owner):
    job = conn.execute("SELECT * FROM jobs WHERE id=? AND owner=?", (identity, owner)).fetchone()
    if not job:
        raise ApiError("Job posting not found.", 404)
    return job


def job_details(body):
    title = required_string(body, "title", 100)
    team = required_string(body, "team", 80)
    description = required_string(body, "description", 1500)
    kind, mode = body.get("type"), body.get("mode")
    experience, is_open = body.get("experience"), body.get("open")
    skills = body.get("skills")
    deadline = body.get("deadline") or None
    if deadline is not None:
        try:
            if not isinstance(deadline, str) or date.fromisoformat(deadline).isoformat() != deadline:
                raise ValueError()
        except ValueError as error:
            raise ApiError("Enter a valid application deadline.") from error
    if kind not in JOB_TYPES or mode not in JOB_MODES:
        raise ApiError("Choose a valid employment type and work arrangement.")
    if type(experience) is not int or not 0 <= experience <= 70 or type(is_open) is not bool:
        raise ApiError("Choose a valid experience requirement and posting status.")
    if (
        not isinstance(skills, list)
        or not 1 <= len(skills) <= 25
        or any(not isinstance(skill, str) or not 1 <= len(skill.strip()) <= 65 for skill in skills)
    ):
        raise ApiError("Enter between 1 and 25 required skills, each up to 65 characters.")
    unique = list({skill.strip().casefold(): skill.strip() for skill in skills}.values())
    return title, team, kind, mode, description, json_text(unique), experience, int(is_open), deadline


def accessible_application(conn, identity, user, *, include_resume=False, include_analysis=False):
    if user["role"] == "admin":
        raise ApiError("Access denied.", 403)
    owner = "j.owner" if user["role"] == "recruiter" else "a.applicant_id"
    resume = ",a.resume,a.filename" if include_resume else ""
    analysis = (
        ",a.profile,a.evidence,a.feedback,a.questions,a.analysis_source,a.applied,a.filename,"
        "a.coaching,a.job_snapshot,a.matched,a.missing,a.insights"
        if include_analysis
        else ""
    )
    row = conn.execute(
        "SELECT a.status,a.processing,a.applicant_id,j.title"
        + resume
        + analysis
        + " FROM applications a JOIN jobs j ON a.job_id=j.id WHERE a.id=? AND "
        + owner
        + "=?",
        (identity, user["id"]),
    ).fetchone()
    if not row:
        raise ApiError("Application not found.", 404)
    return row
