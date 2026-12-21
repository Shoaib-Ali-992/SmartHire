"""Exercise signed-out and referral flows with a fictional inbox."""
import os
from contextlib import closing
from threading import Thread
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import test_connectors as fixtures
import account_access
from db import connect


def run(page,base,f):
    errors=[]
    page.on("pageerror",lambda exc:errors.append(str(exc)))
    page.set_default_timeout(5000)
    from unittest.mock import patch
    import re
    import signup
    referral=f.recruiter.get("/api/hub").json["referral"]["code"]
    for i,role in enumerate(("applicant","recruiter")):
        page.goto("about:blank")
        page.context.clear_cookies()
        page.goto(base+"/signin#ref="+referral)
        if i:
            page.click("[data-tool=language]")
            page.click(".account-types label:last-child span")
        page.fill("#auth-form [name=name]","Sample User")
        page.fill("#auth-form [name=email]",role+"-browser@example.test")
        page.fill("#auth-password","Test password example")
        page.click("#auth-form [type=submit]")
        page.wait_for_selector("#signup-pin")
        assert page.is_disabled("#signup-resend")
        page.reload()
        page.wait_for_selector("#signup-pin")
        if i:
            page.click("#signup-edit")
            assert page.locator("#invite-field input").input_value()==referral
            assert page.locator('[name="role"]:checked').input_value()==role
            assert page.input_value("#auth-password")==""
            page.fill("#auth-form [name=email]","corrected@example.test")
            page.fill("#auth-password","Test password example")
            page.click("#auth-form [type=submit]")
            page.wait_for_selector("#signup-pin")
        for width in (320,375,1024,1400):
            page.set_viewport_size({"width":width,"height":860})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),(role,width)
            if os.getenv("ACCESS_IMAGES") and width==375:
                page.screenshot(path=os.environ["ACCESS_IMAGES"]+"/"+role+".png",full_page=True)
        with closing(connect(f.dbfile)) as db, patch.dict(os.environ,SH_RECOVERY_SEED=account_access.recovery_seed(f.app.secret_key)):
            mail=[]
            assert signup.mail_one(db,mail.append)
            pin=re.search(r"[0-9]{6}",mail[0]["body"]).group()
        page.fill("#signup-pin",str((int(pin)+1)%1000000).zfill(6))
        page.click("#signup-code [type=submit]")
        page.wait_for_selector("#signup-code .form-error:visible")
        assert "4" in page.inner_text("#signup-error")
        page.fill("#signup-pin",pin)
        with page.expect_response(lambda r:r.url.endswith("/register/verify")) as reply:
            page.click("#signup-code [type=submit]")
        assert reply.value.status==201 and reply.value.json()["user"]["role"]==role
        page.wait_for_selector("#ready-title")
        assert page.locator(".ready-account").inner_text().find("@example.test")>=0
        for width in (320,375,1024,1400):
            page.set_viewport_size({"width":width,"height":860})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),(role,"ready",width)
            if os.getenv("ACCESS_IMAGES") and width==375:
                page.screenshot(path=os.environ["ACCESS_IMAGES"]+"/"+role+"-ready.png",full_page=True)
        page.click("#join-next")
        page.wait_for_selector(".mobile-nav",state="attached")
        assert page.url.endswith("#settings" if i else "#resume"),page.url
        page.goto(base+"/#settings")
        page.wait_for_selector(".verified-badge")
        page.goto(base+("/#overview" if i else "/#home"))
        page.wait_for_selector(".start-guide")
        for width in (320,390,1280):
            page.set_viewport_size({"width":width,"height":860})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),(role,"dashboard",width)
            if os.getenv("ACCESS_IMAGES") and width==390:
                page.screenshot(path=os.environ["ACCESS_IMAGES"]+"/"+role+"-home.png")
        assert f.recruiter.get("/api/hub").json["referral"]["balance"]==(i+1)*5
    assert not errors,errors


if __name__=='__main__':
    f=fixtures.Connectors()
    try:
        f.setUp()
        f.app.config.update(RECOVERY_MAIL=True,SIGNUP_OTP=True)
        with make_server("127.0.0.1",0,f.app,threaded=True) as server:
            Thread(target=server.serve_forever,daemon=True).start()
            try:
                with sync_playwright() as pw:
                    b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
                    run(b.new_page(reduced_motion='reduce'),f"http://127.0.0.1:{server.server_port}",f)
                    b.close()
            finally:
                server.shutdown()
        print("Sign-up browser checks passed")
    finally:
        f.doCleanups()
