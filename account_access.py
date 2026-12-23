"""Password challenges, optional referral attribution and explicit daily boosts."""
import base64
from datetime import datetime, timezone
import hmac
import os
import secrets
import time
from uuid import uuid4

REWARD = 5
MONTHLY_MAX = 10
SUBJECT = "Your SmartHire password reset code"

SCHEMA = """
CREATE TABLE IF NOT EXISTS pending_signups(
 id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, role TEXT NOT NULL CHECK(role IN ('applicant','recruiter')),
 name TEXT NOT NULL, password_hash TEXT NOT NULL, promoter TEXT REFERENCES users(id) ON DELETE SET NULL,
 issued INTEGER NOT NULL, expires INTEGER NOT NULL, challenge TEXT UNIQUE NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0, next_attempt INTEGER NOT NULL,
 sends INTEGER NOT NULL DEFAULT 0, sent INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS signup_expiry ON pending_signups(expires);
CREATE TABLE IF NOT EXISTS signup_receipts(
 ticket TEXT PRIMARY KEY REFERENCES pending_signups(id) ON DELETE CASCADE,
 challenge TEXT UNIQUE NOT NULL, message TEXT NOT NULL, due INTEGER NOT NULL,
 checks INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT 'accepted'
);
CREATE TABLE IF NOT EXISTS recovery_codes(
 user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, challenge TEXT UNIQUE NOT NULL,
 version INTEGER NOT NULL, expires INTEGER NOT NULL, attempts INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS referral_accounts(
 owner TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, code TEXT UNIQUE NOT NULL,
 credits INTEGER NOT NULL DEFAULT 0 CHECK(credits>=0), earned INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS referral_signups(
 invitee TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
 promoter TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, state TEXT NOT NULL,
 CHECK(invitee<>promoter)
);
CREATE INDEX IF NOT EXISTS referral_owner ON referral_signups(promoter,state);
CREATE TABLE IF NOT EXISTS referral_awards(
 address_tag TEXT PRIMARY KEY, promoter TEXT REFERENCES users(id) ON DELETE SET NULL, month TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS referral_month ON referral_awards(promoter,month);
CREATE TABLE IF NOT EXISTS referral_boosts(
 sid TEXT PRIMARY KEY REFERENCES login_sessions(digest) ON DELETE CASCADE,
 revision TEXT NOT NULL, period TEXT NOT NULL, extra INTEGER NOT NULL
);
"""


def email_ready(config):
    flag = os.getenv("SH_MAIL_READY")
    return config["MAIL_ENABLED"] or config.get("RECOVERY_MAIL", False) or bool(flag and os.path.isfile(flag))


def recovery_seed(secret):
    return hmac.digest(secret.encode(), b"smarthire/recovery/v1", "sha256").hex()


def pin(seed, challenge):
    # Domain-separated server-side code. The outbox contains only the random challenge ID.
    digest = hmac.digest(seed.encode(), ("reset-v1:" + challenge).encode(), "sha256")
    return f"{int.from_bytes(digest[:8], 'big') % 1000000:06d}"


def issue(c, email, enqueue):
    user = c.execute("SELECT id, auth_version FROM users WHERE email=?", (email,)).fetchone()
    if not user:
        return
    uid, challenge = user["id"], str(uuid4())
    c.execute("""INSERT INTO recovery_codes VALUES(?,?,?,?,0)
        ON CONFLICT(user_id) DO UPDATE SET challenge=excluded.challenge,version=excluded.version,
        expires=excluded.expires,attempts=0""", (uid,challenge,user["auth_version"],int(time.time())+600))
    c.execute("DELETE FROM account_tokens WHERE user_id=? AND kind='reset'", (uid,))
    c.execute("DELETE FROM outbox WHERE user_id=? AND sent_at IS NULL AND (substr(id,1,8)='recover:' OR substr(id,1,6)='reset:')",(uid,))
    enqueue(c, "recover:"+challenge, uid, SUBJECT, "Password recovery")


def recovery_message(c, mail):
    challenge = mail["id"].split(":",1)[1]
    if not c.execute("SELECT 1 FROM recovery_codes WHERE challenge=? AND user_id=? AND expires>? AND attempts<5",
                     (challenge,mail["user_id"],int(time.time()))).fetchone():
        return None
    seed = os.getenv("SH_RECOVERY_SEED") or recovery_seed(os.environ.get("SH_SECRET_KEY",""))
    if not os.getenv("SH_RECOVERY_SEED") and not os.getenv("SH_SECRET_KEY"):
        raise ValueError("Email recovery is unavailable")
    code = pin(seed,challenge)
    return dict(dict(mail),body=f"Your SmartHire password reset code is {code}.\n\n"
                "It expires 10 minutes after you requested it. Only the newest code works. "
                "Never share this code with anyone.\n\nIf you did not request this, ignore this email.")


def reset_digest(ticket, csrf):
    return "verified:" + hmac.digest(csrf.encode(), ticket.encode(), "sha256").hex()


def verify_reset_code(c, email, code, secret, csrf):
    # Invalid guesses must commit too. The caller raises errors outside the transaction.
    row = c.execute("""UPDATE recovery_codes SET attempts=attempts+1
        WHERE user_id=(SELECT id FROM users WHERE email=?) AND attempts<5 AND expires>?
        AND version=(SELECT auth_version FROM users WHERE email=?)
        RETURNING user_id,challenge""",(email,int(time.time()),email)).fetchone()
    if not row or not hmac.compare_digest(pin(recovery_seed(secret),row["challenge"]),code):
        return None
    # Retire the OTP immediately. A replacement code overwrites this same row.
    ticket = secrets.token_urlsafe(32)
    c.execute("""UPDATE recovery_codes SET challenge=?, attempts=5, expires=?
                 WHERE user_id=? AND challenge=?""",
              (reset_digest(ticket, csrf), int(time.time())+300, row["user_id"], row["challenge"]))
    return ticket


def redeem_reset(c, ticket, csrf):
    row = c.execute("""DELETE FROM recovery_codes WHERE challenge=? AND expires>? AND attempts=5
        AND version=(SELECT auth_version FROM users WHERE users.id=recovery_codes.user_id)
        RETURNING user_id""",(reset_digest(ticket, csrf), int(time.time()))).fetchone()
    return row["user_id"] if row else None


def profile(c, uid):
    row = c.execute("SELECT * FROM referral_accounts WHERE owner=?", (uid,)).fetchone()
    if not row:
        code = "SH-"+base64.b32encode(secrets.token_bytes(8)).decode().rstrip("=")
        c.execute("INSERT INTO referral_accounts(owner,code) VALUES(?,?) ON CONFLICT(owner) DO NOTHING",(uid,code))
        row = c.execute("SELECT * FROM referral_accounts WHERE owner=?", (uid,)).fetchone()
    pending = c.execute("""SELECT
        (SELECT count(*) FROM referral_signups WHERE promoter=? AND state='pending') +
        (SELECT count(*) FROM pending_signups WHERE promoter=? AND expires>? AND attempts<5) AS n""",
        (uid,uid,int(time.time()))).fetchone()
    return dict(code=row["code"],balance=row["credits"],earned=row["earned"],pending=pending["n"],
                reward=REWARD,monthly=MONTHLY_MAX)


def canonical(email):
    local, domain = email.lower().rsplit("@",1)
    local = local.split("+")[0]
    if domain in {"gmail.com","googlemail.com"}:
        local, domain = local.replace(".",""), "gmail.com"
    return local+"@"+domain


def referrer(c, supplied, email, legacy, error):
    if not isinstance(supplied, str) or len(supplied)>180:
        raise error("Check your referral code or leave it blank.")
    supplied = supplied.strip()
    if not supplied or (legacy and hmac.compare_digest(supplied.encode(),legacy.encode())):
        return None
    row = c.execute("""SELECT r.owner,u.email FROM referral_accounts r JOIN users u ON u.id=r.owner
        LEFT JOIN members m ON m.user_id=u.id WHERE r.code=? AND COALESCE(m.suspended,0)=0
        AND COALESCE(m.administrator,0)=0""",(supplied.upper(),)).fetchone()
    if not row or canonical(email)==canonical(row["email"]):
        raise error("Check your referral code or leave it blank.")
    return row["owner"]


def verified(c, uid, secret):
    row = c.execute("""UPDATE referral_signups SET state='closed' WHERE invitee=? AND state='pending'
         AND EXISTS(SELECT 1 FROM users WHERE id=? AND verified=1) RETURNING promoter""",(uid,uid)).fetchone()
    if not row:
        return
    owner = row["promoter"]
    if c.execute("SELECT 1 FROM members WHERE user_id=? AND (suspended=1 OR administrator=1)",
                 (owner,)).fetchone():
        return
    email = c.execute("SELECT email FROM users WHERE id=?", (uid,)).fetchone()["email"]
    # Prevent repeated rewards via account deletion, re-registration or an email alias.
    tag = hmac.digest(secret.encode(), ("ref-v1:"+canonical(email)).encode(), "sha256").hex()
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    c.execute("UPDATE referral_accounts SET credits=credits WHERE owner=?", (owner,))
    n = c.execute("SELECT COUNT(*) n FROM referral_awards WHERE promoter=? AND month=?", (owner,month)).fetchone()["n"]
    if n >= MONTHLY_MAX:
        return
    if c.execute("INSERT INTO referral_awards VALUES(?,?,?) ON CONFLICT(address_tag) DO NOTHING",
                 (tag,owner,month)).rowcount:
        c.execute("UPDATE referral_accounts SET credits=credits+?,earned=earned+? WHERE owner=?",
                  (REWARD,REWARD,owner))
        c.execute("UPDATE referral_signups SET state='rewarded' WHERE invitee=?", (uid,))


def boost(c, uid, row, stats, error):
    if stats["calls"] != stats["cap"] or stats["cap"]>=200:
        raise error("Redeem one credit when you reach your daily limit, up to 200 calls.",409)
    if not c.execute("UPDATE referral_accounts SET credits=credits-1 WHERE owner=? AND credits>0",(uid,)).rowcount:
        raise error("No referral credits available.",409)
    c.execute("""INSERT INTO referral_boosts VALUES(?,?,?,?)
        ON CONFLICT(sid) DO UPDATE SET revision=excluded.revision,period=excluded.period,extra=excluded.extra""",
        (row["sid"],row["revision"],stats["date"],stats["extra"]+1))

