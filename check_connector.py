"""Read-only public HTTPS checks. Sends no credentials and never reads applicant data."""

import argparse
import asyncio
import ssl
from urllib.parse import urlsplit

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from ai_tools import REGISTRY


def expect(condition, message):
    if not condition:
        raise RuntimeError(message)


async def probe(origin, context=True):
    root = origin.rstrip("/")
    parsed = urlsplit(root)
    expect(
        parsed.scheme == "https"
        and parsed.hostname
        and not parsed.username
        and not parsed.query
        and not parsed.path
        and not parsed.fragment,
        "Provide the HTTPS origin without a path or query.",
    )
    url = root + "/mcp"
    async with httpx.AsyncClient(
        verify=ssl.create_default_context() if context is True else context,
        follow_redirects=False,
        trust_env=parsed.hostname not in {"localhost", "127.0.0.1", "::1"},
        timeout=90,
        headers={"Connection": "close"},
    ) as client:
        health = await client.get(root + "/healthz")
        expect(not health.is_redirect, "The host redirects health checks. Verify public port and domain access.")
        expect(
            health.status_code == 200 and "application/json" in health.headers.get("content-type", "")
            and health.json().get("status") == "ok",
            "SmartHire health check failed.",
        )
        resource = await client.get(root + "/.well-known/oauth-protected-resource/mcp")
        expect(
            resource.status_code == 200,
            "Enable the connector on a production install and check the proxy.",
        )
        data = resource.json()
        expect(
            data.get("resource") == url and data.get("authorization_servers") == [root],
            "MCP URL or issuer mismatch.",
        )
        auth = (await client.get(root + "/.well-known/oauth-authorization-server")).json()
        expect(
            auth["issuer"] == root
            and auth.get("authorization_response_iss_parameter_supported")
            and auth.get("registration_endpoint") == root + "/oauth/register"
            and "S256" in auth["code_challenge_methods_supported"]
            and "none" in auth["token_endpoint_auth_methods_supported"],
            "Verify ChatGPT registration and PKCE metadata.",
        )
        missing = await client.post(
            url,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "get_applicant_profile", "arguments": {}},
            },
        )
        expect(
            missing.status_code == 401
            and str(resource.url) in missing.headers.get("WWW-Authenticate", ""),
            "Unauthenticated requests need a valid OAuth challenge.",
        )
        async with streamable_http_client(url, http_client=client, terminate_on_close=False) as (
            reader,
            sender,
            _,
        ):
            async with ClientSession(reader, sender) as remote:
                server = await remote.initialize()
                expect(server.serverInfo.name == "SmartHire", "Unexpected server.")
                catalog = await remote.list_tools()
                expect(
                    {t.name for t in catalog.tools} == set(REGISTRY),
                    "Deployed tools differ from this release.",
                )
    print(
        f"Verified HTTPS, discovery, unauthorized challenge and {len(REGISTRY)} tool definitions at {url}."
    )
    print("For a live connection, link a role account in ChatGPT and run a read tool.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", help="SmartHire HTTPS origin, without /mcp")
    try:
        asyncio.run(probe(parser.parse_args().origin))
    except RuntimeError as e:
        raise SystemExit(str(e))
    except Exception:
        raise SystemExit(
            "Connector checks failed. Check the public TLS certificate, server address, OAuth metadata and MCP route."
        )
