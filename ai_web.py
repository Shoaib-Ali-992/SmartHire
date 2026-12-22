"""Role-specific application screens. Authenticated SmartHire sessions only."""
from fastapi import Depends
from uuid import UUID

from transport import json_response, request
import json
from datetime import datetime, timedelta, timezone
import time
import ai_records as R
import personal_ai as personal
import ai_providers as P
import workspace_ai
import evidence_review
from db import write
from storage import unlock


def report_rows(c, uid, ref, review_id=None, job_id=None):
    # Keep drafts for previous targets in AI workspace, never under a new target.
    if review_id:
        filters = """r.private_owner=? AND ((r.category='Resume answer' AND q.review_id=?)
            OR (r.category='Full review' AND EXISTS (SELECT 1 FROM review_reports t
              WHERE t.review_id=? AND t.result_id=r.id))
            OR (r.category NOT IN ('Resume answer','Full review') AND (r.job_id IS NULL OR r.job_id=?)))"""
        args = (uid, review_id, review_id, job_id)
    else:
        filters = "r.application_id=?"
        args = (ref["application_id"],)
    rows = c.execute(
        """SELECT r.id,r.provider,r.mode,r.category,r.generated,r.review_status,r.payload FROM ai_results r
        LEFT JOIN ai_questions q ON q.response_id=r.id
        WHERE r.owner=? AND r.resume_id=? AND r.resume_version=? AND r.mode IN ('personal','workspace') AND """ + filters + " ORDER BY r.generated DESC,r.id LIMIT 6",
        (uid, ref["resume_id"], str(ref["resume_version"]), *args),
    ).fetchall()
    results = []
    for row in rows:
        item = dict(row)
        fields = json.loads(unlock(bytes(item.pop("payload"))))
        item["fields"] = {k: v for k, v in fields.items() if v}
        results.append(item)
    return results


def setup(app, db, account, require, limit):
    from server import ApiError, json_body, required_string

    personal.setup(app, db, require, limit)
    workspace_ai.setup(app, db, require, limit)
    evidence_review.setup(app, db, require, limit)

    def check_role(user):
        if user["role"] not in ("applicant", "recruiter"):
            raise ApiError("Open your own workspace.", 403)

    @app.get("/api/integrations")
    def integrations(user: dict = Depends(require("admin"))):
        return json_response(workspace=workspace_ai.panel(db()),personal=personal.settings(db(), app, user))

    @app.get("/api/ai-report/{kind}/{record_id:uuid}")
    def report(kind: str, record_id: UUID, user: dict = Depends(require())):
        uid, c, rid = user["id"], db(), str(record_id)
        try:
            if kind == "resume" and user["role"] == "applicant":
                review = R.current_review(c, uid, rid)
                ref = dict(resume_id=review["revision"], resume_version=review["revision"])
                results = report_rows(c, uid, ref, rid, json.loads(review["target"]).get("job_id"))
            elif kind == "application" and user["role"] == "recruiter":
                ref = R.candidate(c, uid, rid)
                if ref["blind"]:
                    return json_response(hidden=True)
                results = report_rows(c, uid, ref)
            else:
                raise ApiError("Open your own workspace.", 403)
        except R.Refused as exc:
            raise ApiError("This review is no longer available. Refresh the page.", 404) from exc
        return json_response(personal=personal.settings(c,app,user), results=results,
                       workspace=workspace_ai.hiring_choice(c,app) if kind=="application" else None,
                       version=ref["resume_version"])

    @app.get("/api/ai-work")
    def workspace(user: dict = Depends(require())):
        check_role(user)
        c = db()
        uid = user["id"]
        rec = user["role"] == "recruiter"
        offset = max(0, min(100000, request.args.get("offset", 0, type=int)))
        blind = (
            bool(c.execute("SELECT 1 FROM members WHERE user_id=? AND blind=1", (uid,)).fetchone()) and rec
        )
        filters = """((r.private_owner=? AND r.resume_version=p.revision) OR
        (j.owner=? AND length(a.resume)>0 AND COALESCE(b.blocked,0)=0 AND CAST(a.resume_version AS TEXT)=r.resume_version))"""
        rows = c.execute(
            """SELECT r.id,r.provider,r.mode,r.category,r.generated,r.review_status,r.reviewed_at,
            r.application_id,r.resume_version,r.payload,j.title FROM ai_results r
            LEFT JOIN jobs j ON j.id=r.job_id LEFT JOIN applications a ON a.id=r.application_id
            LEFT JOIN private_resumes p ON p.applicant_id=r.private_owner LEFT JOIN job_controls b ON b.job_id=j.id
            WHERE r.owner=? AND r.mode IN ('personal','workspace') AND """
            + filters
            + " ORDER BY r.generated DESC,r.id LIMIT 11 OFFSET ?",
            (uid, uid, uid, offset),
        ).fetchall()
        results = []
        for row in rows[:10]:
            item = dict(row)
            content = json.loads(unlock(bytes(item.pop("payload"))))
            item["fields"] = {
                k: v
                for k, v in content.items()
                if v and (not blind or k in ("relevant_skills", "skills_to_verify"))
            }
            results.append(item)
        return json_response(results=results, more=len(rows)>10, blind=blind,
                       personal=personal.settings(c,app,user))

    @app.post("/api/ai-work")
    def update(user: dict = Depends(require())):
        check_role(user)
        b = json_body()
        action = required_string(b, "action", 16)
        uid = user["id"]
        rid = required_string(b, "id", 80)
        c = db()
        with write(c):
            try:
                if action in ("review","flag"):
                    result = R.require_row(
                        c.execute(
                            "SELECT application_id, resume_version FROM ai_results WHERE owner=? AND id=?",
                            (uid, rid),
                        ).fetchone()
                    )
                    if result["application_id"]:
                        if R.candidate(c, uid, result["application_id"])["blind"]:
                            raise R.Refused("Exit blind review before signing off.")
                    elif R.private(c, uid)["revision"] != result["resume_version"]:
                        raise R.Refused("Review the current resume.")
                    c.execute(
                        "UPDATE ai_results SET review_status=?,reviewed_by=?,reviewed_at=? WHERE id=?",
                        ("Reviewed" if action == "review" else "Needs revision", uid, R.stamp(), rid),
                    )
                else:
                    raise ApiError("Unsupported action.", 403)
            except R.Refused as exc:
                raise ApiError(str(exc), 404) from None
            R.audit(c, uid, "AI workspace · " + action + " · " + rid)
        return json_response(ok=True)
