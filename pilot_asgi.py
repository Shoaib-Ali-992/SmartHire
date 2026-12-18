"""GitHub's port forwarder terminates TLS and may replace the upstream Host."""

from pilot import host
from asgi import app as gateway
from starlette.responses import Response

DOMAIN = host().encode()


async def app(scope, receive, send):
    if scope["type"] == "http":
        headers = dict(scope["headers"])
        if headers.get(b"host") not in (
            DOMAIN,
            b"localhost:3000",
            b"127.0.0.1:3000",
            b"localhost",
            b"127.0.0.1",
        ):
            return await Response(status_code=403)(scope, receive, send)
        # The pilot binds exclusively to loopback. Never take the issuer from a request.
        safe = [
            (k, v)
            for k, v in scope["headers"]
            if k not in (b"host", b"x-forwarded-proto", b"x-forwarded-host")
        ]
        scope = {
            **scope,
            "scheme": "https",
            "headers": safe + [(b"host", DOMAIN), (b"x-forwarded-proto", b"https")],
        }
    return await gateway(scope, receive, send)
