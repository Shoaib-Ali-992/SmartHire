"""Opt-in Poppy 1.0 MCP resource for a prearranged Meta Muse client.

No personal accounts, cookies, token import, website session or browser API.
Only operator-approved URLs may be contacted. No identity from Session headers.
"""

import json
import os
import time
from urllib.parse import urlsplit
import jwt
import requests
from ai_records import Refused, digest
from db import write


def configured():
    if os.getenv("SH_MUSE_REVIEW") != "1":
        return False
    try:
        urls = [urlsplit(os.environ[k]) for k in ("SH_MUSE_CLIENT_ID", "SH_MUSE_REDIRECT", "SH_MUSE_JWKS")]
        return all(
            u.scheme == "https"
            and u.hostname
            and u.netloc == urls[0].netloc
            and not u.username
            and not u.fragment
            and not u.query
            for u in urls
        )
    except (KeyError, ValueError):
        return False


def discovery(root):
    return {
        "protocol_version": "1.0",
        "organization": {"name": "SmartHire", "domain": urlsplit(root).hostname},
        "auth": {
            "issuer": root,
            "scopes": {
                "smart.read": "Read role-authorized career records and redacted resume evidence.",
                "smart.write": "Save drafts and manage analysis tasks. Does not change hiring decisions.",
            },
            "scope_hints": {
                "smart.read": {"changes": "none", "personal_data": True},
                "smart.write": {"changes": "irreversible", "personal_data": True},
            },
        },
        "apis": [
            {
                "type": "mcp",
                "url": root + "/mcp",
                "description": "SmartHire resume coaching, job evidence and interview preparation.",
            }
        ],
    }


def fetch(key):
    try:
        with requests.get(os.environ[key], timeout=5, allow_redirects=False, stream=True) as r:
            if r.status_code != 200:
                raise ValueError
            data = json.loads(r.raw.read(100001, decode_content=True))
            if not isinstance(data, dict):
                raise ValueError
            return data
    except Exception:
        raise Refused("Client verification failed.") from None


def metadata():
    if not configured():
        raise Refused("Client unavailable.")
    data = fetch("SH_MUSE_CLIENT_ID")
    if not (
        data.get("client_id") == os.environ["SH_MUSE_CLIENT_ID"]
        and data.get("jwks_uri") == os.environ["SH_MUSE_JWKS"]
        and isinstance(data.get("redirect_uris"), list)
        and os.environ["SH_MUSE_REDIRECT"] in data["redirect_uris"]
        and data.get("token_endpoint_auth_method") == "private_key_jwt"
    ):
        raise Refused("Untrusted client metadata.")


def authenticate(c, form, issuer):
    try:
        if form.get("client_assertion_type") != "urn:ietf:params:oauth:client-assertion-type:jwt-bearer":
            raise ValueError
        token = form["client_assertion"]
        cid = os.environ["SH_MUSE_CLIENT_ID"]
        header = jwt.get_unverified_header(token)
        alg = header["alg"]
        if alg not in ("ES256", "PS384"):
            raise ValueError
        metadata()
        jwk = next(
            x
            for x in fetch("SH_MUSE_JWKS")["keys"]
            if x["kid"] == header["kid"] and "d" not in x and x.get("alg", alg) == alg
        )
        key = jwt.PyJWK(jwk, algorithm=alg).key
        data = jwt.decode(
            token,
            key,
            algorithms=[alg],
            audience=issuer,
            issuer=cid,
            subject=cid,
            options={"strict_aud": True, "require": ["exp", "iat", "iss", "sub", "aud", "jti"]},
        )
        if not data["jti"] or not 0 < data["exp"] - data["iat"] <= 300:
            raise ValueError
        with write(c):
            c.execute("DELETE FROM ai_assertions WHERE expires<=?", (int(time.time()),))
            c.execute(
                "INSERT INTO ai_assertions VALUES(?,?)", (digest(cid + "|" + data["jti"]), data["exp"])
            )
    except Exception:
        raise Refused("Client authentication failed.") from None
