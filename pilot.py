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


def setup_terminal(database, hostname):
    """The Codespace owner can initialize the same empty database without copying codes."""
    if not all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
        raise SystemExit("Run setup in the private, interactive Codespaces terminal.")
    if isinstance(database,Path) and (not database.is_file() or not (database.parent / "settings.json").is_file()):
        raise SystemExit("Wait for SmartHire to start, or run bash .devcontainer/start.sh.")
    venv = Path(__file__).resolve().parent / ".venv"
    interpreter = venv / "bin/python"
    if Path(sys.prefix).resolve() != venv.resolve() and interpreter.exists():
        os.execv(str(interpreter), [str(interpreter), str(Path(__file__).resolve()), "setup"])
    from contextlib import closing
    import getpass
    import warnings
    from db import connect
    from first_setup import create_first_admin, unused

    with closing(connect(str(database))) as conn:
        if not unused(conn):
            raise SystemExit("Already configured. Sign in at https://" + hostname + "/signin")
        print("SmartHire pilot • Use fictional records only. Paid AI is disabled.")
        print("Create the first administrator and configure API access in Settings.")
        print("Use a unique SmartHire password. Do not enter your other accounts’ password.")
        try:
            email = input("Administrator email: ")
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                password = getpass.getpass("New password (12 to 128 characters): ")
                confirm = getpass.getpass("Confirm password: ")
            if not create_first_admin(conn, email, password, confirm):
                raise SystemExit("Setup already completed.")
        except ValueError:
            raise SystemExit("Use a valid email and matching passwords of 12 to 128 characters.")
        except (getpass.GetPassWarning, KeyboardInterrupt, EOFError):
            raise SystemExit("Setup cancelled. Use a private terminal with hidden password input.")
    print("Administrator created. Sign in at https://" + hostname + "/signin")
    print("Configure an API in Settings. Keep credentials private.")


def main():
    hostname = host()
    root = Path(__file__).resolve().parent
    os.chdir(root)
    os.umask(0o077)
    store = root / "instance" / "pilot"
    database=os.environ.get("SH_DATABASE","")
    if not database.startswith(("postgresql://","postgres://")):
        raise SystemExit("Set SH_DATABASE to a dedicated test PostgreSQL database first.")
    if sys.argv[1:] == ["setup"]:
        return setup_terminal(database, hostname)
    if sys.argv[1:] not in (["info"], ["start"]):
        raise SystemExit("Use python pilot.py setup, python pilot.py info or .venv/bin/python pilot.py start")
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
        print(
            "Only make port 3000 public when you are ready to share this app. Stop the Codespace afterwards."
        )
        return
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
        SH_DATABASE=database,
        SH_TRUSTED_HOSTS=hostname + ",127.0.0.1,localhost",
        SH_PUBLIC_URL="https://" + hostname,
        SH_BEHIND_PROXY="1",
        SH_LOCAL_AI="0",
        SH_PERSONAL_AI="1",
        SH_API_ONLY_REVIEWS="1",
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
