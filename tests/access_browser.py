"""Exercise signed-out and referral flows with a fictional inbox."""
import os
from contextlib import closing
from threading import Thread
from playwright.sync_api import sync_playwright
from api_test import make_server
import test_connectors as fixtures
import account_access
from db import connect


def run(page,base,f):
    errors=[]
    page.on("pageerror",lambda exc:errors.append(str(exc)))
    page.set_default_timeout(5000)
    page.goto(base+"/signin")
    loc=page.locator
    def layout(name):
        for width in (320,375,1024,1400):
            page.set_viewport_size({"width":width,"height":860})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),(name,width)
            if os.getenv("ACCESS_IMAGES") and width in (375,1400):
                page.screenshot(path=os.environ["ACCESS_IMAGES"]+"/"+name+str(width)+".png",full_page=True)
    page.fill("#auth-email","applicant@example.test")
    layout("signin")
    page.fill("#auth-password","Some characters")
    page.click(".eye-control")
    assert loc("#auth-password").get_attribute("type")=="text"
    page.click(".eye-control")
    assert loc("#auth-password").get_attribute("type")=="password"
    page.click(".recover-link")
    assert loc("#auth-email").input_value()=="applicant@example.test"
    page.click("#recovery-form [type=submit]")
    loc("#email-pin").wait_for()
    assert loc("#auth-password, #auth-confirm").count()==0
    assert loc("#recovery-form [type=submit]").inner_text().strip()=="Verify code"
    layout("recovery")
    with closing(connect(f.dbfile)) as db:
        cid=db.execute("SELECT challenge FROM recovery_codes").fetchone()["challenge"]
        code=account_access.pin(account_access.recovery_seed(f.app.secret_key),cid)
    page.fill("#email-pin","000000" if code!="000000" else "000001")
    page.click("#recovery-form [type=submit]")
    loc("#recovery-form .form-error:visible").wait_for()
    assert loc("#auth-password, #auth-confirm").count()==0
    page.fill("#email-pin",code)
    with page.expect_response(lambda r:r.url.endswith("/password/verify")) as checked:
        page.click("#recovery-form [type=submit]")
    assert checked.value.status==200
    loc("#auth-password").wait_for()
    assert loc("#email-pin, #send-again").count()==0
    assert loc("#auth-password").evaluate("e=>document.activeElement===e")
    layout("password")
    page.fill("#auth-password","New test password")
    page.fill("#auth-confirm","Different passphrase")
    page.click("#recovery-form [type=submit]")
    loc(".form-error:visible").wait_for()
    page.fill("#auth-confirm","New test password")
    page.click("#recovery-form [type=submit]")
    page.fill("#auth-form [name=email]","applicant@example.test")
    page.fill("#auth-password","New test password")
    page.click("#auth-form [type=submit]")
    loc(".home-review").wait_for()
    page.goto(base+"/#settings")
    loc(".reward-code").wait_for()
    layout("reward")
    code=loc(".reward-code code").inner_text()
    page.goto("about:blank")
    page.context.clear_cookies()
    page.goto(base+"/signin#ref="+code)
    loc("#invite-field input").wait_for()
    assert loc("#invite-field input").input_value()==code
    page.click(".account-types label:last-child span")
    layout("signup")
    page.fill("#invite-field input","")
    page.fill("#auth-form [name=name]","Example employer")
    page.fill("#auth-form [name=email]","newrecruiter@example.test")
    page.fill("#auth-password","New employer passphrase")
    with page.expect_response(lambda r:r.url.endswith("/register")) as r:
        page.click("#auth-form [type=submit]")
    assert r.value.status==201 and r.value.json()["user"]["role"]=="recruiter"
    page.goto("about:blank")
    page.context.clear_cookies()
    page.goto(base+"/signin#ref="+code)
    page.fill("#auth-form [name=name]","Invited applicant")
    page.fill("#auth-form [name=email]","referral@example.test")
    page.fill("#auth-password","New member passphrase")
    page.click("#auth-form [type=submit]")
    page.click("dialog [data-tool=email-code]")
    loc("dialog [data-sh=verify]").wait_for()
    assert not errors,errors


if __name__=='__main__':
    f=fixtures.Connectors()
    try:
        f.setUp()
        f.app.config.update(RECOVERY_MAIL=True)
        with make_server("127.0.0.1",0,f.app,threaded=True) as server:
            Thread(target=server.serve_forever,daemon=True).start()
            try:
                with sync_playwright() as pw:
                    b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
                    run(b.new_page(reduced_motion='reduce'),f"http://127.0.0.1:{server.server_port}",f)
                    b.close()
            finally:
                server.shutdown()
        print("Access browser checks passed")
    finally:
        f.doCleanups()
