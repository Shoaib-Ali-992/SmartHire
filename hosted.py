"""Single-container deployment with a supervised worker for a small pilot."""

import os
import re
import tempfile
import signal
import subprocess
import sys
import time
from urllib.parse import urlsplit


def configure():
    env = os.environ
    url = (env.get("SH_PUBLIC_URL") or env.get("RENDER_EXTERNAL_URL", "")).rstrip("/")
    if not re.fullmatch(r"https://[a-z0-9.-]+", url):
        raise SystemExit("Configure the public HTTPS origin before startup.")
    if not env.get("SH_DATABASE", "").startswith(("postgres://", "postgresql://")):
        raise SystemExit("The hosted pilot requires persistent PostgreSQL.")
    env["SH_PUBLIC_URL"] = url
    hosts = {urlsplit(url).hostname, "127.0.0.1", "localhost"}
    if env.get("RENDER_EXTERNAL_HOSTNAME"):
        hosts.add(env["RENDER_EXTERNAL_HOSTNAME"])
    env["SH_TRUSTED_HOSTS"] = ",".join(sorted(hosts))
    # Render generates 32 random bytes with standard base64. Keep the same bytes.
    env["SH_FILE_KEY"] = env.get("SH_FILE_KEY", "").replace("+", "-").replace("/", "_")
    if not env["SH_FILE_KEY"] or len(env.get("SH_SECRET_KEY", "")) < 32:
        raise SystemExit("Set persistent signing and encryption keys.")
    env["SH_DEMO_ENABLED"] = env["SH_DEVELOPMENT"] = "0"


def main():
    configure()
    supervise()


def supervise(target="asgi:app", bind="0.0.0.0"):
    children = []
    ready_dir = None
    if os.getenv("SH_MAIL_PENDING") == "1":
        ready_dir = tempfile.TemporaryDirectory(prefix="smarthire-mail-")
        os.environ["SH_MAIL_READY"] = os.path.join(ready_dir.name, "ready")

    def stop(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        # The mail worker alone needs the transactional credential.
        web_env = os.environ.copy()
        if web_env.pop("BREVO_API_KEY",None) and web_env.get("SMTP_FROM"):
            web_env["SH_RECOVERY_MAIL"]="1"
        web_env.pop("barvo",None)
        children.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    target,
                    "--host",
                    bind,
                    "--port",
                    str(int(os.getenv("PORT", "3000"))),
                    "--no-access-log",
                    "--no-proxy-headers",
                    "--timeout-graceful-shutdown",
                    "15",
                ],
                env=web_env,
            )
        )
        # Keep the OAuth server's secrets out of the worker process.
        worker_env = {
            k: v
            for k, v in os.environ.items()
            if k not in {"SH_SECRET_KEY", "SH_SETUP_CODE", "SH_RECRUITER_INVITE"} and not k.startswith("STRIPE_")
        }
        from account_access import recovery_seed
        worker_env["SH_RECOVERY_SEED"] = recovery_seed(os.environ["SH_SECRET_KEY"])
        children.append(subprocess.Popen([sys.executable, "worker.py"], env=worker_env))
        while all(p.poll() is None for p in children):
            time.sleep(1)
        raise SystemExit("A required service stopped. Restarting the web service and worker together.")
    finally:
        for process in children:
            if process.poll() is None:
                process.terminate()
        for process in children:
            try:
                process.wait(timeout=21)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        if ready_dir:
            ready_dir.cleanup()


if __name__ == "__main__":
    main()
