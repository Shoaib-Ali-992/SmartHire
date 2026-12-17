"""Stateless Streamable HTTP MCP server alongside SmartHire's original WSGI app."""

from contextlib import closing, asynccontextmanager, nullcontext
import json
import logging
import os
import time
from urllib.parse import urlsplit
import anyio
from a2wsgi import WSGIMiddleware
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.requests import Request
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
import ai_oauth as oauth
import ai_records as R
import ai_tools
from db import connect, write
import muse_bridge

LOG = logging.getLogger("smarthire.mcp")
# SDK exception logging can include raw client input. Use content-free audit records.
logging.getLogger("mcp").setLevel(logging.CRITICAL)


def failure(message, challenge=None):
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=message)],
        isError=True,
        _meta={"mcp/www_authenticate": [challenge]} if challenge else {},
    )


def execute(app, token, name, args):
    with closing(connect(app.config["DATABASE"])) as c:
        readonly = ai_tools.REGISTRY.get(name, [None] * 4)[3]

        def call():
            g = oauth.principal(app, c, token)
            if not g or g["provider"] == "muse" and not muse_bridge.configured():
                return failure("Connect SmartHire to continue.", oauth.challenge(app))

            def throttle():
                now = int(time.time())
                bucket = R.digest("mcp:" + g["owner"] + ":" + str(now // 60))
                c.execute("DELETE FROM rate_limits WHERE expires<=?", (now,))
                row = c.execute(
                    """INSERT INTO rate_limits(bucket,count,expires) VALUES(?,1,?)
                    ON CONFLICT(bucket) DO UPDATE SET count=rate_limits.count+1 RETURNING count""",
                    (bucket, now + 60),
                ).fetchone()
                return row["count"] > 120

            with write(c) if readonly else nullcontext():
                if throttle():
                    return failure("Tool rate limit reached. Retry in one minute.")
            try:
                output = ai_tools.dispatch(c, g, name, args)
            except R.Refused as err:
                with write(c) if readonly else nullcontext():
                    R.audit(
                        c,
                        g["owner"],
                        "MCP refused " + (name if name in ai_tools.REGISTRY else "unknown tool"),
                    )
                return failure(str(err))

            def success():
                R.audit(c, g["owner"], "MCP " + g["provider"] + " · " + name)
                c.execute("UPDATE ai_grants SET verified_at=? WHERE id=?", (R.stamp(), g["id"]))
                R.record(c, g["provider"], True, "Authenticated tool call")

            if readonly:
                with write(c):
                    if not oauth.principal(app, c, token):
                        return failure("Access expired.", oauth.challenge(app))
                    success()
            else:
                success()
            return {"notice": ai_tools.WARNING, "data": output}

        if readonly:
            return call()
        with write(c):
            return call()


def make_gateway(app):
    web = WSGIMiddleware(app, workers=12)
    server = Server(
        "SmartHire",
        version="1.0.0",
        instructions=ai_tools.WARNING
        + " Use only tools for the linked role. Save drafts only on user request. For pending tasks, claim one at a time, read the application, save_task_result, then mark_task_completed. Do not disclose lock tokens.",
    )
    root = oauth.origin(app)
    host = urlsplit(root).netloc
    manager = StreamableHTTPSessionManager(
        app=server,
        json_response=True,
        stateless=True,
        max_request_body_size=131072,
        security_settings=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[host],
            allowed_origins=[root, "https://chatgpt.com"],
        ),
    )

    @server.list_tools()
    async def catalog():
        return ai_tools.tools_for(server.request_context.request.scope.get("sh_role"))

    @server.call_tool(validate_input=False)
    async def invoke(name, arguments):
        try:
            return await anyio.to_thread.run_sync(
                execute, app, server.request_context.request.scope.get("sh_bearer", ""), name, arguments
            )
        except Exception:
            LOG.error("MCP request could not be completed")
            return failure("Unable to process this request. Retry or contact your administrator.")

    @asynccontextmanager
    async def lifespan(_):
        async with manager.run():
            yield

    lifetime = Starlette(lifespan=lifespan)

    def inspect_request(token):
        with closing(connect(app.config["DATABASE"])) as c:
            if not (R.enabled(c, "chatgpt") or muse_bridge.configured() and R.enabled(c, "muse")):
                return False, None
            return True, oauth.principal(app, c, token)

    async def gateway(scope, receive, send):
        if scope["type"] == "lifespan":
            return await lifetime(scope, receive, send)
        if scope["type"] != "http":
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            return
        if scope["path"] != "/mcp":
            return await web(scope, receive, send)
        req = Request(scope, receive)

        async def deny(code):
            headers = {"Cache-Control": "no-store"}
            if code == 401:
                headers["WWW-Authenticate"] = oauth.challenge(app)
            await JSONResponse(
                {
                    "error": {
                        401: "invalid_token",
                        404: "connector_disabled",
                        413: "payload_too_large",
                    }.get(code, "invalid_request")
                },
                status_code=code,
                headers=headers,
            )(scope, receive, send)

        if not oauth.ready(app):
            return await deny(404)
        if (
            req.headers.get("host") != host
            or not app.testing
            and scope["scheme"] != "https"
            and not (
                os.getenv("SH_BEHIND_PROXY") == "1" and req.headers.get("x-forwarded-proto") == "https"
            )
        ):
            return await deny(403)
        header = req.headers.get("authorization", "")
        token = header[7:] if header.lower().startswith("bearer ") else ""
        active, g = await anyio.to_thread.run_sync(inspect_request, token)
        if not active:
            return await deny(404)
        if header and not g:
            return await deny(401)
        if not g:
            if req.method != "POST":
                return await deny(401)
            body = bytearray()
            async for chunk in req.stream():
                body.extend(chunk)
                if len(body) > 131072:
                    return await deny(413)
            try:
                message = json.loads(body)
            except (ValueError, RecursionError):
                return await deny(400)
            if not isinstance(message, dict) or message.get("method") not in (
                "initialize",
                "notifications/initialized",
                "tools/list",
                "ping",
            ):
                return await deny(401)
            consumed = False

            async def replay():
                nonlocal consumed
                if consumed:
                    return await receive()
                consumed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            return await manager.handle_request(scope, replay, send)
        # The server is stateless and has no asynchronous events to stream.
        if req.method != "POST":
            return await JSONResponse(
                {"error": "method_not_allowed"}, status_code=405, headers={"Allow": "POST"}
            )(scope, receive, send)
        scope.update(sh_role=g["role"], sh_bearer=token)
        await manager.handle_request(scope, receive, send)

    return gateway
