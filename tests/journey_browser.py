"""Apply with a DOCX, screen it, shortlist as the owner, check isolation and applicant status."""
import os
import threading
from contextlib import closing
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect
from api_test import make_server
from db import connect
from test_connectors import Connectors
from test_studio import SAMPLE
from worker import screen_one


def scenario(browser, base, fixture):
    errors = []

    def sign_in(name, width):
        page = browser.new_page(viewport={"width": width, "height": 860}, reduced_motion="reduce")
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.set_default_timeout(8000)
        page.goto(base)
        page.fill("#auth-form [name=email]", name+"@example.test")
        page.fill("#auth-form [name=password]", "example passphrase")
        page.click("#auth-form button[type=submit]")
        page.locator(".home-dashboard" if name=="applicant" else ".metrics").wait_for()
        return page

    def capture(page, name):
        if os.getenv("JOURNEY_IMAGES"):
            page.screenshot(path=os.path.join(os.environ["JOURNEY_IMAGES"],name+".png"))
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")

    applicant = sign_in("applicant",390)
    capture(applicant,"applicant")
    applicant.goto(base+"#browse")
    applicant.locator(".job-card [data-action=apply]").click()
    applicant.set_input_files("#apply-form input[type=file]", {
        "name":"portfolio.docx","mimeType":"application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "buffer":SAMPLE})
    with applicant.expect_response(lambda r: r.url.endswith("/applications") and r.request.method=="POST") as created:
        applicant.click("#apply-form [type=submit]")
    assert created.value.status==202
    with closing(connect(fixture.dbfile)) as db:
        assert screen_one(db)
    owner=sign_in("owner",1350)
    capture(owner,"recruiter")
    owner.locator("[data-action=candidate]").first.click()
    with owner.expect_response(lambda r: "/applications/" in r.url and r.request.method=="PATCH") as changed:
        owner.select_option("#decision","Shortlisted")
    assert changed.value.ok
    other=sign_in("other",360)
    expect(other.locator("[data-action=candidate]")).to_have_count(0)
    applicant.goto(base+"#applications")
    applicant.reload()
    expect(applicant.locator(".application-card .status")).to_have_text("Shortlisted")
    capture(applicant,"tracking")
    assert not errors, errors


def run():
    fixture = Connectors()
    with patch.dict(os.environ,SH_API_ONLY_REVIEWS="1",SH_LOCAL_AI="0",SH_PERSONAL_AI="1"):
        try:
            fixture.setUp()
            with make_server("127.0.0.1",0,fixture.app,threaded=True) as server:
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
                        scenario(browser,f"http://127.0.0.1:{server.server_port}/",fixture)
                        browser.close()
                finally:
                    server.shutdown()
        finally:
            fixture.doCleanups()


if __name__=="__main__":
    run()
    print("Job application and status tracking passed")
