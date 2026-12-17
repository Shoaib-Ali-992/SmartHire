from gateway import make_gateway
from wsgi import app as flask_app

app = make_gateway(flask_app)
