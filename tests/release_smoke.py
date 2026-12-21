"""Read-only HTTPS checks for an operator-supplied SmartHire deployment.
Run from the matching source revision to compare the JavaScript and stylesheet bytes.
No login, private endpoints, model calls, database writes or credential output.
"""
import argparse
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit
import requests


ASSETS = ("index.html", "studio.js", "studio.css", "app.js", "onboarding.js", "applicant.js", "dashboard.js", "suite.js", "workspace.css", "feedback.js", "feedback.css", "coach.js", "review-chat.js",
          "personal-ai.js", "integrations.js", "release.js", "workspace-ai.js")


def inspect(origin, require_email=False, require_connector=False):
    url = urlsplit(origin)
    if (url.scheme != "https" or not url.hostname or url.username is not None or
            url.password is not None or url.query or url.fragment or url.path not in ("","/")):
        raise ValueError("Supply an HTTPS origin without credentials, a path or parameters.")
    root = Path(__file__).resolve().parents[1] / "static"
    issues = []

    def check(name, passed, required=True):
        print("PASS" if passed else "FAIL" if required else "OFF ", name)
        if required and not passed:
            issues.append(name)

    with requests.Session() as client:
        def get(path):
            return client.get(origin.rstrip("/") + path, timeout=(8,40),allow_redirects=False)

        for path, expected in (("/healthz","ok"), ("/readyz","ready")):
            r = get(path)
            check(path, r.status_code==200 and r.json().get("status")==expected)
        start = perf_counter()
        r = get("/signin")
        print("Sign-in HTML response time in ms",round((perf_counter()-start)*1000))
        check("Sign-in document",r.status_code==200 and r.content==(root/"index.html").read_bytes())
        check("Browser protection headers",r.headers.get("X-Frame-Options")=="DENY"
              and r.headers.get("X-Content-Type-Options")=="nosniff"
              and "frame-ancestors 'none'" in r.headers.get("Content-Security-Policy","")
              and bool(r.headers.get("Strict-Transport-Security")))
        client.cookies.clear()
        r = get("/api/session")
        session = r.json() if r.status_code==200 else {}
        cookie = r.headers.get("Set-Cookie","").lower()
        check("Anonymous session",bool(session.get("csrf")) and session.get("user") is None)
        check("Private response caching","no-store" in r.headers.get("Cache-Control",""))
        check("Secure session cookie",all(x in cookie for x in ("secure","httponly","samesite=")))
        check("Demo and source downloads disabled",
              session.get("demoEnabled") is False and session.get("sourceAvailable") is False)
        check("Recruiter registration",session.get("recruiterSignup") is True)
        check("Sign-up requires OTP",session.get("signupOtp") is True)
        check("Email OTP configured",session.get("recoveryEnabled") is True,False)
        check("Email configured",session.get("mailEnabled") is True,require_email)
        check("MCP discovery",get("/.well-known/oauth-protected-resource/mcp").status_code==200,require_connector)
        for asset in ASSETS:
            r = get("/static/"+asset)
            check(asset,r.status_code==200 and r.content==(root/asset).read_bytes())
    return issues


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--require-email",action="store_true")
    parser.add_argument("--require-connector",action="store_true")
    args=parser.parse_args()
    raise SystemExit(bool(inspect(**vars(args))))

