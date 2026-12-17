"""Single-use email links for verifying addresses and resetting passwords."""
from hashlib import sha256
import secrets
import time
from uuid import uuid4


def digest(value):
    return sha256(value.encode()).hexdigest()


def create_token(conn, user_id, kind, lifespan):
    token = secrets.token_urlsafe(32)
    stamp = int(time.time())
    conn.execute('DELETE FROM account_tokens WHERE expires<=? OR (user_id=? AND kind=?)',
                 (stamp, user_id, kind))
    conn.execute('INSERT INTO account_tokens(id,user_id,kind,digest,expires) VALUES (?,?,?,?,?)',
                 (str(uuid4()), user_id, kind, digest(token), stamp + lifespan))
    return token


def consume_token(conn, token, kind):
    row = conn.execute(
        'DELETE FROM account_tokens WHERE digest=? AND kind=? AND expires>? RETURNING user_id',
        (digest(token), kind, int(time.time())),
    ).fetchone()
    return row['user_id'] if row else None
