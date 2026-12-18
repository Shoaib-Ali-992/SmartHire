"""GitHub Codespaces pilot. Never make the port public automatically."""

from pathlib import Path
import json
import os
import re
import secrets
import sys


def host():
    name = os.getenv("CODESPACE_NAME", "")
    if os.getenv("CODESPACES") != "true" or not re.fullmatch(r"[a-z0-9-]{1,100}", name):
        raise SystemExit("Open this project in your own GitHub Codespace.")
    return name + "-3000.app.github.dev"


def main():
    hostname = host()
    root = Path(__file__).resolve().parent
    os.chdir(root)
    os.umask(0o077)
    store = root / "instance" / "pilot"
    store.mkdir(parents=True, exist_ok=True, mode=0o700)
    secret_file = store / "settings.json"
    if not secret_file.exists():
        if (store / "pilot.sqlite3").exists():
            raise SystemExit("Restore your existing pilot settings before restarting.")
        with secret_file.open("x") as f:
            json.dump(
                {
                    key: secrets.token_urlsafe(32)
                    for key in ("SH_SECRET_KEY", "SH_FILE_KEY", "SH_SETUP_CODE", "SH_RECRUITER_INVITE")
                },
                f,
            )
    config = json.loads(secret_file.read_text())
    if sys.argv[1:] == ["info"]:
        if not sys.stdout.isatty():
            raise SystemExit("Use an interactive private terminal. Do not redirect access codes.")
        print("Use fictional data. Keep the following codes private.")
        print("One-time setup", f"https://{hostname}/setup")
        print("Operator code", config["SH_SETUP_CODE"])
        print("Recruiter invitation", config["SH_RECRUITER_INVITE"])
        print("MCP address", f"https://{hostname}/mcp")
        print(
            "Only make port 3000 public when you are ready to test with ChatGPT. Stop the Codespace afterwards."
        )
        return
    if sys.argv[1:] != ["start"]:
        raise SystemExit("Use python pilot.py info or .venv/bin/python pilot.py start")
    # Do not pass GitHub credentials or any other provider keys to the public app.
    clean = {
        k: v
        for k, v in os.environ.items()
        if k in ("PATH", "HOME", "LANG", "CODESPACES", "CODESPACE_NAME", "VIRTUAL_ENV", "TMPDIR")
    }
    os.environ.clear()
    os.environ.update(
        clean,
        **config,
        SH_DATABASE=str(store / "pilot.sqlite3"),
        SH_TRUSTED_HOSTS=hostname + ",127.0.0.1,localhost",
        SH_PUBLIC_URL="https://" + hostname,
        SH_BEHIND_PROXY="1",
        SH_LOCAL_AI="1",
        SH_EXTERNAL_AI="0",
        SH_AI_DAILY_LIMIT="0",
        SH_RESUME_RETENTION_DAYS="7",
        SH_DEMO_ENABLED="0",
        SH_DEVELOPMENT="0",
        PORT="3000",
    )
    from hosted import supervise

    supervise(target="pilot_asgi:app", bind="127.0.0.1")


if __name__ == "__main__":
    main()
