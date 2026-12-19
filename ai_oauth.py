"""First-party authorization server for a single SmartHire installation."""

import base64
import hashlib
import os
import re
import secrets
import time
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

from flask import request, jsonify, redirect, render_template_string, session
from itsdangerous import URLSafeTimedSerializer, BadData
from db import write
import ai_records as R

CALLBACK = "https://chatgpt.com/connector_platform_oauth_redirect"
SCOPES = ["smart.read", "smart.write", "offline_access"]
CONSENT = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Connect to SmartHire</title><style>body{background:#f6f7fd;color:#202444;font:16px/1.55 system-ui;margin:6vh auto;padding:1em;max-width:31em}main{background:white;padding:2em;border-radius:18px;box-shadow:0 10px 40px #28206012}strong,h1{color:#503ed7}button{font:inherit;font-weight:600;border:0;border-radius:10px;padding:.65em 1.4em;cursor:pointer}button[value=allow]{background:#5848d9;color:white}small{display:block;overflow-wrap:anywhere}label{display:block;margin:1em 0}</style>
<main><strong>SmartHire · {{role|capitalize}}</strong><h1>Connect {{brand}}?</h1>
<small>Signed in as {{email}}</small>
<p>Share {% if role=='applicant' %}your profile, redacted private resume, upload history and applied jobs{% if write_access %}. When you prepare a ChatGPT question, a linked ChatGPT session can also read the pending question and its review target{% endif %}{% else %}your job listings, applications, redacted resumes and task lists{% endif %} with {{brand}}.</p>
{% if write_access %}<p>Allow saving drafts{% if role=='recruiter' %} and updating analysis tasks{% endif %}. Only a person in SmartHire can make a hiring decision.</p>{% endif %}
<p>Redaction may miss personal details. Check that you have permission to share this information. You can revoke access in AI workspace.</p>
<form method="post"><input type="hidden" name="consent" value="{{consent}}">
{% if write_access %}<label><input type="checkbox" name="readonly" value="yes"> Limit access to reading only</label>{% endif %}<label><input type="checkbox" name="confirm" value="yes"> I started this connection and approve this access for up to 30 days.</label>
<button name="choice" value="allow">Connect</button> <button name="choice" value="deny">Cancel</button></form></main></html>"""


def origin(app):
    url = app.config["PUBLIC_URL"].rstrip("/")
    return url if re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", url) else ""


def ready(app):
    return bool(
        origin(app)
        and (
            app.testing
            or (
                app.config["SESSION_COOKIE_SECURE"]
                and not app.config["DEMO_ENABLED"]
                and os.getenv("SH_FILE_KEY")
            )
        )
    )


def user_ok(app, c, g):
    import identity

    user = identity.resolve(c, c.execute("SELECT * FROM users WHERE id=?", (g["owner"],)).fetchone())
    return (
        user
        and user["role"] == g["role"]
        and user["role"] in ("applicant", "recruiter")
        and user["auth_version"] == g["auth_version"]
        and (not app.config["MAIL_ENABLED"] or user["verified"])
        and R.enabled(c, g["provider"])
        and g["issuer"] == origin(app)
        and g["valid_until"] > time.time()
        and (g["provider"] != "muse" or g["client_id"] == os.getenv("SH_MUSE_CLIENT_ID"))
    )


def principal(app, c, token):
    if not ready(app) or not token or len(token) > 256:
        return None
    g = c.execute(
        "SELECT * FROM ai_grants WHERE access_hash=? AND expires>?", (R.digest(token), int(time.time()))
    ).fetchone()
    return dict(g) if g and user_ok(app, c, g) else None


def challenge(app):
    return (
        'Bearer resource_metadata="'
        + origin(app)
        + '/.well-known/oauth-protected-resource/mcp", scope="smart.read smart.write"'
    )


def pkce(value):
    return base64.urlsafe_b64encode(hashlib.sha256(value.encode()).digest()).decode().rstrip("=")


def problem(code="invalid_request", status=400):
    return jsonify(error=code), status


def setup(app, db, account, limit):
    import muse_bridge as muse

    signer = URLSafeTimedSerializer(app.secret_key, salt="sh-connect")
    root = origin(app)
    resource = root + "/mcp"

    def active(p):
        return ready(app) and R.enabled(db(), p) and (p != "muse" or muse.configured())

    def opened():
        return active("chatgpt") or active("muse")

    @app.before_request
    def safe_oauth():
        if request.path.startswith(("/oauth/", "/.well-known/")):
            if not opened():
                return problem("connector_disabled", 404)
            if not app.testing and (
                request.host.lower() != urlsplit(root).netloc.lower() or not request.is_secure
            ):
                return problem("invalid_origin", 403)
            if (
                request.content_length
                and request.content_length > 32768
                or len(request.query_string) > 6000
            ):
                return problem()
            if request.path.startswith("/oauth/"):
                limit("oauth", request.remote_addr or "", 160, 60)
                if any(
                    len(values.getlist(k)) != 1 for values in (request.args, request.form) for k in values
                ):
                    return problem()

    @app.get("/.well-known/oauth-protected-resource")
    @app.get("/.well-known/oauth-protected-resource/mcp")
    def metadata():
        return jsonify(
            resource=root if active("muse") and request.path.endswith("resource") else resource,
            authorization_servers=[root],
            scopes_supported=SCOPES,
            bearer_methods_supported=["header"],
        )

    @app.get("/.well-known/oauth-authorization-server")
    def authorization_metadata():
        data = dict(
            issuer=root,
            authorization_endpoint=root + "/oauth/authorize",
            token_endpoint=root + "/oauth/token",
            revocation_endpoint=root + "/oauth/revoke",
            scopes_supported=SCOPES,
            response_types_supported=["code"],
            grant_types_supported=["authorization_code", "refresh_token"],
            code_challenge_methods_supported=["S256"],
            authorization_response_iss_parameter_supported=True,
            token_endpoint_auth_methods_supported=[],
            protected_resources=[root, resource],
        )
        if active("chatgpt"):
            data["registration_endpoint"] = root + "/oauth/register"
            data["token_endpoint_auth_methods_supported"].append("none")
        if active("muse"):
            data["token_endpoint_auth_methods_supported"].append("private_key_jwt")
            data["token_endpoint_auth_signing_alg_values_supported"] = ["ES256", "PS384"]
        return jsonify(data)

    @app.get("/.well-known/poppy.json")
    def poppy():
        if not active("muse"):
            return problem("connector_disabled", 404)
        return jsonify(muse.discovery(root))

    @app.post("/oauth/register")
    def register_mcp():
        if not active("chatgpt"):
            return problem("registration_disabled", 403)
        limit("dcr", request.remote_addr or "", 30, 3600)
        b = request.get_json(silent=True)
        if not isinstance(b, dict) or b.get("redirect_uris") != [CALLBACK]:
            return problem("invalid_redirect_uri")
        if b.get("token_endpoint_auth_method", "none") != "none":
            return problem("invalid_client_metadata")
        cid = secrets.token_urlsafe(32)
        with write(db()):
            db().execute(
                "INSERT INTO ai_clients(id,redirect,created) VALUES(?,?,?)",
                (cid, CALLBACK, int(time.time())),
            )
        return jsonify(
            client_id=cid,
            client_name="ChatGPT",
            redirect_uris=[CALLBACK],
            token_endpoint_auth_method="none",
            response_types=["code"],
            grant_types=["authorization_code", "refresh_token"],
            scope=" ".join(SCOPES),
        ), 201

    def client(cid, signing=False):
        if cid and cid == os.getenv("SH_MUSE_CLIENT_ID") and active("muse"):
            if signing:
                muse.authenticate(db(), request.form, root)
            return "muse", os.environ["SH_MUSE_REDIRECT"]
        row = db().execute("SELECT redirect FROM ai_clients WHERE id=?", (cid,)).fetchone()
        if not row or row["redirect"] != CALLBACK or not active("chatgpt"):
            raise R.Refused("Unknown client")
        return "chatgpt", CALLBACK

    @app.route("/oauth/authorize", methods=["GET", "POST"])
    def authorize():
        post = request.method == "POST"
        user = account()
        try:
            if post:
                info = signer.loads(request.form.get("consent", ""), max_age=600)
                if (
                    not user
                    or info["uid"] != user["id"]
                    or info["nonce"] != session.pop("consent_nonce", None)
                ):
                    return problem("invalid_consent", 403)
                a = info["params"]
            elif "resume" in request.args:
                a = signer.loads(request.args["resume"], max_age=900)
            else:
                a = request.args.to_dict()
            p, uri = client(a.get("client_id", ""))
        except (R.Refused, BadData, KeyError):
            return problem("invalid_client")
        if a.get("redirect_uri") != uri:
            return problem("invalid_redirect_uri")

        def callback(**fields):
            return redirect(uri + "?" + urlencode(dict(fields, iss=root, state=a.get("state", ""))), 303)

        scopes = a.get("scope", "smart.read" if p == "chatgpt" else "").split()
        if "smart.read" not in scopes or set(scopes) - set(SCOPES):
            return callback(error="invalid_scope")
        if (
            a.get("response_type") != "code"
            or not a.get("state")
            or len(a["state"]) > 1500
            or a.get("resource", "") != (resource if p == "chatgpt" else "")
            or a.get("code_challenge_method") != "S256"
            or not re.fullmatch(r"[a-zA-Z0-9_-]{43}", a.get("code_challenge", ""))
        ):
            return callback(error="invalid_request")
        if not user or (app.config["MAIL_ENABLED"] and not user["verified"]):
            return redirect("/signin?connect=" + signer.dumps(a))
        if user["role"] not in ("applicant", "recruiter"):
            return callback(error="access_denied")
        if not post:
            session["consent_nonce"] = secrets.token_urlsafe(32)
            return render_template_string(
                CONSENT,
                role=user["role"],
                email=user["email"],
                brand="ChatGPT" if p == "chatgpt" else "Muse",
                write_access="smart.write" in scopes,
                consent=signer.dumps(dict(params=a, uid=user["id"], nonce=session["consent_nonce"])),
            )
        if request.form.get("choice") != "allow" or request.form.get("confirm") != "yes":
            return callback(error="access_denied")
        if p == "muse":
            try:
                muse.metadata()
            except R.Refused:
                return problem("invalid_client")
        if request.form.get("readonly") == "yes" and "smart.write" in scopes:
            scopes = [s for s in scopes if s != "smart.write"]
        code = secrets.token_urlsafe(40)
        now = int(time.time())
        with write(db()):
            db().execute(
                "DELETE FROM ai_grants WHERE valid_until<=? OR (code_hash IS NOT NULL AND expires<=?)",
                (now, now),
            )
            if p == "muse":
                db().execute(
                    "INSERT OR IGNORE INTO ai_clients(id,redirect,created) VALUES(?,?,?)",
                    (a["client_id"], uri, now),
                )
            db().execute(
                """INSERT INTO ai_grants(id,client_id,owner,role,auth_version,provider,scopes,challenge,code_hash,expires,valid_until,issuer,created)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    str(uuid4()),
                    a["client_id"],
                    user["id"],
                    user["role"],
                    user["auth_version"],
                    p,
                    " ".join(scopes),
                    a["code_challenge"],
                    R.digest(code),
                    now + 90,
                    now + 30 * 86400,
                    root,
                    R.stamp(),
                ),
            )
            R.audit(db(), user["id"], "Approved OAuth access for " + p)
        return callback(code=code)

    @app.post("/oauth/token")
    @app.post("/oauth/revoke")
    def oauth_tokens():
        form = request.form
        cid = form.get("client_id", "")
        try:
            p, uri = client(cid, True)
        except R.Refused:
            return problem("invalid_client", 401)
        now = int(time.time())
        with write(db()):
            if request.path.endswith("revoke"):
                token = R.digest(form.get("token", ""))
                row = (
                    db()
                    .execute(
                        "SELECT id,owner FROM ai_grants WHERE client_id=? AND (refresh_hash=? OR access_hash=?)",
                        (cid, token, token),
                    )
                    .fetchone()
                )
                if row:
                    R.release(db(), row["id"])
                    R.audit(db(), row["owner"], "Revoked OAuth access for " + p)
                return "", 200
            grant_type = form.get("grant_type")
            if grant_type not in ("authorization_code", "refresh_token"):
                return problem("unsupported_grant_type")
            refresh = grant_type == "refresh_token"
            requested = form.get("resource", "")
            if (p == "chatgpt" and not refresh and requested != resource) or (
                requested and requested != resource
            ):
                return problem("invalid_target")
            token_hash = R.digest(form.get("refresh_token" if refresh else "code", ""))
            col = "refresh_hash" if refresh else "code_hash"
            g = (
                db()
                .execute(f"SELECT * FROM ai_grants WHERE client_id=? AND {col}=?", (cid, token_hash))
                .fetchone()
            )
            if not g or not user_ok(app, db(), g):
                if refresh:
                    replay = (
                        db()
                        .execute(
                            """SELECT g.id FROM ai_replays r JOIN ai_grants g ON r.grant_id=g.id
                        WHERE r.token_hash=? AND g.client_id=?""",
                            (token_hash, cid),
                        )
                        .fetchone()
                    )
                    if replay:
                        R.release(db(), replay["id"])
                return problem("invalid_grant")
            scope = form.get("scope", g["scopes"]) if refresh else g["scopes"]
            if "smart.read" not in scope.split() or set(scope.split()) - set(g["scopes"].split()):
                return problem("invalid_scope")
            if refresh:
                db().execute("INSERT INTO ai_replays VALUES(?,?)", (token_hash, g["id"]))
            else:
                verifier = form.get("code_verifier", "")
                if (
                    g["expires"] <= now
                    or form.get("redirect_uri") != uri
                    or not re.fullmatch(r"[-.a-zA-Z0-9_~]{43,128}", verifier)
                    or not secrets.compare_digest(g["challenge"], pkce(verifier))
                ):
                    return problem("invalid_grant")
            access, new_refresh = secrets.token_urlsafe(40), secrets.token_urlsafe(48)
            allowed = p == "chatgpt" or requested == resource
            db().execute(
                """UPDATE ai_grants SET code_hash=NULL,challenge=NULL,access_hash=?,refresh_hash=?,expires=?,scopes=? WHERE id=?""",
                (R.digest(access) if allowed else None, R.digest(new_refresh), now + 900, scope, g["id"]),
            )
            R.audit(db(), g["owner"], "Refreshed " + p if refresh else "Linked " + p)
            return jsonify(
                access_token=access,
                token_type="Bearer",
                expires_in=900,
                scope=scope,
                refresh_token=new_refresh,
            )
