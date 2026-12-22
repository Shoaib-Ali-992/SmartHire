"""Run a single, low-memory SmartHire pilot on a persistent Railway volume."""

import os
import ipaddress
from pathlib import Path
import re

from hosted import supervise


def mail_problem(response):
    # Return allowlisted categories only. Never log Brevo payloads or request headers.
    if response.status_code == 429:
        return "rate limited"
    try:
        problem = response.json()
    except ValueError:
        return "no diagnostic"
    if not isinstance(problem, dict):
        return "no diagnostic"
    message = str(problem.get("message", "")).lower()
    if re.search(r"\bip(?:s)?\b|ip.address|authorized_ips|unrecognised|unrecognized", message):
        for raw in re.findall(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?!\w)",message):
            try:
                ip=ipaddress.ip_address(raw)
                if ip.is_global:
                    return f"IP authorization required for {ip}"
            except ValueError:
                pass
        return "IP authorization required"
    if "key" in message and any(term in message for term in
                                ("invalid", "not found", "missing", "expired", "deactivated", "disabled")):
        return "key rejected"
    if any(term in message for term in ("permission", "scope", "access denied", "privilege")):
        return "sender permission required"
    if "account" in message and any(term in message for term in ("activated","blocked","suspended")):
        return "account approval required"
    return "authentication failed" if response.status_code in (401,403) else "no diagnostic"


def verified_sender(key):
    """Allow automatic setup only when Brevo has exactly one active sender."""
    import requests
    try:
        with requests.Session() as http:
            http.trust_env = False
            response = http.get("https://api.brevo.com/v3/senders",
                                headers={"api-key":key}, timeout=(3,6), allow_redirects=False)
            if response.status_code != 200:
                problem = mail_problem(response)
                print(f"Email setup: sender check returned HTTP {response.status_code} - {problem}", flush=True)
                return None if problem.startswith("IP authorization required") else ""
            senders = response.json()["senders"]
            addresses = {s["email"].strip() for s in senders if s.get("active") is True}
            if len(addresses) == 1:
                email = addresses.pop()
                if re.fullmatch(r"[^\s<>@]+@[^\s<>@]+\.[^\s<>@]+",email):
                    print("Email setup: one active sender confirmed",flush=True)
                    return email
            print("Email setup: select one verified sender with SMTP_FROM",flush=True)
    except (requests.RequestException, KeyError, ValueError, TypeError, AttributeError):
        print("Email setup: sender lookup unavailable",flush=True)
    return ""


def configured(env):
    domain = env.get("RAILWAY_PUBLIC_DOMAIN", "").lower()
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.up\.railway\.app", domain):
        raise SystemExit("Generate the Railway HTTPS domain before deploying.")
    if env.get("RAILWAY_VOLUME_MOUNT_PATH") != "/data":
        raise SystemExit("Attach a persistent Railway volume at /data before deploying.")
    database=env.get("SH_DATABASE") or env.get("DATABASE_URL","")
    if not database.startswith(("postgresql://","postgres://")):
        raise SystemExit("Connect PostgreSQL through SH_DATABASE before switching to SmartHire 2.")
    names = ("SH_SECRET_KEY", "SH_FILE_KEY", "SH_SETUP_CODE", "SH_RECRUITER_INVITE")
    if not env.get("SH_RECRUITER_INVITE"):
        names = names[:-1]
    keys = {name: env.get(name, "") for name in names}
    if len(set(keys.values())) != len(keys) or any(
        not re.fullmatch(r"[a-zA-Z0-9_-]{43}", value) for value in keys.values()
    ):
        raise SystemExit("Set independent URL-safe 32-byte secrets in Railway variables.")
    port = env.get("PORT", "3000")
    if not re.fullmatch(r"[1-9][0-9]{3,4}", port) or not 1024 <= int(port) <= 65535:
        raise SystemExit("Choose a valid unprivileged Railway port.")
    optional = {}
    credential = (env.get("BREVO_API_KEY") or env.get("barvo") or "").strip()
    if not env.get("BREVO_API_KEY") and credential and not credential.startswith("xkeysib-"):
        print("Email setup: check the transactional API key type",flush=True)
        credential = ""
    sender = env.get("SMTP_FROM","").strip() or (verified_sender(credential) if credential else "")
    if credential and sender is None:
        optional.update(BREVO_API_KEY=credential, SH_MAIL_PENDING="1")
    elif credential and sender:
        optional.update(BREVO_API_KEY=credential, SMTP_FROM=sender)
    elif env.get("SH_ENABLE_SMTP") == "1":
        if not env.get("SMTP_HOST") or not env.get("SMTP_FROM"):
            raise SystemExit("Configure the SMTP host and sender before enabling email.")
        optional.update({key: env[key] for key in ("SMTP_HOST","SMTP_FROM","SMTP_PORT","SMTP_USERNAME",
                                                  "SMTP_PASSWORD","SMTP_TLS_MODE") if env.get(key)})
    if env.get("SH_ENABLE_BILLING") == "1":
        if not env.get("STRIPE_SECRET_KEY") or not env.get("STRIPE_WEBHOOK_SECRET"):
            raise SystemExit("Configure both Stripe secrets before enabling billing.")
        optional.update({key: env[key] for key in (
            "STRIPE_SECRET_KEY","STRIPE_WEBHOOK_SECRET","STRIPE_PRICE_APPLICANT","STRIPE_PRICE_RECRUITER",
            "STRIPE_TIER_STUDENT","STRIPE_TIER_PROFESSIONAL","STRIPE_TIER_RECRUITER","STRIPE_TIER_ENTERPRISE"
        ) if env.get(key)})
    return {
        **optional,
        **keys,
        "SH_DATABASE": database,
        "SH_DEPLOYMENT": "railway",
        "SH_TRUSTED_HOSTS": domain + ",healthcheck.railway.app,127.0.0.1,localhost",
        "SH_PUBLIC_URL": "https://" + domain,
        "SH_BEHIND_PROXY": "1",
        "SH_LOCAL_AI": "0",
        "SH_API_ONLY_REVIEWS": "1",
        "SH_EXTERNAL_AI": "0",
        "SH_WORKSPACE_AI": "1" if env.get("SH_WORKSPACE_AI","1") == "1" else "0",
        "SH_PERSONAL_AI": "1" if env.get("SH_PERSONAL_AI", "1") == "1" else "0",
        "SH_AI_DAILY_LIMIT": "0",
        "SH_RESUME_RETENTION_DAYS": "0",
        "SH_DEMO_ENABLED": "0",
        "SH_DEVELOPMENT": "0",
        "OPENBLAS_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "TOKENIZERS_PARALLELISM": "false",
        "PORT": port,
    }


def prepare_volume():
    root = Path("/data")
    # A Docker image can contain an empty /data even without the persistent disk.
    mounts = Path("/proc/self/mountinfo")
    mounted = root.is_mount() or (
        mounts.exists() and any(
            line.split()[4] == str(root) for line in mounts.read_text().splitlines()
        )
    )
    if root.is_symlink() or not mounted:
        raise SystemExit("No volume mounted at /data. Refusing to use ephemeral storage.")
    store = root / "smarthire"
    os.umask(0o077)
    store.mkdir(mode=0o700, exist_ok=True)
    if store.is_symlink() or not store.is_dir():
        raise SystemExit("Invalid application storage directory.")
    # Some volumes start with root ownership. Grant only our subdirectory.
    if os.geteuid() == 0:
        os.chown(store, 10001, 10001, follow_symlinks=False)
        os.setgroups([])
        os.setgid(10001)
        os.setuid(10001)
    if os.geteuid() != 10001 or not os.access(store, os.R_OK | os.W_OK | os.X_OK):
        raise SystemExit("Check the volume permissions for the SmartHire service account.")
    store.chmod(0o700)


def main():
    settings = configured(os.environ)
    prepare_volume()
    keep = {k: v for k, v in os.environ.items() if k in (
        "PATH", "LANG", "PYTHONDONTWRITEBYTECODE", "PYTHONUNBUFFERED", "TZ", "TMPDIR"
    )}
    allow_import = os.getenv("SH_MIGRATE_V1") == "1"
    os.environ.clear()
    os.environ.update(keep, **settings)
    from cutover import ensure_postgres
    try:
        ensure_postgres(Path("/data/smarthire"), settings["SH_DATABASE"], allow_import)
    except Exception as error:
        # Never log connection strings, provider credentials, row values or resume content.
        print("SmartHire migration stopped:", type(error).__name__, getattr(error, "sqlstate", ""), flush=True)
        raise SystemExit("No traffic admitted. Check migration diagnostics and the previous volume.") from None
    supervise()


if __name__ == "__main__":
    main()
