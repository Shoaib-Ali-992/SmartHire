"""Account notices and optional, short-lived Brevo delivery checks."""
import html
import logging
import os
import re
import time

import requests
from db import write

LOG = logging.getLogger(__name__)


def welcome(queue, c, uid, role):
    if role == "applicant":
        intro = ("Your applicant account is ready. Your email has been verified.")
        action = ("Upload your resume or start a draft in Resume builder. Your private resume stays "
                  "in your workspace until you choose to share it. Review each application before submitting.")
    else:
        intro = "Your recruiter account is ready. Your email has been verified."
        action = ("Add your company details in Settings, then post your first job. "
                  "Company approval is separate from email verification.")
    queue(c, "welcome:"+uid, uid, "Welcome to SmartHire — email verified",
          intro+"\n\n"+action+"\n\nFor extra protection, set up two-factor authentication in Settings. "
          "If you did not create this account, reset your password and contact support.")


def password_changed(queue, c, uid, event_id):
    queue(c, "changed:"+event_id, uid, "Your SmartHire password was reset",
          "Your SmartHire password was changed. Previous sign-in sessions have been closed.\n\n"
          "If this was you, no further action is needed. Otherwise, reset your password immediately "
          "and contact support. Never share a verification code.")


def render(mail):
    kind = mail["id"].split(":", 1)[0]
    if kind not in {"signup", "recover", "welcome", "changed"}:
        return None
    heading = html.escape(mail["subject"])
    paragraphs = [html.escape(p) for p in mail["body"].split("\n\n")]
    if kind in {"signup", "recover"}:
        paragraphs[0] = re.sub(r"\b([0-9]{6})\b\.?", r'<strong style="display:block;color:#5032b7;'
                               r'font-size:32px;letter-spacing:5px;padding:16px 0">\1</strong>', paragraphs[0])
    content = "".join(f'<p style="margin:16px 0">{p}</p>' for p in paragraphs)
    origin = os.getenv("SH_PUBLIC_URL", "").rstrip("/")
    if kind in {"welcome", "changed"} and re.fullmatch(r"https://[a-zA-Z0-9.-]+", origin):
        label = "Open SmartHire" if kind == "welcome" else "Review account security"
        content += (f'<a href="{origin}/signin" style="display:inline-block;color:white;background:#5032b7;'
                    f'padding:12px 19px;border-radius:8px;text-decoration:none">{label}</a>')
    return ('<!doctype html><html lang="en"><body style="background:#f6f6fb;padding:20px">'
            '<div style="font:16px/1.55 Arial,sans-serif;max-width:510px;margin:auto;background:white;'
            'color:#242337;border-radius:14px;border-top:5px solid #6345cf;padding:26px">'
            '<b style="color:#5032b7">SmartHire</b>'
            f'<h1 style="font-size:23px">{heading}</h1>{content}'
            '<p style="color:#64647c;font-size:13px;margin-top:26px">SmartHire · Account security</p>'
            '</div></body></html>')


def receipt(message):
    """Only report verified events for this message. Never log addresses or provider responses."""
    try:
        with requests.Session() as http:
            http.trust_env = False
            response = http.get("https://api.brevo.com/v3/smtp/statistics/events",
                                params={"messageId":message, "limit":20},
                                headers={"api-key":os.environ["BREVO_API_KEY"]},
                                timeout=(3,5), allow_redirects=False)
            if response.status_code in (401,403):
                return "unknown"
            if response.status_code != 200:
                return None
            events = {str(x.get("event","")).lower() for x in response.json()["events"]
                      if isinstance(x,dict) and x.get("messageId")==message}
    except (ValueError, TypeError, KeyError, requests.RequestException):
        return None
    if "delivered" in events:
        return "delivered"
    if events & {"hardbounce","hard_bounce","blocked","invalid","error","failed"}:
        return "failed"
    return None


def check_one(c):
    stamp = int(time.time())
    with write(c):
        row = c.execute("""UPDATE signup_receipts SET checks=checks+1, due=?
              WHERE ticket=(SELECT r.ticket FROM signup_receipts r JOIN pending_signups p
              ON p.id=r.ticket AND p.challenge=r.challenge WHERE p.expires>? AND r.due<=?
              AND r.checks<3 AND r.state='accepted' ORDER BY r.due LIMIT 1)
              RETURNING challenge,message""", (stamp+30, stamp, stamp)).fetchone()
    if not row:
        return False
    result = receipt(row["message"])
    if result:
        with write(c):
            changed = c.execute("UPDATE signup_receipts SET state=?,message='' WHERE challenge=?",
                                (result,row["challenge"])).rowcount
        if changed:
            LOG.info("Sign-up delivery event %s", result)
    return True
