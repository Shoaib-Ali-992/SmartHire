"""Request-scoped data and policy for the SmartHire FastAPI service."""
from contextvars import ContextVar
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote
import base64
import hashlib
import json
import os
import click
from fastapi import Depends, FastAPI, Request
from fastapi.responses import Response, JSONResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from itsdangerous import URLSafeTimedSerializer, BadData
from starlette.datastructures import UploadFile, MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware
from werkzeug.datastructures import MultiDict
from werkzeug.local import LocalProxy

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "web" / "out"
_scope = ContextVar("http_scope")
request = LocalProxy(lambda: _scope.get().request)
session = LocalProxy(lambda: _scope.get().session)
g = LocalProxy(lambda: _scope.get().resources)


class Resources(dict):
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


@contextmanager
def lifecycle(req=None, cookie=None):
    resources = Resources()
    scope = SimpleNamespace(request=req, session=cookie if cookie is not None else {}, resources=resources)
    token = _scope.set(scope)
    try:
        yield scope
    finally:
        try:
            if "db" in resources:
                resources.db.close()
        finally:
            _scope.reset(token)


class HttpPolicy:
    """Bound the entire request, including chunked uploads. Sign only changed sessions."""
    def __init__(self, app, config, secure_headers):
        self.app, self.config, self.secure_headers = app, config, secure_headers
        self.signer = URLSafeTimedSerializer(config["SECRET_KEY"],salt="smarthire.fastapi.session.v1",
                                            signer_kwargs={"digest_method": hashlib.sha256})

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        raw = Request(scope, receive)
        cfg = self.config
        name = cfg["SESSION_COOKIE_NAME"]
        duration = int(cfg["PERMANENT_SESSION_LIFETIME"].total_seconds())
        try:
            original = self.signer.loads(raw.cookies.get(name,""),max_age=duration)
        except BadData:
            original = {}
        scheme = raw.url.scheme
        client = raw.client.host if raw.client else ""
        if os.getenv("SH_BEHIND_PROXY")=="1":
            # The service must be reachable exclusively via a trusted reverse proxy.
            scheme = raw.headers.get("x-forwarded-proto",scheme).split(",")[-1].strip()
            client = raw.headers.get("x-forwarded-for",client).split(",")[-1].strip()
        req = SimpleNamespace(path=raw.url.path, method=raw.method, headers=raw.headers, remote_addr=client,
            host=raw.headers.get("host",""), is_secure=scheme=="https", args=MultiDict(raw.query_params.multi_items()),
            data=b"", form=MultiDict(), files={}, content_length=0, payload=None)
        with lifecycle(req, original.copy()) as ctx:
            async def respond(message):
                if message["type"] == "http.response.start":
                    headers = MutableHeaders(scope=message)
                    extra = Response()
                    self.secure_headers(extra)
                    for k,v in extra.headers.items():
                        if k != "content-length":
                            headers[k]=v
                    if ctx.session != original:
                        extra.set_cookie(name,self.signer.dumps(ctx.session) if ctx.session else "",
                            max_age=duration if ctx.session else 0, secure=cfg["SESSION_COOKIE_SECURE"],
                            httponly=True,samesite=cfg["SESSION_COOKIE_SAMESITE"].lower())
                        headers.append("set-cookie", extra.headers["set-cookie"]+
                                       ("; Partitioned" if cfg.get("SESSION_COOKIE_PARTITIONED") else ""))
                await send(message)

            if raw.method not in ("GET","HEAD","OPTIONS"):
                data=bytearray()
                async for chunk in raw.stream():
                    if len(data)+len(chunk)>cfg["MAX_CONTENT_LENGTH"]:
                        return await JSONResponse({"error":"Choose a PDF or DOCX file up to 5 MB."},413)(scope,receive,respond)
                    data.extend(chunk)
                req.data=bytes(data)
                req.content_length=len(data)
                delivered=False
                async def replay():
                    nonlocal delivered
                    if delivered:
                        return await receive()
                    delivered=True
                    return {"type":"http.request","body":req.data,"more_body":False}
                return await self.app(scope,replay,respond)
            await self.app(scope,receive,respond)


async def submission(raw: Request):
    content = raw.headers.get("content-type","").partition(";")[0].lower()
    if content == "application/json" or content.endswith("+json"):
        try:
            request.payload = json.loads(request.data)
        except (ValueError,RecursionError):
            pass
    if content in ("multipart/form-data","application/x-www-form-urlencoded"):
        async with raw.form(max_files=2,max_fields=20,max_part_size=512*1024) as fields:
            for k,v in fields.multi_items():
                if isinstance(v,UploadFile):
                    request.files[k]=SimpleNamespace(filename=v.filename,stream=v.file)
                else:
                    request.form.add(k,v)
            yield
    else:
        yield


def json_response(*args, status_code=200, **fields):
    return JSONResponse(args[0] if args else fields, status_code=status_code)


def redirect(url, code=302):
    return RedirectResponse(url,status_code=code)


def send_file(source, *, download_name, mimetype, as_attachment=True):
    if isinstance(source,(str,Path)):
        return FileResponse(source,filename=download_name,media_type=mimetype)
    safe=quote(download_name,safe="")
    header='attachment; filename="'+safe+'"' if safe==download_name else "attachment; filename*=UTF-8''"+safe
    return Response(source.getvalue(),media_type=mimetype,headers={"Content-Disposition":header})


class SmartHire(FastAPI):
    def __init__(self):
        super().__init__(title="SmartHire", version="2.0", docs_url=None, redoc_url=None,
                         openapi_url="/openapi.json" if os.getenv("SH_DEVELOPMENT")=="1" else None,
                         dependencies=[Depends(submission)])
        self.config={}
        self.extensions={}
        self.cli=click.Group()
        self.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")
        self.mount("/_next",StaticFiles(directory=SITE/"_next",check_dir=False),name="next")

    @property
    def testing(self):
        return self.config.get("TESTING",False)

    @property
    def secret_key(self):
        return self.config["SECRET_KEY"]

    @property
    def permanent_session_lifetime(self):
        return self.config["PERMANENT_SESSION_LIFETIME"]

    def secure(self, headers):
        self.add_middleware(HttpPolicy,config=self.config,secure_headers=headers)
        if self.config.get("TRUSTED_HOSTS"):
            self.add_middleware(TrustedHostMiddleware,allowed_hosts=self.config["TRUSTED_HOSTS"])

    def frontend(self):
        return FileResponse(SITE/"index.html",media_type="text/html")


def script_policy():
    """Whitelist only Next's generated inline bootstrap data for this export."""
    from html.parser import HTMLParser
    hashes=set()
    class Scripts(HTMLParser):
        inline=False
        def handle_starttag(self, tag, attrs):
            if tag=="script":
                self.inline="src" not in dict(attrs)
        def handle_data(self,data):
            if self.inline:
                digest=base64.b64encode(hashlib.sha256(data.encode()).digest()).decode()
                hashes.add("'sha256-"+digest+"'")
        def handle_endtag(self,tag):
            if tag=="script":
                self.inline=False
    path=SITE/"index.html"
    if path.is_file():
        Scripts().feed(path.read_text())
    return " ".join(sorted(hashes))
