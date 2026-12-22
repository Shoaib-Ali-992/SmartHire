"""Poll the database for resume processing and optional email delivery."""

import argparse
import review_jobs
import resume_studio
import ai_records, ai_providers
from contextlib import closing
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from hashlib import sha256
import json
import logging
import os
import smtplib
import ssl
import time
from uuid import uuid4

from db import application_event, connect, initialize, json_text, write
from screening import ResumeError, extract_text
import account_access as access
import signup
import account_mail
from server import now, queue_email
from storage import unlock, protect, daily_backup, file_key

LEASE = 240
MAX_EMAIL_ATTEMPTS = 8
LOG = logging.getLogger("smarthire.worker")


def screen_one(conn):
    stamp = int(time.time())
    lease = str(uuid4())
    with write(conn):
        task = conn.execute(
            """SELECT a.id,j.owner,a.kind,a.resume,a.criteria,a.job_snapshot,j.title,j.description,j.experience,u.name,u.email
               FROM applications a JOIN jobs j ON a.job_id=j.id JOIN users u ON u.id=a.applicant_id
               WHERE a.processing='Queued' OR (a.processing='Processing' AND a.lease_until<=?)
               ORDER BY a.applied LIMIT 1""",
            (stamp,),
        ).fetchone()
        if not task:
            return False
        conn.execute(
            "UPDATE applications SET processing='Processing',lease_key=?,lease_until=? WHERE id=?",
            (lease, stamp + LEASE, task["id"]),
        )
    try:
        text = extract_text(task["kind"], unlock(task["resume"]))
    except ResumeError as error:
        LOG.info("Application document requires manual review")
        with write(conn):
            stamp = now()
            updated = conn.execute(
                """UPDATE applications SET processing='Needs attention',issue=?,updated=?,
                lease_key=NULL,lease_until=NULL WHERE id=? AND lease_key=?""",
                (str(error), stamp, task["id"], lease),
            )
            if updated.rowcount:
                application_event(conn, task["id"], "Resume needs manual review", stamp)
        return True

    criteria = (
        json.loads(task["job_snapshot"])
        if task["job_snapshot"]
        else {
            "title": task["title"],
            "description": task["description"],
            "experience": task["experience"],
            "skills": json.loads(task["criteria"]),
        }
    )
    if resume_studio.enabled():
        # Receiving an application authorizes file processing only. A recruiter
        # must explicitly request and pay for a separate provider assessment.
        with write(conn):
            updated = conn.execute("""UPDATE applications SET processing='Ready',score=NULL,
                matched='[]',missing='[]',feedback=NULL,questions='[]',profile=NULL,evidence=NULL,
                analysis_source='Document received',coaching=NULL,insights=NULL,updated=?,
                issue=NULL,lease_key=NULL,lease_until=NULL WHERE id=? AND lease_key=?""",
                (now(),task["id"],lease))
            if updated.rowcount:
                application_event(conn,task["id"],"Resume available for review",now())
        return True
    result = ai_providers.analyze(conn, "application", text, criteria, task["name"], task["email"])
    with write(conn):
        stamp = now()
        updated = conn.execute(
            """UPDATE applications SET processing='Ready',score=?,matched=?,missing=?,feedback=?,questions=?,
            profile=?,evidence=?,analysis_source=?,coaching=?,insights=?,updated=?,issue=NULL,lease_key=NULL,lease_until=NULL
            WHERE id=? AND lease_key=?""",
            (
                result["score"],
                json_text(result["matched"]),
                json_text(result["missing"]),
                result["feedback"],
                json_text(result["questions"]),
                json_text(result["profile"]),
                json_text(result["evidence"]),
                result["source"],
                json_text(result["coaching"]),
                json_text(result["insights"]),
                stamp,
                task["id"],
                lease,
            ),
        )
        if updated.rowcount:
            try:
                ref = ai_records.candidate(conn, task["owner"], task["id"])
                ai_records.save_automatic(conn, ref, result, False)
            except ai_records.Refused:
                pass
            application_event(conn, task["id"], "Resume screened", stamp)
    return True


def review_one(conn):
    """Process one private file. A replacement or deletion invalidates the lease."""
    stamp = int(time.time())
    lease = str(uuid4())
    with write(conn):
        item = conn.execute(
            """SELECT r.id,r.applicant_id,r.target,p.kind,p.resume,u.name FROM private_reviews r
               JOIN private_resumes p ON p.applicant_id=r.applicant_id AND p.revision=r.revision
               JOIN users u ON u.id=r.applicant_id
               WHERE r.processing='Queued' OR (r.processing='Processing' AND r.lease_until<=?)
               ORDER BY r.updated LIMIT 1""",
            (stamp,),
        ).fetchone()
        if not item:
            return False
        conn.execute(
            "UPDATE private_reviews SET processing='Processing',lease=?,lease_until=? WHERE id=?",
            (lease, stamp + LEASE, item["id"]),
        )
    try:
        text = extract_text(item["kind"], unlock(item["resume"]))
        if resume_studio.enabled():
            # Extract and check readability only. A provider failure must never produce a score.
            analysis = {"apiOnly": True}
        else:
            analysis = ai_providers.analyze(conn, "private", text, json.loads(item["target"]), item["name"])
        from career import compatibility
        analysis["ats"] = compatibility(text, json.loads(item["target"])["skills"], preview=False)
        if resume_studio.enabled():
            for key in ("match", "score"):
                analysis["ats"].pop(key, None)
        analysis.pop("questions", None)
        result, status, issue = json_text(analysis), "Ready", None
    except ResumeError as error:
        result, status, issue = None, "Needs attention", str(error)
    with write(conn):
        updated = conn.execute(
            """UPDATE private_reviews SET processing=?,result=?,issue=?,updated=?,lease=NULL,lease_until=NULL
               WHERE id=? AND lease=?""",
            (status, result, issue, now(), item["id"], lease),
        )
        if updated.rowcount and result and not resume_studio.enabled():
            ref = ai_records.private(conn, item["applicant_id"])
            job_id = json.loads(item["target"]).get("job_id")
            if job_id and conn.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone():
                ref["job_id"] = job_id
            ai_records.save_automatic(conn, ref, analysis, True)
    return True


def answer_one(conn):
    """Offline demo coaching only."""
    if resume_studio.enabled():
        return False
    from intelligence import answer_question

    now_seconds = int(time.time())
    with write(conn):
        item = conn.execute(
            """SELECT q.id,q.question,r.result,r.target FROM ai_questions q
            JOIN private_reviews r ON r.id=q.review_id AND r.processing='Ready'
            WHERE q.response_id IS NULL AND q.local_answer IS NULL AND q.share=0 AND q.lease_until<=?
            ORDER BY q.created LIMIT 1""", (now_seconds,)
        ).fetchone()
        if not item:
            return False
        until = now_seconds + LEASE
        conn.execute("UPDATE ai_questions SET lease_until=? WHERE id=?", (until, item["id"]))
    try:
        answer = answer_question(unlock(bytes(item["question"])).decode(), json.loads(item["result"]),
                                 json.loads(item["target"]), ai_providers.active(conn, "private") == "mini")
    except Exception as exc:
        LOG.warning("Local question unavailable (%s)", type(exc).__name__)
        answer = {"source": "SmartHire", "text": "Open your resume review and practice guide for this file."}
    with write(conn):
        conn.execute(
            """UPDATE ai_questions SET local_answer=?,lease_until=0
            WHERE id=? AND lease_until=? AND response_id IS NULL AND share=0""",
            (protect(json_text(answer).encode()), item["id"], until),
        )
    return True


def enqueue_digest(conn, start, end):
    with write(conn):
        rows = conn.execute(
            """SELECT j.owner,j.title,COUNT(*) AS count FROM applications a JOIN jobs j ON j.id=a.job_id
            WHERE a.applied>=? AND a.applied<? GROUP BY j.owner,j.id ORDER BY j.title""",
            (start.isoformat(timespec="seconds"), end.isoformat(timespec="seconds")),
        ).fetchall()
        recipients = {}
        for row in rows:
            recipients.setdefault(row["owner"], []).append(row)
        date = start.date().isoformat()
        for owner, jobs in recipients.items():
            count = sum(job["count"] for job in jobs)
            counts = "\n".join(f"{job['title']}: {job['count']}" for job in jobs)
            queue_email(
                conn,
                f"summary:{owner}:{date}",
                owner,
                "SmartHire daily summary",
                f"New applications on {date} UTC: {count}\n\n{counts}\n\nSign in to review them.",
            )


def mail_one(conn):
    stamp = int(time.time())
    lease = str(uuid4())
    with write(conn):
        mail = conn.execute(
            """SELECT o.*,u.email FROM outbox o JOIN users u ON u.id=o.user_id
            WHERE o.sent_at IS NULL AND o.attempts<? AND o.next_attempt<=?
                AND (o.lease_until IS NULL OR o.lease_until<=?)
            ORDER BY o.next_attempt LIMIT 1""",
            (MAX_EMAIL_ATTEMPTS, stamp, stamp),
        ).fetchone()
        if not mail:
            return False
        conn.execute(
            "UPDATE outbox SET lease_key=?,lease_until=? WHERE id=?", (lease, stamp + LEASE, mail["id"])
        )
    try:
        outgoing = access.recovery_message(conn,mail) if mail["id"].startswith("recover:") else mail
        if outgoing is not None:
            dispatch_mail(outgoing)
    except (OSError, smtplib.SMTPException, ValueError):
        attempts = mail["attempts"] + 1
        LOG.warning("Mail delivery unsuccessful (attempt %s)", attempts)
        with write(conn):
            conn.execute(
                """UPDATE outbox SET attempts=?,next_attempt=?,lease_key=NULL,lease_until=NULL
                WHERE id=? AND lease_key=?""",
                (attempts, stamp + min(3600, 30 * 2**attempts), mail["id"], lease),
            )
    else:
        with write(conn):
            conn.execute(
                "UPDATE outbox SET sent_at=?,body=char(0),lease_key=NULL,lease_until=NULL WHERE id=? AND lease_key=?",
                (now(), mail["id"], lease),
            )
    return True


def dispatch_mail(mail):
    if os.getenv("BREVO_API_KEY"):
        # Transactional mail over HTTPS, including on hosts that block SMTP.
        import requests
        payload = dict(sender=dict(name="SmartHire",email=os.environ["SMTP_FROM"]),
                       to=[dict(email=mail["email"])],subject=mail["subject"],textContent=mail["body"])
        rich = account_mail.render(mail)
        if rich:
            payload["htmlContent"] = rich
        try:
            with requests.Session() as http:
                http.trust_env = False
                result = http.post("https://api.brevo.com/v3/smtp/email",json=payload,
                    headers={"api-key":os.environ["BREVO_API_KEY"]},timeout=(4,10),allow_redirects=False)
                if result.status_code != 201:
                    raise OSError("Email delivery failed")
                try:
                    result_data = result.json()
                    return result_data.get("messageId") if isinstance(result_data,dict) else None
                except ValueError:
                    return None
        except requests.RequestException:
            raise OSError("Email delivery failed") from None
        return
    message = EmailMessage()
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = mail["email"]
    message["Subject"] = mail["subject"]
    message["Message-ID"] = "<" + sha256(mail["id"].encode()).hexdigest() + "@smarthire>"
    message.set_content(mail["body"])
    rich = account_mail.render(mail)
    if rich:
        message.add_alternative(rich,subtype="html")
    hostname = os.environ["SMTP_HOST"]
    implicit_tls = os.getenv("SMTP_TLS_MODE", "starttls") == "implicit"
    context = ssl.create_default_context()
    port = int(os.getenv("SMTP_PORT", "465" if implicit_tls else "587"))
    connection = (
        smtplib.SMTP_SSL(hostname, port, timeout=10, context=context)
        if implicit_tls
        else smtplib.SMTP(hostname, port, timeout=10)
    )
    with connection as smtp:
        if not implicit_tls:
            smtp.starttls(context=context)
        username = os.getenv("SMTP_USERNAME")
        if username:
            smtp.login(username, os.getenv("SMTP_PASSWORD", ""))
        smtp.send_message(message)


def expire_resumes(conn, days):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
    with write(conn):
        conn.execute("DELETE FROM review_history WHERE created<?", (cutoff,))
        conn.execute("DELETE FROM past_reviews WHERE created<?", (cutoff,))
        conn.execute("DELETE FROM bulk_review WHERE created<?", (cutoff,))
        conn.execute("DELETE FROM private_resumes WHERE uploaded<?", (cutoff,))
        conn.execute(
            """UPDATE applications SET resume=x'' WHERE COALESCE(resume_updated,applied)<? AND length(resume)>0
               AND processing IN ('Ready','Needs attention')""",
            (cutoff,),
        )
        conn.execute(
            "DELETE FROM ai_results WHERE application_id IN (SELECT id FROM applications WHERE length(resume)=0)"
        )


def recheck_mail():
    flag = os.getenv("SH_MAIL_READY")
    if not flag or not os.path.isfile(flag + ".probe"):
        return False
    os.unlink(flag + ".probe")
    from railway_start import verified_sender
    address = verified_sender(os.environ["BREVO_API_KEY"])
    if not address:
        return False
    os.environ["SMTP_FROM"] = address
    with open(flag, "w", encoding="ascii") as active:
        active.write("ready")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Process one polling cycle and exit.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    path = os.environ.get("SH_DATABASE","")
    if not path.startswith(("postgresql://","postgres://")):
        raise SystemExit("Set SH_DATABASE to a PostgreSQL connection URL.")
    file_key()
    initialize(path)
    smtp_enabled = bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM"))
    otp_enabled = bool(os.getenv("BREVO_API_KEY") and os.getenv("SMTP_FROM"))
    retention_days = int(os.getenv("SH_RESUME_RETENTION_DAYS", "0"))
    next_cleanup = 0
    last_maintenance = None
    LOG.info("SmartHire worker started. Email delivery %s.", "enabled" if smtp_enabled or otp_enabled else "disabled")
    while True:
        with closing(connect(path)) as conn:
            conn.execute("""INSERT INTO worker_health VALUES ('main',?) ON CONFLICT(id)
                         DO UPDATE SET updated=excluded.updated""", (int(time.time()),))
            if time.time() >= next_cleanup:
                with write(conn):
                    conn.execute("DELETE FROM pending_signups WHERE expires<=?",(int(time.time()),))
                next_cleanup = time.time()+60
            if not otp_enabled and os.getenv("SH_MAIL_READY"):
                otp_enabled = recheck_mail()
            work_found = False
            if smtp_enabled or otp_enabled:
                work_found = signup.mail_one(conn, dispatch_mail)
                work_found = mail_one(conn) or work_found
                if otp_enabled and not work_found:
                    work_found = account_mail.check_one(conn)
            work_found = screen_one(conn) or work_found
            work_found = review_one(conn) or work_found
            work_found = answer_one(conn) or work_found
            work_found = review_jobs.process(conn) or work_found
            current = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
            if current != last_maintenance:
                with write(conn):
                    conn.execute("DELETE FROM recovery_codes WHERE expires<=?",(int(time.time()),))
                    conn.execute("DELETE FROM login_sessions WHERE expires<=?", (int(time.time()),))
                    conn.execute("DELETE FROM workspace_meter WHERE period<?", ((current-timedelta(days=31)).date().isoformat(),))
                    conn.execute("DELETE FROM api_meter WHERE period<?", ((current-timedelta(days=31)).date().isoformat(),))
                daily_backup(conn, path)
                if retention_days > 0:
                    expire_resumes(conn, retention_days)
                if smtp_enabled:
                    enqueue_digest(conn, current - timedelta(days=1), current)
                last_maintenance = current
        if args.once:
            return
        if not work_found:
            time.sleep(2)


if __name__ == "__main__":
    main()
