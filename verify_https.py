"""Temporary real TLS fixture. All credentials and personal details are fictional."""

import os, tempfile, time, secrets, socket, subprocess, sys, re, asyncio, requests, httpx
from urllib.parse import parse_qs, urlsplit
from ai_oauth import CALLBACK, pkce
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


def main():
    with tempfile.TemporaryDirectory() as td:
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
            SH_DATABASE=td + "/data.sqlite",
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
                        chatgpt="yes",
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
            assert admin.get(url + "/api/integrations").json()["queue"]
            import ssl
            from check_connector import probe

            asyncio.run(probe(url, ssl.create_default_context(cafile=cert)))
            c = session()
            assert c.get(url + "/.well-known/oauth-authorization-server").json()["issuer"] == url
            cid = c.post(
                url + "/oauth/register",
                json={"redirect_uris": [CALLBACK], "token_endpoint_auth_method": "none"},
            ).json()["client_id"]
            verifier = secrets.token_urlsafe(55)
            endpoint = url + "/mcp"
            params = {
                "resource": endpoint,
                "state": "abc",
                "scope": "smart.read smart.write",
                "client_id": cid,
                "redirect_uri": CALLBACK,
                "code_challenge": pkce(verifier),
                "code_challenge_method": "S256",
                "response_type": "code",
            }
            auth = c.get(url + "/oauth/authorize", params=params, allow_redirects=False)
            resume = parse_qs(urlsplit(auth.headers["Location"]).query)["connect"][0]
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
            import account_access, signup, sqlite3
            from contextlib import closing
            with closing(sqlite3.connect(env["SH_DATABASE"])) as db:
                challenge = db.execute("SELECT challenge FROM pending_signups").fetchone()[0]
            pin = signup.code(account_access.recovery_seed(env["SH_SECRET_KEY"]),challenge)
            assert post(c, "register/verify", dict(code=pin))["user"]["verified"]
            page = c.get(url + "/oauth/authorize", params={"resume": resume})
            consent = re.search('name="consent" value="([^"]+)"', page.text).group(1)
            redir = c.post(
                url + "/oauth/authorize",
                data=dict(consent=consent, choice="allow", confirm="yes"),
                allow_redirects=False,
            )
            assert redir.status_code == 303 and redir.headers["Location"].startswith(CALLBACK + "?")
            code = parse_qs(urlsplit(redir.headers["Location"]).query)["code"][0]
            token = c.post(
                url + "/oauth/token",
                data=dict(
                    resource=endpoint,
                    code=code,
                    client_id=cid,
                    code_verifier=verifier,
                    redirect_uri=CALLBACK,
                    grant_type="authorization_code",
                ),
            ).json()["access_token"]

            async def verify():
                import ssl

                async with httpx.AsyncClient(
                    verify=ssl.create_default_context(cafile=cert),
                    trust_env=False,
                    headers={"Authorization": "Bearer " + token},
                ) as client:
                    async with streamable_http_client(
                        endpoint, http_client=client, terminate_on_close=False
                    ) as (read, send, _):
                        async with ClientSession(read, send) as remote:
                            await remote.initialize()
                            assert len((await remote.list_tools()).tools) == 10
                            assert not (await remote.call_tool("get_applicant_profile", {})).isError

            asyncio.run(verify())
            assert post(admin, "integrations", dict(action="test", provider="chatgpt"))["passed"]
            print(
                "PASS ephemeral local HTTPS with verified certificate, secure sessions, admin enable, sign-in redirect, consent, PKCE, SDK client and live status"
            )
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
