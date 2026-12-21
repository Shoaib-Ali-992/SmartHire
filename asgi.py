"""Expose the session-authenticated Flask application over ASGI."""
from a2wsgi import WSGIMiddleware
from wsgi import app as flask_app

app = WSGIMiddleware(flask_app)
