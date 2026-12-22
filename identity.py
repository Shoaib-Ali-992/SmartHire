"""Account controls. OTP values never appear in an API response or log."""
from fastapi import Depends
from uuid import UUID

import os
import time
from hashlib import sha256
import secrets
import hmac
from urllib.parse import urlencode
from uuid import uuid4
import click
import account_access as access
import pyotp
from cryptography.fernet import Fernet
from base64 import urlsafe_b64encode
from transport import json_response, request, session, redirect
from werkzeug.security import check_password_hash, generate_password_hash
from db import write


def insert_admin(conn, email, password, created):
    uid = str(uuid4())
    conn.execute(
        """INSERT INTO users(id,name,email,password_hash,role,verified,created)
         VALUES(?,'Administrator',?,?,'applicant',1,?)""",
        (uid, email, generate_password_hash(password), created),
    )
    conn.execute("INSERT INTO members(user_id,administrator) VALUES(?,1)", (uid,))
    return uid


def member(conn, uid):
    conn.execute("INSERT OR IGNORE INTO members(user_id) VALUES(?)", (uid,))
    return dict(conn.execute("SELECT * FROM members WHERE user_id=?", (uid,)).fetchone())


def resolve(conn, user):
    if not user:
        return None
    profile = conn.execute(
        "SELECT administrator,suspended FROM members WHERE user_id=?", (user["id"],)
    ).fetchone()
    if profile and profile["suspended"]:
        return None
    return {**dict(user), "role": "admin"} if profile and profile["administrator"] else user


def google_enabled():
    return bool(
        os.getenv("GOOGLE_CLIENT_ID")
        and os.getenv("GOOGLE_CLIENT_SECRET")
        and os.getenv("SH_PUBLIC_URL", "").startswith("https://")
    )


def setup(app, db, account, require, limit, log_in, now, queue_email, Error, body, email_pattern):
    vault = Fernet(urlsafe_b64encode(sha256(("totp:" + app.secret_key).encode()).digest()))

    def confirm(conn, user, code):
        item = member(conn, user["id"])
        if not item["totp"]:
            return
        if not isinstance(code, str) or len(code) != 6 or not code.isascii() or not code.isdigit():
            raise Error("Enter a six-digit authenticator code.")
        auth = pyotp.TOTP(vault.decrypt(item["totp"].encode()).decode())
        tick = int(time.time()) // 30
        verified = next(
            (
                t
                for t in [tick, tick - 1, tick + 1]
                if hmac.compare_digest(auth.at(t * 30), str(code).encode("ascii", "ignore").decode())
            ),
            0,
        )
        if (
            not verified
            or not conn.execute(
                "UPDATE members SET last_otp=? WHERE user_id=? AND last_otp<?",
                (verified, user["id"], verified),
            ).rowcount
        ):
            raise Error("Enter a fresh code from your authenticator.", 400)

    def login_step(user):
        db().execute("DELETE FROM session_codes WHERE expires<=?", (int(time.time()),))
        user = resolve(db(), user)
        if not user:
            raise Error("This account is unavailable.", 403)
        if member(db(), user["id"])["totp"]:
            token = secrets.token_hex(24)
            db().execute(
                "INSERT INTO session_codes VALUES(?,?,?,'login',?,?)",
                (token, user["id"], "", int(time.time()) + 300, user["auth_version"]),
            )
            session["challenge"] = token
            return {"challenge": True}
        return log_in(user)

    @app.post("/api/auth/confirm")
    def finish():
        if account():
            raise Error("Sign out first.", 409)
        limit("second-factor", request.remote_addr, 10, 300)
        with write(db()):
            token = session.get("challenge", "")
            user = (
                db()
                .execute(
                    """SELECT u.* FROM session_codes c JOIN users u ON u.id=c.user_id
                WHERE c.id=? AND c.expires>? AND c.auth_version=u.auth_version AND c.purpose='login'""",
                    (token, int(time.time())),
                )
                .fetchone()
            )
            user = resolve(db(), user)
            if not user:
                raise Error("Sign in again to get a new challenge.")
            confirm(db(), user, body().get("code"))
            db().execute("DELETE FROM session_codes WHERE id=?", (token,))
        return json_response(log_in(user))

    @app.post("/api/security/totp")
    def configure(user: dict = Depends(require())):
        limit("totp", user["id"], 10, 300)
        values = body()
        with write(db()):
            item = member(db(), user["id"])
            if values.get("action") == "start":
                if item["totp"]:
                    raise Error("Two-factor authentication is already active.")
                pw = db().execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
                if not check_password_hash(pw["password_hash"], str(values.get("password", ""))):
                    raise Error("Confirm your current password.")
                key = pyotp.random_base32()
                db().execute(
                    "DELETE FROM session_codes WHERE user_id=? AND purpose='enroll'", (user["id"],)
                )
                db().execute(
                    "INSERT INTO session_codes VALUES(?,?,?,'enroll',?,?)",
                    (
                        str(uuid4()),
                        user["id"],
                        vault.encrypt(key.encode()).decode(),
                        int(time.time()) + 600,
                        user["auth_version"],
                    ),
                )
                return json_response(secret=key)
            if values.get("action") == "disable":
                if not item["totp"]:
                    raise Error("Two-factor authentication is already off.")
                confirm(db(), user, values.get("code"))
                db().execute("UPDATE members SET totp=NULL,last_otp=0 WHERE user_id=?", (user["id"],))
            else:
                pending = (
                    db()
                    .execute(
                        """DELETE FROM session_codes WHERE user_id=? AND purpose='enroll'
                     AND expires>? AND auth_version=? RETURNING secret""",
                        (user["id"], int(time.time()), user["auth_version"]),
                    )
                    .fetchone()
                )
                if not pending or item["totp"]:
                    raise Error("Start setup again.")
                db().execute("UPDATE members SET totp=? WHERE user_id=?", (pending["secret"], user["id"]))
                confirm(db(), user, values.get("code"))
            db().execute("DELETE FROM session_codes WHERE user_id=?", (user["id"],))
            db().execute(
                "DELETE FROM login_sessions WHERE user_id=? AND digest<>?",
                (user["id"], sha256(session["sid"].encode()).hexdigest()),
            )
        return json_response(ok=True)

    @app.post("/api/verify/code")
    def email_code():
        user = account()
        if not user or not access.email_ready(app.config) or user["verified"]:
            raise Error("Verification unavailable.", 403)
        code = body().get("code")
        limit("email-code", user["id"], 8, 600)

        def digest(pin):
            return hmac.new(
                app.secret_key.encode(), (user["id"] + str(pin)).encode(), "sha256"
            ).hexdigest()

        with write(db()):
            if code is None:
                pin = f"{secrets.randbelow(1000000):06d}"
                db().execute(
                    "DELETE FROM session_codes WHERE user_id=? AND purpose='email'", (user["id"],)
                )
                db().execute(
                    "INSERT INTO session_codes VALUES(?,?,?,'email',?,?)",
                    (str(uuid4()), user["id"], digest(pin), int(time.time()) + 600, user["auth_version"]),
                )
                queue_email(
                    db(),
                    "otp:" + str(uuid4()),
                    user["id"],
                    "SmartHire verification code",
                    f"Your code is {pin}. It expires in ten minutes.",
                )
            else:
                used = db().execute(
                    """DELETE FROM session_codes WHERE user_id=? AND purpose='email'
                    AND expires>? AND secret=? AND auth_version=?""",
                    (user["id"], int(time.time()), digest(code), user["auth_version"]),
                )
                if not used.rowcount:
                    raise Error("Invalid or expired verification code.")
                db().execute("UPDATE users SET verified=1 WHERE id=?", (user["id"],))
                access.verified(db(),user["id"],app.secret_key)
        return json_response(ok=True)

    @app.get("/auth/google")
    def google_start():
        if not google_enabled() or account():
            return redirect("/")
        state = session["google_state"] = secrets.token_urlsafe(32)
        nonce = session["google_nonce"] = secrets.token_urlsafe(32)
        params = dict(
            response_type="code",
            client_id=os.environ["GOOGLE_CLIENT_ID"],
            scope="openid email",
            state=state,
            nonce=nonce,
            redirect_uri=app.config["PUBLIC_URL"] + "/auth/google/callback",
        )
        return redirect("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params))

    @app.get("/auth/google/callback")
    def google_callback():
        state = session.pop("google_state", "")
        nonce = session.pop("google_nonce", "")
        if (
            not google_enabled()
            or account()
            or not state
            or not nonce
            or request.args.get("state") != state
        ):
            return redirect("/signin#google-error")
        import requests
        from google.oauth2 import id_token
        from google.auth.transport.requests import Request

        try:
            token = requests.post(
                "https://oauth2.googleapis.com/token",
                timeout=8,
                data=dict(
                    client_id=os.environ["GOOGLE_CLIENT_ID"],
                    client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
                    redirect_uri=app.config["PUBLIC_URL"] + "/auth/google/callback",
                    code=request.args.get("code"),
                    grant_type="authorization_code",
                ),
            ).json()
            claims = id_token.verify_oauth2_token(
                token["id_token"], Request(), os.environ["GOOGLE_CLIENT_ID"]
            )
            if claims.get("email_verified") is not True or claims.get("nonce") != nonce:
                raise ValueError()
            # Link only an existing, verified SmartHire address. Never grant a role from a provider claim.
            email = claims["email"].lower()
            user = db().execute("SELECT * FROM users WHERE email=? AND verified=1", (email,)).fetchone()
            if not user or not resolve(db(), user):
                raise ValueError()
            with write(db()):
                info = member(db(), user["id"])
                if info["google_id"] and info["google_id"] != claims["sub"]:
                    raise ValueError()
                if not info["google_id"] and not (email.endswith("@gmail.com") or claims.get("hd")):
                    raise ValueError()
                db().execute("UPDATE members SET google_id=? WHERE user_id=?", (claims["sub"], user["id"]))
            logged = login_step(user)
            return redirect("/signin#otp" if logged.get("challenge") else "/")
        except Exception:
            return redirect("/signin#google-error")

    @app.cli.command("create-admin")
    @click.argument("email")
    @click.password_option()
    def create_admin(email, password):
        email = email.strip().lower()
        if not email_pattern.fullmatch(email) or not 12 <= len(password) <= 128:
            raise click.ClickException("Use a valid email and a password of 12–128 characters.")
        with write(db()):
            if db().execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
                raise click.ClickException("Use a dedicated, unregistered email address.")
            insert_admin(db(), email, password, now())
        click.echo("Administrator created. Enable two-factor authentication after sign-in.")

    app.extensions["verify_totp"] = confirm
    return login_step
