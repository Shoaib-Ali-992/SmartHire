"""One temporary PostgreSQL database per case. Requires an explicit test cluster."""
import os
from contextlib import contextmanager
from urllib.parse import urlsplit,urlunsplit
from uuid import uuid4
import psycopg
from psycopg import sql


@contextmanager
def database():
    admin=os.environ['SH_TEST_POSTGRES']
    parts=urlsplit(admin)
    if parts.path!='/postgres' or not parts.scheme.startswith('postgres') or admin==os.getenv('SH_DATABASE'):
        raise ValueError('Use a separate test cluster and the postgres maintenance database.')
    name='sh_test_'+uuid4().hex
    with psycopg.connect(admin,autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            yield urlunsplit(parts._replace(path='/'+name)).replace("postgresql:/"+name,"postgresql:///"+name)
        finally:
            conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def isolated(case,fallback):
    return case.enterContext(database()) if os.getenv('SH_TEST_POSTGRES') else fallback
