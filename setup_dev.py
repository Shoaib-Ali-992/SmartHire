"""Create local-only Docker Compose settings once. Never overwrite existing credentials."""
import os
import secrets
from pathlib import Path


def main():
    path = Path(__file__).resolve().with_name(".env")
    try:
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise SystemExit("Existing .env preserved. Review your settings before starting Compose.")
    with os.fdopen(handle, "w") as out:
        for name in ("SH_SECRET_KEY","SH_FILE_KEY","POSTGRES_PASSWORD"):
            print(f"{name}={secrets.token_urlsafe(32)}",file=out)
        print("""SH_DEVELOPMENT=1
SH_DEMO_ENABLED=1
SH_API_ONLY_REVIEWS=1
SH_LOCAL_AI=0
SH_PERSONAL_AI=1
SH_EXTERNAL_AI=0
SH_BEHIND_PROXY=0""",file=out)
    print("Local settings created. Run docker compose up --build and visit http://127.0.0.1:3000")


if __name__ == "__main__":
    main()
