"""Exercise the deployed ASGI routes with real HTTP requests and multipart bodies."""
import socket
import uvicorn
from types import SimpleNamespace
from click.testing import CliRunner
from fastapi.testclient import TestClient
from transport import lifecycle


class client_for:
    def __init__(self,app):
        self.http=TestClient(app,follow_redirects=False)

    def get_cookie(self,name):
        return SimpleNamespace(value=self.http.cookies.get(name))

    def set_cookie(self,name,value):
        self.http.cookies.set(name,value,domain="testserver.local",path="/")

    def get(self,url,**kw):
        return self.open(url,**kw)

    def post(self,url,**kw):
        return self.open(url,method="POST",**kw)

    def open(self,path,method="GET",data=None,json=None,environ_overrides=None,**kw):
        fields,files={},{}
        if isinstance(data,dict):
            for k,v in data.items():
                if isinstance(v,tuple):
                    files[k]=(v[1],v[0],*v[2:])
                else:
                    fields[k]=v
        elif data:
            kw["content"]=data
        if environ_overrides:
            self.http._transport.client=(environ_overrides["REMOTE_ADDR"],4000)
        if "query_string" in kw:
            kw["params"]=kw.pop("query_string")
        raw=self.http.request(method,path,json=json,data=fields or None,files=files or None,**kw)
        raw.location=raw.headers.get('location')
        raw.mimetype=raw.headers.get('content-type','').partition(';')[0]
        raw.is_json=raw.mimetype=='application/json'
        raw.data=raw.content
        raw.get_data=lambda as_text=False:raw.text if as_text else raw.content
        raw.json=raw.json() if raw.is_json else None
        return raw


class cli_for:
    def __init__(self,app):
        self.app=app

    def invoke(self,*args,**kw):
        with lifecycle():
            return CliRunner().invoke(self.app.cli,*args,**kw)


class make_server:
    def __init__(self,host,port,app,**kw):
        self.sock=socket.socket()
        self.sock.bind((host,port))
        self.server_port=self.sock.getsockname()[1]
        self.service=uvicorn.Server(uvicorn.Config(app,log_level="warning"))

    def serve_forever(self):
        self.service.run(sockets=[self.sock])

    def shutdown(self):
        self.service.should_exit=True

    def __enter__(self):
        return self

    def __exit__(self,*args):
        self.shutdown()
        self.sock.close()
