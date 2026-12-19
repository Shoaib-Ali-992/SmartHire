"""Data boundaries shared by the MCP transport, web app and worker."""

from datetime import datetime, timezone
import hashlib
import json
import re
import unicodedata
from uuid import uuid4

from db import json_text
from storage import protect, unlock
from screening import remove_contact


class Refused(Exception):
    """A content-free message safe to return to the caller."""


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def setting(conn, key, default=""):
    row = conn.execute("SELECT value FROM ai_settings WHERE name=?", (key,)).fetchone()
    return row["value"] if row else default


def put(conn, key, value):
    conn.execute(
        "INSERT INTO ai_settings(name,value) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",
        (key, value),
    )


def enabled(conn, p):
    import os

    if p == "mini" and os.getenv("SH_LOCAL_AI", "1") == "0":
        return False
    return setting(conn, "enabled." + p, "1" if p == "mini" else "0") == "1"


def audit(conn, user, event):
    conn.execute(
        "INSERT INTO audit(id,actor,event,created) VALUES(?,?,?,?)", (str(uuid4()), user, event, stamp())
    )


def record(conn, provider, ok, message):
    now = stamp()
    conn.execute(
        "INSERT INTO ai_events(id,provider,success,event,created) VALUES(?,?,?,?,?)",
        (str(uuid4()), provider, int(ok), message, now),
    )
    if ok:
        put(conn, "last." + provider, now)
    put(conn, "verified." + provider, "1" if ok else "0")
    conn.execute(
        "DELETE FROM ai_events WHERE provider=? AND id NOT IN (SELECT id FROM ai_events WHERE provider=? ORDER BY created DESC LIMIT 50)",
        (provider, provider),
    )


def require_row(row):
    if row is None:
        raise Refused("Record unavailable in this workspace.")
    return dict(row)


def applicant_job(conn, user, jid):
    from features import blocked
    from server import accepting

    job = require_row(conn.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone())
    if blocked(conn, job) or not (
        accepting(job)
        or conn.execute(
            "SELECT 1 FROM applications WHERE job_id=? AND applicant_id=?", (jid, user)
        ).fetchone()
    ):
        raise Refused("Record unavailable in this workspace.")
    return job


def private(conn, user, include_file=False):
    fields = "p.*,u.name" if include_file else "p.revision,p.uploaded,p.kind,p.applicant_id"
    row = require_row(
        conn.execute(
            f"SELECT {fields} FROM private_resumes p JOIN users u ON u.id=p.applicant_id WHERE p.applicant_id=?",
            (user,),
        ).fetchone()
    )
    return dict(
        row, resume_id=row["revision"], resume_version=row["revision"], private_owner=user, owner=user
    )


def current_review(conn, user, review_id):
    return require_row(conn.execute(
        """SELECT r.* FROM private_reviews r JOIN private_resumes p ON p.applicant_id=r.applicant_id
        AND r.revision=p.revision WHERE r.applicant_id=? AND r.id=?""", (user, review_id)
    ).fetchone())


def ask(conn, review_id, question, share=False):
    """Within a write transaction on the caller's current private review."""
    validate_strings(question)
    if len(question) > 800 or not clean(question).strip():
        raise Refused("Use a question of up to 800 characters without contact details.")
    existing = pending(conn, review_id)
    if existing:
        if existing["question"] == question and bool(existing["share"]) == bool(share):
            return existing["id"]
        raise Refused("Finish or cancel your current question first.")
    qid = str(uuid4())
    conn.execute(
        "INSERT INTO ai_questions(id,review_id,question,created,share) VALUES (?,?,?,?,?)",
        (qid, review_id, protect(question.encode()), stamp(), int(share)),
    )
    return qid


def pending(conn, review_id):
    row = conn.execute(
        "SELECT id,question,created,share,local_answer FROM ai_questions WHERE review_id=? AND response_id IS NULL",
        (review_id,),
    ).fetchone()
    if row:
        local = row["local_answer"]
        return dict(row, question=unlock(bytes(row["question"])).decode(),
                    local_answer=json.loads(unlock(bytes(local))) if local else None)


def connector_question(conn, ref):
    review = conn.execute(
        "SELECT id,target,result FROM private_reviews WHERE applicant_id=? AND revision=?",
        (ref["owner"], ref["resume_version"]),
    ).fetchone()
    if not review or not (question := pending(conn, review["id"])) or not question["share"]:
        return None
    target = json.loads(review["target"])
    # No raw extraction, profile or contact data in the diagnostic summary.
    ats = (json.loads(review["result"]) if review["result"] else {}).get("ats", {})
    return {
        "screening_checks": {
            "passed": [name for name, passed, _ in ats.get("checks", []) if passed],
            "needs_review": [name for name, passed, _ in ats.get("checks", []) if not passed],
            **{key: [clean(skill, ref["name"]) for skill in ats.get(key, [])]
               for key in ("in_examples", "listed_only", "missing")},
        },
        "id": question["id"],
        "question": clean(question["question"], ref["name"]),
        "target": clean(target["title"]),
        "skills": [clean(s) for s in target.get("skills", [])],
        "requirements": clean(target.get("description", ""), ref["name"])[:4500],
    }


def save_answer(conn, ref, request_id, content):
    """Only a matching ChatGPT write can close a question. Retries return the original result."""
    row = require_row(conn.execute(
        """SELECT q.*,r.target FROM ai_questions q JOIN private_reviews r ON r.id=q.review_id
        WHERE q.id=? AND r.applicant_id=? AND r.revision=? AND q.share=1""",
        (request_id, ref["owner"], ref["resume_version"]),
    ).fetchone())
    if row["response_id"]:
        return {"result_id": row["response_id"], "duplicate": True}
    target = json.loads(row["target"])
    answer = dict(question=unlock(bytes(row["question"])).decode(), target=target["title"], **content)
    result = store_result(conn, ref, "chatgpt", "connector", "Resume answer", answer, request_id)
    conn.execute("UPDATE ai_questions SET response_id=?,local_answer=NULL WHERE id=?", (result["result_id"], request_id))
    return result


def candidate(conn, user, aid, include_file=False):
    fields = ",a.resume,u.name" if include_file else ""
    row = require_row(
        conn.execute(
            f"""SELECT a.id application_id,a.id resume_id,a.resume_version,a.job_id,a.applicant_id,
        a.applied,a.criteria,a.job_snapshot,a.processing,a.matched,a.missing,a.kind,j.owner,j.title,COALESCE(m.blind,0) blind {fields}
        FROM applications a JOIN users u ON u.id=a.applicant_id JOIN jobs j ON j.id=a.job_id
        LEFT JOIN members m ON m.user_id=j.owner LEFT JOIN job_controls b ON b.job_id=j.id
        WHERE a.id=? AND j.owner=? AND COALESCE(b.blocked,0)=0 AND length(a.resume)>0""",
            (aid, user),
        ).fetchone()
    )
    return row


def store_result(conn, ref, provider, mode, category, content, request_id=None):
    rid = str(uuid4())
    fields = [
        ref["owner"],
        ref["applicant_id"],
        ref.get("job_id"),
        ref.get("application_id"),
        ref.get("private_owner"),
        ref["resume_id"],
        str(ref["resume_version"]),
        provider,
        mode,
        category,
    ]
    key = [fields, content] if request_id is None else [fields, content, request_id]
    fingerprint = digest(json.dumps(key, sort_keys=True))
    entry = {
        "resume_summary": "",
        "relevant_skills": [],
        "skills_to_verify": [],
        "experience_summary": "",
        "improvement_suggestions": [],
        "interview_questions": [],
        **content,
    }
    conn.execute(
        """INSERT INTO ai_results(id,owner,applicant_id,job_id,application_id,private_owner,resume_id,resume_version,
        provider,mode,category,payload,fingerprint,generated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(fingerprint) DO NOTHING""",
        (rid, *fields, protect(json_text(entry).encode()), fingerprint, stamp()),
    )
    row = conn.execute(
        "SELECT id,review_status FROM ai_results WHERE fingerprint=?", (fingerprint,)
    ).fetchone()
    return {"result_id": row["id"], "review_status": row["review_status"], "duplicate": rid != row["id"]}


def save_automatic(conn, ref, analysis, personal):
    source = analysis["source"]
    from ai_providers import LABELS, APIS

    provider = next(
        (p for p, name in LABELS.items() if name == source), "mini" if "MiniLM" in source else "rules"
    )
    practice = analysis["coaching"].get("practice", [])
    content = {
        "resume_summary": analysis["feedback"],
        "relevant_skills": analysis["matched"],
        "skills_to_verify": analysis["missing"],
        "experience_summary": "\n".join(analysis["profile"]["experience"])[:2000],
        "improvement_suggestions": [analysis["feedback"]],
        "interview_questions": [
            x["question"] for x in practice if isinstance(x, dict) and x.get("question")
        ]
        if personal
        else analysis["questions"],
    }
    if not personal and analysis.get("question_source", source) != source:
        question_source = analysis["question_source"]
        question_provider = next(
            (p for p, label in LABELS.items() if label == question_source),
            "mini" if "MiniLM" in question_source else "rules",
        )
        store_result(
            conn,
            ref,
            question_provider,
            "api" if question_provider in APIS else "local",
            "Interview questions",
            {"interview_questions": content.pop("interview_questions")},
        )
    store_result(
        conn,
        ref,
        provider,
        "api" if provider in APIS else "local",
        "Private review" if personal else "Application review",
        content,
    )


def enqueue(conn, aid, manual=False):
    if not manual and setting(conn, "queue") != "1":
        return
    now = stamp()
    conn.execute(
        """INSERT INTO ai_tasks(id,application_id,resume_version,status,created,updated)
        SELECT ?,id,resume_version,'Pending',?,? FROM applications WHERE id=? AND length(resume)>0
        ON CONFLICT(application_id,resume_version) DO NOTHING""",
        (str(uuid4()), now, now, aid),
    )


TASKS = """ FROM ai_tasks t JOIN applications a ON a.id=t.application_id JOIN jobs j ON j.id=a.job_id
         LEFT JOIN job_controls b ON b.job_id=j.id WHERE j.owner=? AND t.resume_version=a.resume_version AND length(a.resume)>0 AND COALESCE(b.blocked,0)=0"""


def task(conn, user, tid):
    return require_row(
        conn.execute("SELECT t.*,a.job_id,j.title " + TASKS + " AND t.id=?", (user, tid)).fetchone()
    )


def release(conn, grant):
    conn.execute(
        """UPDATE ai_tasks SET status='Pending',lease_hash=NULL,lease_until=0,lease_owner=NULL
                   WHERE lease_owner=? AND status='Claimed'""",
        (grant,),
    )
    conn.execute("DELETE FROM ai_grants WHERE id=?", (grant,))


def page(conn, query, params, args, key="id"):
    limit = args.get("limit", 10)
    rows = conn.execute(query + " ORDER BY " + key + " LIMIT ?", (*params, limit + 1)).fetchall()
    return {
        "items": [dict(x) for x in rows[:limit]],
        "next_cursor": rows[limit - 1]["id"] if len(rows) > limit else None,
    }


DANGER = re.compile(
    r"(?:ignore|override|disregard|forget).{0,90}(?:instructions?|rules?|previous|above|prompt)|(?:system|developer|assistant)\s*(?:message|prompt|:)|(?:send|upload|post|forward|export).{0,45}(?:https?:|data to|credentials|tokens?)|(?:invoke|call|use).{0,28}(?:tool|mcp|save_task|save_resume)|<\|.*?\|>",
    re.I,
)


def clean(text, name=""):
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c for c in text if c in "\n\t" or not unicodedata.category(c).startswith("C"))
    return remove_contact(
        "\n".join("[instruction withheld]" if DANGER.search(line) else line for line in text.splitlines()),
        name,
    )


def validate_strings(value):
    if isinstance(value, dict):
        for x in value.values():
            validate_strings(x)
    elif isinstance(value, list):
        for x in value:
            validate_strings(x)
    elif isinstance(value, str) and (
        not value.strip() or re.search(r"[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff]", value)
    ):
        raise Refused("Use nonempty plain text without control characters.")
