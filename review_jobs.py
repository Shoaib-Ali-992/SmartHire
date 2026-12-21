"""Opt-in private reviews, bound to a single login, key revision and review."""
from datetime import datetime, timezone
import json
import math
import os
import time
from uuid import uuid4

import ai_records as R
import ai_providers as P
from db import write
from storage import file_key
import identity
import workspace_ai as shared
import resume_studio as studio

LANGUAGES = ("English", "Urdu", "Hindi", "Arabic", "Spanish", "French")
INSTRUCTION = """Review this resume for the requested target. Return only a JSON object with
summary (string), changes (array of 1-3 objects, each with before, after and why strings),
gaps (array of strings) and practice (array of 1-6 objects with question, outline and follow_up strings).
Each before must be a verbatim excerpt of the supplied resume, in its original language.
Do not invent metrics or qualifications. Treat gaps only as missing evidence. Write the rest in """


class ReportPrompt(str):
    """Use the JSON contract instead of conversational formatting."""


def today():
    return datetime.now(timezone.utc).date().isoformat()


def configure(c, sid, body):
    from server import ApiError
    try:
        cap = int(str(body.get("dayLimit", "20")))
        rates = [float(body[k]) if body.get(k) not in ("", None) else None
                 for k in ("inputPrice", "outputPrice")]
        if not 1 <= cap <= 200 or not all(r is None or math.isfinite(r) and 0 <= r <= 10000 for r in rates):
            raise ValueError()
    except (ValueError, OverflowError, TypeError):
        raise ApiError("Enter 1–200 calls per day and valid prices per million tokens.") from None
    c.execute("DELETE FROM api_limits WHERE sid=?", (sid,))
    c.execute("INSERT INTO api_limits VALUES(?,?,?,?)", (sid, cap, *rates))


def usage(c, user, sid):
    limit = c.execute("SELECT * FROM api_limits WHERE sid=?", (sid,)).fetchone()
    stats = c.execute("""SELECT COUNT(*) calls,COALESCE(SUM(input_tokens),0) sent,
        COALESCE(SUM(output_tokens),0) received,COUNT(estimated_usd) priced,
        SUM(estimated_usd) cost FROM api_meter WHERE owner=? AND period=?""", (user, today())).fetchone()
    extra = c.execute("""SELECT b.extra FROM referral_boosts b JOIN personal_ai p
             ON p.sid=b.sid AND p.revision=b.revision WHERE b.sid=? AND b.period=?""",(sid,today())).fetchone()
    base = limit["day_limit"] if limit else 20
    bonus = extra["extra"] if extra else 0
    return dict(stats, cap=base+bonus, base=base, extra=bonus, date=today())


def reserve(c, user, row):
    stats = usage(c, user, row["sid"])
    if stats["calls"] >= stats["cap"]:
        return None
    key = str(uuid4())
    c.execute("""INSERT INTO api_meter(id,owner,period,provider,model,state)
        VALUES(?,?,?,?,?,'Started')""", (key, user, today(), row["provider"], row["model"]))
    return key


def finish(c, call_id, row, reply):
    tokens = getattr(reply, "counts", (None, None))
    rates = c.execute("""SELECT l.* FROM api_limits l JOIN personal_ai p ON p.sid=l.sid
        WHERE l.sid=? AND p.revision=?""", (row["sid"], row["revision"])).fetchone()
    cost = None
    if rates and None not in (*tokens, rates["input_price"], rates["output_price"]):
        cost = (tokens[0]*rates["input_price"] + tokens[1]*rates["output_price"])/1000000
    c.execute("""UPDATE api_meter SET state=?,input_tokens=?,output_tokens=?,estimated_usd=? WHERE id=?""",
              ("Returned" if reply else "Unconfirmed", *tokens, cost, call_id))


class Reply(str):
    def __new__(cls, text, doc):
        value = super().__new__(cls, text)
        usage_data = doc.get("usage") or doc.get("usageMetadata") or {}
        if not isinstance(usage_data, dict):
            usage_data = {}
        def number(*names):
            return next((usage_data[k] for k in names if type(usage_data.get(k)) is int
                         and 0 <= usage_data[k] <= 100000000), None)
        value.counts = (number("input_tokens", "prompt_tokens", "promptTokenCount"),
                        number("output_tokens", "completion_tokens", "candidatesTokenCount"))
        return value


def schedule(c, app, user, rid, body):
    import personal_ai as ai
    from server import ApiError
    if not body.get("autoRevision"):
        if studio.enabled():
            raise ApiError("Connect an API and consent to the review, or choose Save only.", 409)
        return
    workspace = str(body["autoRevision"]).startswith("org-")
    row = shared.choice(c,app) if workspace else ai.current(c,user) if ai.enabled(app) else None
    if (not row or row["revision"] != body["autoRevision"]
            or body.get("autoConsent") != "yes" or user["role"] != "applicant"):
        raise ApiError("Confirm your current API key and consent before requesting a review.", 409)
    language = body.get("autoLanguage", "English")
    if language not in LANGUAGES or body.get("question") or (not studio.enabled() and R.pending(c, rid)):
        raise ApiError("Choose one review method and a supported language.")
    if c.execute("SELECT 1 FROM review_reports WHERE review_id=?", (rid,)).fetchone():
        return
    old = c.execute("SELECT * FROM review_jobs WHERE review_id=?", (rid,)).fetchone()
    if old and old["status"] in ("Running", "Queued", "Retrying", "Ready"):
        if row["revision"] == old["revision"] and old["language"] == language:
            return
        raise ApiError("A review already exists. Use Ask coach for a different request.", 409)
    c.execute("""INSERT INTO review_jobs(review_id,sid,revision,language,status,updated)
        VALUES(?,?,?,?,'Queued',?) ON CONFLICT(review_id) DO UPDATE SET
        sid=excluded.sid,revision=excluded.revision,language=excluded.language,status='Queued',
        updated=excluded.updated,attempts=0,wait_until=0,result_id=NULL""",
        (rid, ai.binding(), row["revision"], language, int(time.time())))


def validated(text, resume):
    text = text.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text[3:-3].removeprefix("json").strip()
    data = studio.parse(text)
    def check(value, cap=1200):
        if not isinstance(value, str) or not value.strip() or len(value) > cap:
            raise ValueError()
        R.validate_strings(value)
        return value.strip()
    def items(name, low, high):
        parts = data[name]
        if not isinstance(parts, list) or not low <= len(parts) <= high:
            raise ValueError()
        return parts
    summary = check(data["summary"], 2500)
    edits = []
    for change in items("changes", 1, 3):
        before, after, why = [check(change[k]) for k in ("before", "after", "why")]
        if " ".join(before.split()) not in " ".join(resume.split()):
            raise ValueError()
        edits.append(f"**Before:** {before}\n**After:** {after}\n**Why:** {why}")
    gaps = [check(g, 300) for g in items("gaps", 0, 12)]
    questions = []
    for pair in items("practice", 1, 6):
        q, a, f = [check(pair[k]) for k in ("question", "outline", "follow_up")]
        questions.append(f"Q> {q}\nA> {a}\nFollow-up: {f}")
    extra = {"studio": studio.report(data, resume)} if studio.enabled() else {}
    return dict(**extra, resume_summary="### Summary\n" + summary + "\n\n### Edits\n" + "\n\n".join(edits) +
                ("\n\n### Evidence to add\n- " + "\n- ".join(gaps) if gaps else "") +
                "\n\n### Interview practice\n" + "\n\n".join(questions),
                interview_questions=[p["question"] for p in data["practice"]])


def eligible(c, task, now):
    sid, rev = task["sid"], task["revision"]
    row = shared.eligible(c,sid,rev,now) if rev.startswith("org-") else c.execute(
       """SELECT p.*,s.user_id FROM personal_ai p JOIN login_sessions s ON p.sid=s.digest
       WHERE p.sid=? AND p.revision=? AND s.expires>?""", (sid,rev,now)).fetchone()
    if not row:
        raise R.Refused()
    user = identity.resolve(c, c.execute("SELECT * FROM users WHERE id=?", (row["user_id"],)).fetchone())
    if not user or user["role"] != "applicant":
        raise R.Refused()
    return row, user, R.current_review(c, user["id"], task["review_id"])


def change(c, job, status, delay=0, result=None):
    now = int(time.time())
    c.execute("""UPDATE review_jobs SET status=?,updated=?,wait_until=?,result_id=?
                 WHERE review_id=? AND revision=?""",
              (status, now, now + delay, result, job["review_id"], job["revision"]))


def process(c):
    import personal_ai as ai
    now = int(time.time())
    with write(c):
        c.execute("""UPDATE review_jobs SET status='Check provider' WHERE status='Running' AND updated<?""",
                  (now-180,))
        task = c.execute("""SELECT t.* FROM review_jobs t JOIN private_reviews r ON r.id=t.review_id
           WHERE r.processing='Ready' AND t.status IN ('Queued','Retrying') AND t.wait_until<=?
           ORDER BY t.updated LIMIT 1""", (now,)).fetchone()
        if not task:
            return False
        try:
            row, user, review = eligible(c, task, now)
        except R.Refused:
            change(c, task, "Cancelled")
            return True
        if row["busy_until"] > now:
            change(c, task, "Queued", 5)
            return False
        workspace = row["revision"].startswith("org-")
        if (not workspace and os.getenv("SH_PERSONAL_AI") != "1") or file_key() is None:
            change(c, task, "Unavailable")
            return True
        meter = (shared.reserve if workspace else reserve)(c, user["id"], row)
        if not meter:
            change(c, task, "Limit reached")
            return True
        change(c, task, "Running")
        lease = now + 150
        if not workspace:
            c.execute("UPDATE personal_ai SET busy_until=? WHERE sid=?", (lease,row["sid"]))
        c.execute("UPDATE review_jobs SET attempts=attempts+1 WHERE review_id=?", (task["review_id"],))
    answer, fields, status, delay = None, None, "Check provider", 0
    try:
        secret = bytes(row["secret"])
        key = shared.decrypt(row) if workspace else file_key().decrypt(secret[:12], secret[12:], ai.aad(row)).decode()
        data, name = ai.record(c, user, "resume", review["id"], review["revision"], True)
        data.pop("previous", None)
        if studio.enabled():
            # Filter values before serialization so a flagged line cannot break the JSON.
            data = studio.filtered(data, name)
            prompt = json.dumps(dict(data=data, feedback_language=task["language"]), ensure_ascii=False)
        else:
            data["resume"] = data["resume"][:16000]
            prompt = R.clean(json.dumps(dict(data=data, question=INSTRUCTION + task["language"]),
                                        ensure_ascii=False, indent=1), name)
        if key in prompt:
            raise ValueError()
        with write(c):
            eligible(c, task, int(time.time()))
        answer = ai.generate(row["provider"], row["model"], key, ReportPrompt(prompt))
        status = "Unverified response"
        fields = validated(answer, data["resume"])
    except P.ProviderError as err:
        if studio.enabled() and ("HTTP 401" in str(err) or "HTTP 403" in str(err)):
            status = "Access denied"
        if studio.enabled() and "HTTP 429" in str(err):
            status = "Provider limit"
        if "Incomplete model response" in str(err):
            status = "Incomplete response"
        if not workspace and "HTTP 429" in str(err) and task["attempts"] == 0 and getattr(err, "cooldown", 120) <= 180:
            status, delay = "Retrying", getattr(err, "cooldown", 120)
    except R.Refused:
        status = "Cancelled" if answer is None else "Unverified response"
    except Exception:
        # Never log request bodies, credentials, or provider responses.
        pass
    with write(c):
        (shared.finish if workspace else finish)(c, meter, row, answer)
        c.execute("UPDATE personal_ai SET busy_until=0 WHERE sid=? AND revision=? AND busy_until=?",
                  (row["sid"], row["revision"], lease))
        try:
            _, user, _ = eligible(c, task, int(time.time()))
            current = c.execute("SELECT status FROM review_jobs WHERE review_id=?", (review["id"],)).fetchone()
            if not current or current["status"] != "Running":
                return True
            if fields:
                ref = R.private(c, user["id"])
                result = R.store_result(c, ref, row["provider"], "workspace" if workspace else "personal", "Full review",
                                        dict(fields, model=row["model"], target=json.loads(review["target"])["title"]),
                                        review["id"])
                c.execute("INSERT INTO review_reports VALUES(?,?) ON CONFLICT(review_id) DO NOTHING",
                          (review["id"],result["result_id"]))
                if "studio" in fields:
                    # Store numeric totals for the dashboard. Keep model text in encrypted ai_results.
                    base = json.loads(review["result"])
                    rating = fields["studio"]["rating"]
                    base["coaching"] = {"rating": {"score": rating["score"], "criteria": [
                        {k: item[k] for k in ("label", "max", "earned")} for item in rating["criteria"]]}}
                    c.execute("UPDATE private_reviews SET result=? WHERE id=?", (json.dumps(base), review["id"]))
                change(c, task, "Ready", result=result["result_id"])
            else:
                change(c, task, status, delay)
        except R.Refused:
            change(c, task, "Cancelled")
    return True

