"""Role-specific application screens. SmartHire sessions only, never MCP bearer tokens."""

from flask import jsonify, request
import json
from datetime import datetime, timedelta, timezone
import time
import ai_records as R
import personal_ai as personal
import ai_providers as P
import workspace_ai
import ai_oauth as O
from db import write
from storage import unlock


def chat_ready(c, app):
    return R.enabled(c, "chatgpt") and P.configured("chatgpt", app)


def prepare_question(c, app, review_id, body):
    from server import ApiError, required_string

    share = body.get("share") is True or body.get("share") == "yes"
    import resume_studio
    if not share and resume_studio.enabled():
        raise ApiError("Use your connected API for private questions.", 409)
    if share and not chat_ready(c, app):
        raise ApiError("ChatGPT is currently disabled. Your local review is still available.", 409)
    try:
        return R.ask(c, review_id, required_string(body, "question", 800), share)
    except R.Refused as exc:
        raise ApiError(str(exc), 409) from exc


def chat_access(c, app, uid):
    if not chat_ready(c, app):
        return "disabled"
    status = "unlinked"
    for grant in c.execute(
        """SELECT * FROM ai_grants WHERE owner=? AND provider='chatgpt' AND access_hash IS NOT NULL
        AND valid_until>? ORDER BY created DESC""", (uid, int(time.time()))
    ).fetchall():
        if O.user_ok(app, c, grant):
            if "smart.write" in grant["scopes"].split():
                return "linked"
            status = "read-only"
    return status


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
        WHERE r.owner=? AND r.resume_id=? AND r.resume_version=? AND ((r.provider='chatgpt' AND r.mode='connector') OR r.mode IN ('personal','workspace')) AND """ + filters + " ORDER BY r.generated DESC,r.id LIMIT 6",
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

    O.setup(app, db, account, limit)
    personal.setup(app, db, require, limit)
    workspace_ai.setup(app, db, require, limit)

    def check_role(user):
        if user["role"] not in ("applicant", "recruiter"):
            raise ApiError("Open your own workspace.", 403)

    def admin_view():
        c = db()
        items = []
        for p, title in P.LABELS.items():
            enabled = R.enabled(c, p)
            configured = P.configured(p, app)
            guide = P.GUIDES[p]
            last = R.setting(c, "last." + p)
            verified = (
                enabled
                and configured
                and R.setting(c, "verified." + p) == "1"
                and last > (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
            )
            if p in P.CONNECTORS and verified:
                verified = any(
                    O.user_ok(app, c, g)
                    for g in c.execute(
                        "SELECT * FROM ai_grants WHERE provider=? AND verified_at IS NOT NULL AND access_hash IS NOT NULL AND expires>?",
                        (p, int(time.time())),
                    )
                )
            status = (
                "Connected"
                if verified
                else "Disabled"
                if not enabled
                else "Setup required"
                if not configured
                else "Awaiting verification"
            )
            items.append(
                dict(
                    id=p,
                    title=title,
                    enabled=enabled,
                    configured=configured,
                    mode=P.mode(p),
                    status=status,
                    last=last,
                    auth=guide[0],
                    instructions=guide[1],
                    errors=[
                        dict(x)
                        for x in c.execute(
                            "SELECT event,created FROM ai_events WHERE provider=? AND success=0 ORDER BY created DESC LIMIT 5",
                            (p,),
                        )
                    ],
                )
            )
        return dict(
            items=items,
            features=P.FEATURES,
            routes={k: P.preference(c, k) for k in P.FEATURES},
            queue=R.setting(c, "queue") == "1",
            endpoint=O.origin(app) + "/mcp" if O.origin(app) else "",
        )

    @app.get("/api/demo/integrations")
    def demo_catalog():
        if not app.config["DEMO_ENABLED"] or account():
            raise ApiError("Not found.", 404)
        return jsonify(
            items=[
                dict(id=p, title=title, auth=P.GUIDES[p][0], instructions=P.GUIDES[p][1], mode=P.mode(p))
                for p, title in P.LABELS.items()
            ],
            features=P.FEATURES,
            routes={k: "chatgpt" for k in P.FEATURES},
        )

    @app.get("/api/integrations")
    @require("admin")
    def integrations(user):
        return jsonify(**admin_view(), workspace=workspace_ai.panel(db()), personal=personal.settings(db(), app, user))

    @app.post("/api/integrations")
    @require("admin")
    def change(user):
        c = db()
        b = json_body()
        action = required_string(b, "action", 18)
        if action == "routing":
            routes = b.get("routes")
            if (
                not isinstance(routes, dict)
                or set(routes) != set(P.FEATURES)
                or not isinstance(b.get("queue"), bool)
            ):
                raise ApiError("Choose a mode for each feature.")
            with write(c):
                for key, p in routes.items():
                    if not isinstance(p, str) or p not in P.LABELS and p != "rules":
                        raise ApiError("Choose a supported provider.")
                    if p != "rules" and (not R.enabled(c, p) or not P.configured(p, app)):
                        raise ApiError("Configure and enable the provider first.")
                    if p in P.APIS and b.get("allowCosts") is not True:
                        raise ApiError("Acknowledge usage charges first.")
                    if key == "private" and p in P.APIS and workspace_ai.current(c):
                        raise ApiError("Remove the workspace key before enabling a separate private API route.")
                    R.put(c, "route." + key, p)
                R.put(c, "queue", "1" if b["queue"] else "0")
                R.audit(c, user["id"], "AI routes · " + " · ".join(k + "=" + v for k, v in routes.items()))
            return jsonify(message="Processing preferences saved.")
        p = required_string(b, "provider", 25)
        if p not in P.LABELS:
            raise ApiError("Unknown integration.")
        if action == "test":
            limit("integration-test", user["id"], 30, 600)
            if not R.enabled(c, p):
                raise ApiError("Enable this provider first.")
            passed = False
            try:
                if not P.configured(p, app):
                    raise P.ProviderError("Missing server configuration. Check the guide.")
                if p in P.CONNECTORS:
                    if p == "muse":
                        import muse_bridge

                        muse_bridge.metadata()
                    # A healthy local endpoint or token alone cannot prove a remote tool call.
                    if next(x for x in admin_view()["items"] if x["id"] == p)["status"] != "Connected":
                        raise P.ProviderError(
                            "No verified active connection. Link an account and run a read tool from the connector."
                        )
                    return jsonify(
                        passed=True, message="Confirmed a live grant and authenticated tool use."
                    )
                P.probe(p)
                passed = True
                msg = (
                    "Local embedding verified."
                    if p == "mini"
                    else "Model metadata verified. No resume or generation request was sent."
                )
            except Exception as exc:
                msg = (
                    str(exc)
                    if isinstance(exc, (P.ProviderError, R.Refused))
                    else "Provider verification failed."
                )
            with write(c):
                R.record(c, p, passed, msg)
                R.audit(c, user["id"], "Integration test · " + p + (" passed" if passed else " failed"))
            return jsonify(message=msg, passed=passed)
        if action not in ("enable", "disable", "disconnect"):
            raise ApiError("Unknown action.")
        on = action == "enable"
        if on and not P.configured(p, app):
            raise ApiError("Server setup required. Follow the configuration guide.")
        with write(c):
            if not on:
                for g in c.execute("SELECT id FROM ai_grants WHERE provider=?", (p,)).fetchall():
                    R.release(c, g["id"])
                for feature in P.FEATURES:
                    if P.preference(c, feature) == p:
                        R.put(
                            c,
                            "route." + feature,
                            "rules" if p == "mini" or not R.enabled(c, "mini") else "mini",
                        )
                R.put(c, "verified." + p, "0")
            R.put(c, "enabled." + p, "1" if on else "0")
            if action == "disconnect":
                R.put(c, "last." + p, "")
                if p == "chatgpt":
                    c.execute("DELETE FROM ai_clients WHERE redirect=?", (O.CALLBACK,))
                if p == "muse":
                    c.execute("DELETE FROM ai_clients WHERE redirect<>?", (O.CALLBACK,))
            R.audit(c, user["id"], "Integration " + action + " · " + p)
        return jsonify(
            message="Enabled. Test the connection before use."
            if on
            else "Disconnected. Remove unused keys from your server."
            if action == "disconnect"
            else "Disabled. Assigned features now use local checks."
        )

    @app.get("/api/ai-report/<kind>/<uuid:record_id>")
    @require()
    def report(user, kind, record_id):
        uid, c, rid = user["id"], db(), str(record_id)
        question = task = None
        try:
            if kind == "resume" and user["role"] == "applicant":
                review = R.current_review(c, uid, rid)
                question = R.pending(c, rid)
                ref = dict(resume_id=review["revision"], resume_version=review["revision"])
                results = report_rows(c, uid, ref, rid, json.loads(review["target"]).get("job_id"))
            elif kind == "application" and user["role"] == "recruiter":
                ref = R.candidate(c, uid, rid)
                if ref["blind"]:
                    return jsonify(hidden=True)
                row = c.execute(
                    "SELECT id,status,lease_until FROM ai_tasks WHERE application_id=? AND resume_version=?",
                    (rid, ref["resume_version"]),
                ).fetchone()
                if row:
                    task = dict(row)
                    if task["status"] == "Claimed" and task["lease_until"] <= time.time():
                        task["status"] = "Pending"
                results = report_rows(c, uid, ref)
            else:
                raise ApiError("Open your own workspace.", 403)
        except R.Refused as exc:
            raise ApiError("This review is no longer available. Refresh the page.", 404) from exc
        return jsonify(personal=personal.settings(c, app, user), access=chat_access(c, app, uid), question=question, task=task,
                       preferred=P.preference(c, "private" if kind == "resume" else "interview"),
                       results=results, version=ref["resume_version"])

    @app.post("/api/ai-report/resume/<uuid:record_id>")
    @require("applicant")
    def question(user, record_id):
        uid, c, rid, body = user["id"], db(), str(record_id), json_body()
        limit("review-question", uid, 45, 3600)
        with write(c):
            try:
                R.current_review(c, uid, rid)
            except R.Refused as exc:
                raise ApiError("This review is no longer available. Refresh the page.", 404) from exc
            if body.get("action") == "share":
                if not chat_ready(c, app):
                    raise ApiError("ChatGPT is currently disabled.", 409)
                if not c.execute(
                    "UPDATE ai_questions SET share=1,local_answer=NULL WHERE id=? AND review_id=? AND response_id IS NULL",
                    (required_string(body, "id", 80), rid),
                ).rowcount:
                    raise ApiError("This question is no longer open.", 409)
                return jsonify(shared=True)
            if body.get("action") == "cancel":
                if not c.execute(
                    "DELETE FROM ai_questions WHERE id=? AND review_id=? AND response_id IS NULL",
                    (required_string(body, "id", 80), rid),
                ).rowcount:
                    raise ApiError("The question has already changed. Check the latest reply.", 409)
                return jsonify(cancelled=True)
            if body.get("action") != "ask":
                raise ApiError("Choose a valid action.")
            return jsonify(id=prepare_question(c, app, rid, body))

    @app.get("/api/ai-work")
    @require()
    def workspace(user):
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
            WHERE r.owner=? AND """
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
        tasks = []
        page = max(0, min(100000, request.args.get("tasks", 0, type=int)))
        if rec:
            tasks = [
                dict(t)
                for t in c.execute(
                    """SELECT t.id,t.application_id,t.status,t.created,t.issue,t.lease_until,t.result_id,j.title """
                    + R.TASKS
                    + " ORDER BY t.updated DESC,t.id LIMIT 11 OFFSET ?",
                    (uid, page),
                )
            ]
            for t in tasks:
                if t["status"] == "Claimed" and t["lease_until"] <= time.time():
                    t["status"] = "Pending"
        return jsonify(
            results=results,
            more=len(rows) > 10,
            tasks=tasks[:10],
            moreTasks=len(tasks) > 10,
            blind=blind,
            queue=R.setting(c, "queue") == "1",
            providers={**P.LABELS, **personal.LABELS},
            personal=personal.settings(c, app, user),
            connectors=[p for p in P.CONNECTORS if R.enabled(c, p) and P.configured(p, app)],
            routes={
                label: P.preference(c, k)
                for k, label in P.FEATURES.items()
                if (k == "private") != rec
            },
            grants=[
                dict(g)
                for g in c.execute(
                    "SELECT id,provider,scopes,created FROM ai_grants WHERE owner=? AND code_hash IS NULL AND valid_until>? ORDER BY created DESC",
                    (uid, int(time.time())),
                )
            ],
        )

    @app.post("/api/ai-work")
    @require()
    def update(user):
        check_role(user)
        b = json_body()
        action = required_string(b, "action", 16)
        uid = user["id"]
        rid = required_string(b, "id", 80)
        c = db()
        with write(c):
            try:
                if action == "revoke":
                    R.require_row(
                        c.execute("SELECT id FROM ai_grants WHERE owner=? AND id=?", (uid, rid)).fetchone()
                    )
                    R.release(c, rid)
                elif action in ("review", "flag"):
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
                elif user["role"] == "recruiter" and action == "retry":
                    if R.task(c, uid, rid)["status"] != "Failed":
                        raise R.Refused("Retry failed tasks only.")
                    c.execute(
                        "UPDATE ai_tasks SET status='Pending',updated=?,issue=NULL WHERE id=?",
                        (R.stamp(), rid),
                    )
                elif user["role"] == "recruiter" and action == "enqueue":
                    R.candidate(c, uid, rid)
                    R.enqueue(c, rid, True)
                else:
                    raise ApiError("Unsupported action.", 403)
            except R.Refused as exc:
                raise ApiError(str(exc), 404) from None
            R.audit(c, uid, "AI workspace · " + action + " · " + rid)
        return jsonify(ok=True)
