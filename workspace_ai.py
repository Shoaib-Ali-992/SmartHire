"""A workspace-funded private review. No key inheritance, automatic provider switching or silent enrollment."""
from fastapi import Depends
from uuid import UUID
import math
import os
import re
from uuid import uuid4

from transport import json_response, request
from werkzeug.security import check_password_hash

import ai_providers as P
import ai_records as R
from db import write
from storage import file_key


def available():
    return os.getenv("SH_WORKSPACE_AI") == "1" and file_key() is not None


def current(c):
    return c.execute("SELECT * FROM workspace_provider WHERE id='main'").fetchone()


def public(row):
    return {k: row[k] for k in ("revision", "provider", "model")} if row else None


def choice(c, app):
    if available() and app.config["PUBLIC_URL"].startswith("https://"):
        return public(current(c))


def hiring_choice(c, app):
    row = choice(c, app)
    if row and R.setting(c, "hiring.revision") == row["revision"]:
        return row


def aad(row):
    return ("SmartHire/workspace/" + row["revision"] + "/" + row["provider"] + "/" + row["model"]).encode()


def decrypt(row):
    raw = bytes(row["secret"])
    return file_key().decrypt(raw[:12], raw[12:], aad(row)).decode()


def today():
    return R.stamp()[:10]


def stats(c, date):
    return dict(c.execute("""SELECT COUNT(*) AS calls,
      COALESCE(SUM(CASE WHEN period=? THEN 1 ELSE 0 END),0) AS today,
      COALESCE(SUM(input_tokens),0) AS sent,COALESCE(SUM(output_tokens),0) AS received,
      COUNT(estimated_usd) AS priced,COALESCE(SUM(estimated_usd),0) AS cost,
      COALESCE(SUM(CASE WHEN state='Unconfirmed' THEN 1 ELSE 0 END),0) AS failed
      FROM workspace_meter WHERE period>=? AND period<=?""", (date, date[:8]+"01",date)).fetchone())


def panel(c):
    from personal_ai import LABELS
    row = current(c)
    date = today()
    active = public(row)
    if active:
        active.update({k:row[k] for k in ("daily","monthly","per_user","input_price","output_price")})
    return dict(hiring=bool(row and R.setting(c,"hiring.revision")==row["revision"]),options=LABELS, available=available(), active=active, usage=stats(c,date), date=date)


def eligible(c, sid, revision, now):
    if not available():
        raise R.Refused()
    row = c.execute("""SELECT p.*,s.digest AS sid,s.user_id,0 AS busy_until
       FROM workspace_provider p JOIN login_sessions s ON s.digest=?
       WHERE p.id='main' AND p.revision=? AND s.expires>?""", (sid,revision,now)).fetchone()
    if not row:
        raise R.Refused()
    return row


def reserve(c, user, row):
    # Caller holds the same database write lock on SQLite and PostgreSQL.
    date = today()
    usage = stats(c, date)
    personal = c.execute("SELECT COUNT(*) AS n FROM workspace_meter WHERE owner=? AND period=?",
                         (user,date)).fetchone()["n"]
    if usage["today"] >= row["daily"] or usage["calls"] >= row["monthly"] or personal >= row["per_user"]:
        return None
    key = str(uuid4())
    c.execute("""INSERT INTO workspace_meter(id,owner,period,provider,model,state)
       VALUES(?,?,?,?,?,'Started')""", (key,user,date,row["provider"],row["model"]))
    return key


def finish(c, key, row, reply):
    sent, received = getattr(reply,"counts",(None,None))
    price = None
    if None not in (sent,received,row["input_price"],row["output_price"]):
        price = (sent*row["input_price"] + received*row["output_price"])/1_000_000
    c.execute("""UPDATE workspace_meter SET input_tokens=?,output_tokens=?,estimated_usd=?,state=?
       WHERE id=?""", (sent,received,price,"Returned" if reply else "Unconfirmed",key))


def setup(app, db, require, limit):
    import personal_ai as ai
    from server import ApiError, json_body, required_string

    @app.post("/api/workspace-provider")
    def configure_workspace_ai(user: dict = Depends(require("admin"))):
        if not app.testing and not request.is_secure:
            raise ApiError("Use the HTTPS site.",403)
        c, body = db(), json_body()
        limit("workspace-provider",user["id"],15,3600)
        action = body.get("action")
        if action not in ("enable","remove","test"):
            raise ApiError("Choose a workspace action.")
        password = c.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
        supplied = body.get("password")
        if (not isinstance(supplied,str) or not 1 <= len(supplied) <= 512 or
                not check_password_hash(password["password_hash"],supplied)):
            raise ApiError("Check your administrator password.",403)
        if action != "remove" and (not available() or not app.config["PUBLIC_URL"].startswith("https://")):
            raise ApiError("Workspace reports are disabled on this server.",403)
        with write(c):
            row = current(c)
            if (row["revision"] if row else "") != body.get("revision",""):
                raise ApiError("Settings changed. Refresh this page before continuing.",409)
            if action == "remove":
                c.execute("DELETE FROM workspace_provider WHERE id='main'")
                R.put(c,"hiring.revision","")
                R.audit(c,user["id"],"Disabled workspace resume reviews")
                return json_response(message="Shared key removed. Personal keys are separate.")
            if body.get("acceptCosts") is not True:
                raise ApiError("Confirm provider processing and potential charges.")
            if action == "test":
                if not row:
                    raise ApiError("Configure a provider first.")
                meter = reserve(c,user["id"],row)
                if not meter:
                    raise ApiError("Workspace usage limit reached.",429)
                R.audit(c,user["id"],"Requested a workspace model test")
            else:
                p = required_string(body,"provider",32)
                model = required_string(body,"model",160)
                key = required_string(body,"key",1024)
                if (p not in ai.SERVICES or not ai.valid_model(p,model) or
                        not re.fullmatch(r"[!-~]{12,1024}",key) or key in model):
                    raise ApiError("Choose a provider, a text model and a valid restricted key.")
                try:
                    daily, monthly, per_user = [int(str(body.get(k))) for k in ("daily","monthly","perUser")]
                    rates = [float(body[k]) if body.get(k) not in ("",None) else None
                             for k in ("inputPrice","outputPrice")]
                    if (not 1 <= per_user <= daily <= monthly <= 100000 or
                        not all(v is None or (math.isfinite(v) and 0 <= v <= 10000) for v in rates)):
                        raise ValueError()
                except (ValueError,TypeError,OverflowError):
                    raise ApiError("Set positive per-user, daily and monthly limits in ascending order and valid prices.")
                revision = "org-"+str(uuid4())
                nonce = os.urandom(12)
                secret = nonce + file_key().encrypt(nonce,key.encode(),aad(dict(revision=revision,provider=p,model=model)))
                c.execute("DELETE FROM workspace_provider WHERE id='main'")
                c.execute("INSERT INTO workspace_provider VALUES('main',?,?,?,?,?,?,?,?,?)",
                          (revision,p,model,secret,daily,monthly,per_user,*rates))
                R.put(c,"hiring.revision",revision if body.get("allowHiring") is True else "")
                R.audit(c,user["id"],"Configured opt-in workspace reviews · "+p)
                return json_response(message="Workspace provider saved. Only new, approved requests can use it.")
        reply = None
        try:
            with write(c):
                if not available() or not c.execute("SELECT 1 FROM workspace_provider WHERE revision=?",
                                                   (row["revision"],)).fetchone():
                    raise ApiError("Provider changed. Refresh the page.",409)
            reply = ai.checked_call(ai.generate,row["provider"],row["model"],decrypt(row),ai.TEST_QUESTION)
            return json_response(message="The model answered the sample question.")
        finally:
            with write(c):
                finish(c,meter,row,reply)

