"""Browser-bound, temporary registration. Only a verified address creates a user."""
import hmac
import os
import time
import logging
import smtplib
from uuid import uuid4

import account_access as access
import account_mail
from db import write

LIFETIME = 600
COOLDOWN = 60
INVALID = "This code is incorrect or expired. Use the latest code or request another."


def code(seed, challenge):
    return access.pin(seed, "signup:" + challenge)


def status(c, ticket):
    if not ticket:
        return None
    stamp = int(time.time())
    row = c.execute("""SELECT p.email,p.role,p.name,p.expires,p.attempts,p.issued,p.sent,p.sends,p.next_attempt,r.code,d.state
        FROM pending_signups p LEFT JOIN referral_accounts r ON r.owner=p.promoter
        LEFT JOIN signup_receipts d ON d.ticket=p.id AND d.challenge=p.challenge
        WHERE p.id=? AND p.expires>?""", (ticket, stamp)).fetchone()
    if not row:
        return None
    delivery = "queued"
    if row["sent"]:
        delivery = row["state"] if row["state"] in ("delivered","failed") else "accepted"
    elif row["state"] in ("retrying","failed"):
        delivery = row["state"]
    return dict(delivery=delivery, remaining=max(0,5-row["attempts"]), email=row["email"], role=row["role"], name=row["name"], invite=row["code"] or "",
                expiresIn=row["expires"] - stamp, locked=row["attempts"] >= 5,
                resendIn=max(0, row["issued"] + COOLDOWN - stamp))


def begin(c, ticket, email, role, name, password_hash, promoter, error):
    stamp = int(time.time())
    new = str(uuid4())
    with write(c):
        if c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise error("Unable to register this address. Try signing in or resetting your password.", 409)
        c.execute("DELETE FROM pending_signups WHERE id=? OR email=? OR expires<=?", (ticket, email, stamp))
        c.execute("""INSERT INTO pending_signups
                     (id,email,role,name,password_hash,promoter,issued,expires,challenge,next_attempt)
                     VALUES(?,?,?,?,?,?,?,?,?,?)""",
                  (new,email,role,name,password_hash,promoter,stamp,stamp+LIFETIME,str(uuid4()),stamp))
    return new


def resend(c, ticket, error):
    stamp = int(time.time())
    with write(c):
        if not c.execute("""UPDATE pending_signups SET issued=?,expires=?,challenge=?,attempts=0,
                next_attempt=?,sends=0,sent=0 WHERE id=? AND expires>? AND issued<=?""",
                (stamp, stamp+LIFETIME, str(uuid4()), stamp, ticket, stamp, stamp-COOLDOWN)).rowcount:
            raise error("Start sign-up again to get a new code.", 409)
        c.execute("DELETE FROM signup_receipts WHERE ticket=?", (ticket,))


def complete(c, ticket, supplied, secret, created, error, queue):
    uid = str(uuid4())
    with write(c):
        row = c.execute("""UPDATE pending_signups SET attempts=attempts+1
            WHERE id=? AND attempts<5 AND expires>? RETURNING *""", (ticket,int(time.time()))).fetchone()
        # Return instead of raising here so failed attempts commit.
        if not row or not hmac.compare_digest(code(access.recovery_seed(secret),row["challenge"]), supplied):
            return None
        if not c.execute("""INSERT INTO users(id,name,email,password_hash,role,created,verified)
                VALUES(?,?,?,?,?,?,1) ON CONFLICT(email) DO NOTHING""",
                (uid,row["name"],row["email"],row["password_hash"],row["role"],created)).rowcount:
            raise error("This address is registered. Sign in instead.", 409)
        if row["promoter"]:
            c.execute("INSERT INTO referral_signups VALUES(?,?,'pending')",(uid,row["promoter"]))
            access.verified(c,uid,secret)
        account_mail.welcome(queue, c, uid, row["role"])
        c.execute("DELETE FROM pending_signups WHERE id=?", (ticket,))
        return c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


def mail_one(c, dispatch):
    stamp = int(time.time())
    with write(c):
        row = c.execute("""UPDATE pending_signups SET sends=sends+1,next_attempt=?
             WHERE id=(SELECT id FROM pending_signups WHERE sent=0 AND sends<3
             AND next_attempt<=? AND expires>? AND attempts<5 ORDER BY next_attempt LIMIT 1)
             RETURNING email,challenge,sends""", (stamp+60,stamp,stamp)).fetchone()
    if not row:
        return False
    try:
        seed = os.getenv("SH_RECOVERY_SEED")
        if not seed:
            if not os.getenv("SH_SECRET_KEY"):
                raise ValueError("Email verification unavailable")
            seed = access.recovery_seed(os.environ["SH_SECRET_KEY"])
        pin = code(seed,row["challenge"])
        message = dispatch(dict(id="signup:"+row["challenge"], email=row["email"],subject="Verify your SmartHire sign-up",
                      body=f"Your SmartHire sign-up code is {pin}.\n\n"
                      "Enter it in the browser where you started sign-up. It expires after 10 minutes. "
                      "Only the newest code works. Never share this code.\n\n"
                      "If you did not request an account, ignore this email."))
    except (OSError, smtplib.SMTPException, ValueError):
        with write(c):
            c.execute("""INSERT INTO signup_receipts(ticket,challenge,message,due,state)
                SELECT id,challenge,'',0,? FROM pending_signups WHERE challenge=? AND sent=0
                ON CONFLICT(ticket) DO UPDATE SET state=excluded.state""",
                ("failed" if row["sends"]>=3 else "retrying",row["challenge"]))
        logging.getLogger(__name__).warning("Sign-up mail delivery unsuccessful (attempt %s)",row["sends"])
    else:
        with write(c):
            accepted = c.execute("UPDATE pending_signups SET sent=1 WHERE challenge=? RETURNING id",
                                 (row["challenge"],)).fetchone()
            if accepted:
                c.execute("DELETE FROM signup_receipts WHERE ticket=?",(accepted["id"],))
            if accepted and isinstance(message,str) and 0 < len(message) <= 512:
                c.execute("""INSERT INTO signup_receipts(ticket,challenge,message,due)
                             VALUES(?,?,?,?) ON CONFLICT(ticket) DO NOTHING""",
                          (accepted["id"],row["challenge"],message,int(time.time())+6))
        if accepted:
            logging.getLogger(__name__).info("Sign-up mail accepted by transport")
    return True
