"""One-time, operator-only setup for fresh HTTPS installations without a shell."""

from hmac import compare_digest
import os
import secrets
from urllib.parse import urlsplit

from flask import redirect, render_template_string, request, session

import ai_oauth
import ai_records as records
from db import write
from identity import insert_admin

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>First setup | SmartHire</title><link rel="stylesheet" href="/static/styles.css">
<link rel="stylesheet" href="/static/suite.css"><link rel="stylesheet" href="/static/integrations.css">
</head><body><main class="ai-first sh-stack"><div><strong>SmartHire</strong><h1>Set up your workspace</h1>
<p>Use the setup code from your hosting dashboard. This page closes after the first administrator is created.</p></div>
<form method="post" class="panel sh-card">
{% if error %}<p role="alert" class="form-error">{{error}}</p>{% endif %}
<input type="hidden" name="nonce" value="{{nonce}}">
<label class="field">One-time setup code<input name="code" type="password" autocomplete="off" maxlength="240" required>
<small>On Render, open the web service and copy SH_SETUP_CODE under Environment. Keep it private.</small></label>
<label class="field">Administrator email<input type="email" name="email" required maxlength="254" autocomplete="username"></label>
<label class="field">New password<input type="password" autocomplete="new-password" name="password" required minlength="12" maxlength="128"></label>
<label class="field">Confirm password<input type="password" autocomplete="new-password" name="confirm" required minlength="12" maxlength="128"></label>
<label class="sh-check"><input type="checkbox" name="chatgpt" value="yes" checked> Enable the ChatGPT MCP endpoint and queue new applications</label>
<p>Applicants and recruiters link their own accounts separately. Only a user request in ChatGPT starts a connector review. Local checks continue on this server.</p>
<button class="btn primary" type="submit">Create administrator</button></form>
<small>After setup, sign in and enable two-factor authentication in Settings. Remove SH_SETUP_CODE from your hosting environment.</small>
</main></body></html>"""


def setup(app, db, account, limit):
    from server import ApiError, EMAIL, now

    code = os.getenv("SH_SETUP_CODE", "")
    if len(code) < 32 or not ai_oauth.ready(app):
        return

    def unused():
        return not (
            records.setting(db(), "setup_complete")
            or db().execute("SELECT 1 FROM users LIMIT 1").fetchone()
        )

    @app.before_request
    def reserve_first_user():
        if request.path == "/api/register" and unused():
            raise ApiError("The operator must complete workspace setup before registration.", 403)

    @app.route("/setup", methods=["GET", "POST"])
    def first_admin():
        if not app.testing and (
            not request.is_secure or request.host.lower() != urlsplit(ai_oauth.origin(app)).netloc.lower()
        ):
            raise ApiError("Use the configured HTTPS address.", 403)
        if account() or not unused():
            raise ApiError("Setup unavailable.", 404)

        def page(error="", status=200):
            session["setup_nonce"] = secrets.token_urlsafe(32)
            return (
                render_template_string(PAGE, nonce=session["setup_nonce"], error=error),
                status,
                {"Cache-Control": "no-store"},
            )

        if request.method == "GET":
            return page()
        limit("initial-setup", request.remote_addr or "", 6, 900)
        nonce = session.pop("setup_nonce", None)
        if (
            not nonce
            or not compare_digest(request.form.get("nonce", "").encode(), nonce.encode())
            or not compare_digest(request.form.get("code", "").strip().encode(), code.encode())
        ):
            return page("Check the setup code and try again.", 403)
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if (
            not EMAIL.fullmatch(email)
            or len(email) > 254
            or not 12 <= len(password) <= 128
            or password != request.form.get("confirm")
        ):
            return page("Enter a valid email and matching passwords of 12 to 128 characters.", 400)
        with write(db()):
            if not unused():
                raise ApiError("Setup already completed.", 409)
            uid = insert_admin(db(), email, password, now())
            records.put(db(), "setup_complete", "1")
            if request.form.get("chatgpt") == "yes":
                records.put(db(), "enabled.chatgpt", "1")
                records.put(db(), "queue", "1")
                for key in ("private", "application", "interview"):
                    records.put(db(), "route." + key, "chatgpt")
            records.audit(db(), uid, "Completed first administrator setup")
        session.clear()
        return redirect("/signin#integrations", 303)
