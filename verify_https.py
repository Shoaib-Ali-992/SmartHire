"""Temporary real TLS fixture. All credentials and personal details are fictional."""

import os, tempfile, time, secrets, socket, subprocess, sys, re, asyncio, requests, httpx
def main():
    from tests.pgfixture import database
    with tempfile.TemporaryDirectory() as td, database() as url_db:
        key, cert = td + "/test.key", td + "/test.pem"
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-subj",
                "/CN=127.0.0.1",
                "-addext",
                "subjectAltName=IP:127.0.0.1",
                "-keyout",
                key,
                "-out",
                cert,
            ],
            check=True,
            stderr=subprocess.DEVNULL,
        )
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = str(s.getsockname()[1])
        url = "https://127.0.0.1:" + port
        env = dict(
            os.environ,
            SH_DATABASE=url_db,
            SH_SECRET_KEY=secrets.token_urlsafe(40),
            SH_FILE_KEY=secrets.token_urlsafe(32),
            SH_PUBLIC_URL=url,
            SH_DEMO_ENABLED="0",
            SH_DEVELOPMENT="0",
            SH_EXTERNAL_AI="0",
            SH_BEHIND_PROXY="0",
        )
        password = secrets.token_urlsafe(24)
        env.update(
            SH_SETUP_CODE=secrets.token_urlsafe(40),
            SH_TRUSTED_HOSTS="127.0.0.1",
            SMTP_HOST="smtp.invalid",
            SMTP_FROM="no-reply@example.test",
        )
        service = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "asgi:app",
                "--host",
                "127.0.0.1",
                "--port",
                port,
                "--ssl-keyfile",
                key,
                "--ssl-certfile",
                cert,
                "--no-access-log",
                "--no-proxy-headers",
            ],
            env=env,
        )
        try:

            def session():
                c = requests.Session()
                c.verify = cert
                c.trust_env = False
                c.headers["Connection"] = "close"
                return c

            admin = session()
            for i in range(50):
                try:
                    if admin.get(url + "/healthz", timeout=2).status_code == 200:
                        break
                except requests.ConnectionError:
                    time.sleep(0.2)

            def post(c, path, data):
                csrf = c.get(url + "/api/session").json()["csrf"]
                r = c.post(url + "/api/" + path, json=data, headers={"X-CSRF-Token": csrf})
                r.raise_for_status()
                return r.json()

            assert admin.get(url + "/mcp").status_code == 404

            def setup(code):
                marker = admin.get(url + "/setup")
                assert code not in marker.text
                nonce = re.search('name="nonce" value="([^"]+)"', marker.text).group(1)
                return admin.post(
                    url + "/setup",
                    data=dict(
                        code=code,
                        nonce=nonce,
                        email="admin@testing.example",
                        password=password,
                        confirm=password,
                    ),
                    allow_redirects=False,
                )

            assert setup("not-the-right-initial-key").status_code == 403
            assert setup(env["SH_SETUP_CODE"]).status_code == 303
            assert admin.get(url + "/setup").status_code == 404
            assert (
                post(admin, "login", dict(email="admin@testing.example", password=password))["user"][
                    "role"
                ]
                == "admin"
            )
            assert "workspace" in admin.get(url+"/api/integrations").json()
            c=session()
            for path in ("/mcp","/oauth/register","/oauth/token","/.well-known/oauth-protected-resource/mcp"):
                assert c.post(url+path,json={}).status_code==404
            post(
                c,
                "register",
                dict(
                    email="fictional@testing.example",
                    name="Test Person",
                    role="applicant",
                    password=secrets.token_urlsafe(22),
                ),
            )
            # No mail worker or outbound delivery in this isolated TLS fixture.
            import account_access, signup
            from db import connect
            from contextlib import closing
            with closing(connect(env["SH_DATABASE"])) as db:
                challenge = db.execute("SELECT challenge FROM pending_signups").fetchone()["challenge"]
            pin = signup.code(account_access.recovery_seed(env["SH_SECRET_KEY"]),challenge)
            assert post(c, "register/verify", dict(code=pin))["user"]["verified"]
            assert c.get(url+"/api/workspace").status_code==200
            print("PASS HTTPS, secure setup, role session, signup and removed remote routes")
        finally:
            admin.close()
            if "c" in locals():
                c.close()
            service.terminate()
            try:
                service.wait(timeout=10)
            except subprocess.TimeoutExpired:
                service.kill()
                service.wait()
                raise


if __name__ == "__main__":
    main()
