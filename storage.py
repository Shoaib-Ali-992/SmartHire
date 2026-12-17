"""Storage adapters, document encryption, scanning and scheduled snapshots."""

import io
import logging
import os
import re
import socket
import sqlite3
import struct
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from base64 import urlsafe_b64decode

HEADER = b'SH1\x00'


def file_key():
    raw = os.environ.get('SH_FILE_KEY')
    if not raw:
        return None
    if not re.fullmatch(r'[a-zA-Z0-9_-]{43}=?', raw):
        raise RuntimeError('Generate SH_FILE_KEY with secrets.token_urlsafe(32)')
    key = urlsafe_b64decode(raw.rstrip('=') + '=')
    if len(key) != 32:
        raise RuntimeError('Set a valid 32-byte URL-safe base64 SH_FILE_KEY')
    return AESGCM(key)


def protect(data):
    key = file_key()
    if key is None:
        return data
    nonce = os.urandom(12)
    return HEADER + nonce + key.encrypt(nonce, data, HEADER)


def unlock(data):
    if not data.startswith(HEADER):
        return data
    key = file_key()
    if key is None:
        raise RuntimeError('SH_FILE_KEY is required to open protected files')
    return key.decrypt(data[4:16], data[16:], HEADER)


def scan(data, kind):
    # Local checks supplement, but do not replace, a running virus scanner.
    if b'EICAR-STANDARD-ANTIVIRUS-TEST-FILE' in data:
        raise ValueError('The scanner blocked this file.')
    if kind == 'pdf' and re.search(rb'/(JavaScript|Launch|EmbeddedFile|RichMedia|OpenAction)\b', data):
        raise ValueError('Use a plain PDF without embedded files or automatic actions.')
    if kind == 'docx':
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as doc:
                if len(doc.infolist()) > 2500 or sum(i.file_size for i in doc.infolist()) > 60 * 1024 * 1024:
                    raise ValueError('This document expands beyond the safety limit.')
                if any(
                    'vbaproject' in name.lower() or '/embeddings/' in name.lower() for name in doc.namelist()
                ):
                    raise ValueError('Use a document without macros or embedded objects.')
        except zipfile.BadZipFile:
            raise ValueError('Invalid DOCX archive.')
    host = os.getenv('SH_CLAMD_HOST')
    if host:
        try:
            with socket.create_connection(
                (host, int(os.getenv('SH_CLAMD_PORT', '3310'))), timeout=12
            ) as client:
                client.sendall(b'zINSTREAM\x00')
                for start in range(0, len(data), 65536):
                    block = data[start : start + 65536]
                    client.sendall(struct.pack('!I', len(block)) + block)
                client.sendall(b'\x00' * 4)
                result = client.recv(2048).strip(b'\x00\n ')
                if result != b'stream: OK':
                    raise ValueError('Upload blocked. The virus scanner did not clear this document.')
        except OSError as exc:
            raise ValueError('Virus scanner unavailable. Try again later.') from exc


def postgres(path):
    return str(path).startswith(('postgresql://', 'postgres://'))


class Postgres:
    def __init__(self, path):
        import psycopg
        from psycopg.rows import dict_row

        self.conn = psycopg.connect(path, autocommit=True, row_factory=dict_row)

    def execute(self, sql, params=()):
        import psycopg

        if sql == 'BEGIN IMMEDIATE':
            self.conn.execute('BEGIN')
            return self.conn.execute('SELECT pg_advisory_xact_lock(725881)')
        sql = sql.replace('?', '%s').replace('MAX(blocked_until,', 'GREATEST(blocked_until,')
        sql = sql.replace('char(0)', "''").replace("resume=x''", "resume=''::bytea")
        if 'INSERT OR IGNORE INTO' in sql:
            sql = sql.replace('INSERT OR IGNORE INTO', 'INSERT INTO') + ' ON CONFLICT DO NOTHING'
        try:
            return self.conn.execute(sql, params or None)
        except psycopg.IntegrityError as exc:
            raise sqlite3.IntegrityError('Constraint failed') from exc

    def close(self):
        self.conn.close()

    def commit(self):
        self.conn.execute('COMMIT')

    def rollback(self):
        self.conn.execute('ROLLBACK')


def snapshot(conn, path, destination):
    dest = Path(destination)
    dest.parent.mkdir(exist_ok=True, parents=True, mode=0o700)
    temp = dest.with_suffix('.partial')
    if dest.exists():
        return
    if postgres(path):
        from urllib.parse import urlsplit, unquote

        parsed = urlsplit(str(path))
        env = dict(os.environ, PGPASSWORD=unquote(parsed.password or ''))
        subprocess.run(
            [
                'pg_dump',
                '-Fc',
                '-h',
                parsed.hostname,
                '-p',
                str(parsed.port or 5432),
                '-U',
                unquote(parsed.username),
                '-f',
                str(temp),
                unquote(parsed.path[1:]),
            ],
            check=True,
            env=env,
        )
    else:
        target = sqlite3.connect(temp)
        try:
            conn.backup(target)
        finally:
            target.close()
    temp.chmod(0o600)
    temp.replace(dest)


def daily_backup(conn, path):
    root = os.getenv('SH_BACKUP_DIR')
    if not root:
        return
    try:
        suffix = 'dump' if postgres(path) else 'sqlite3'
        stamp = datetime.now(timezone.utc).date().isoformat()
        snapshot(conn, path, Path(root) / f'smarthire-{stamp}.{suffix}')
    except Exception:
        logging.exception('Automatic backup failed')
