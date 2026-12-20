"""End-to-end administrator and applicant flow using only a stub provider."""
from contextlib import closing
import os
import threading
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

import personal_ai
import review_jobs
import test_connectors as fixtures
from db import connect
from test_release import REPORT
from worker import review_one


def check(browser, base, fixture):
    errors = []
    def sign_in(user, password):
        page = browser.new_page(viewport={"width":390,"height":844})
        page.on("pageerror", lambda err:errors.append(str(err)))
        page.set_default_timeout(8500)
        page.goto(base)
        page.fill("#auth-form [name=email]",user+"@example.test")
        page.fill("#auth-form [name=password]",password)
        page.click("#auth-form button[type=submit]")
        page.locator(".mobile-nav").wait_for()
        return page

    password="temporary fictional password"
    admin=sign_in("admin",password)
    admin.goto(base+"#integrations")
    admin.click(".shared-control .workspace-fold summary")
    settings=admin.locator('[data-sh=workspace-enable]')
    settings.locator("[name=service]").select_option("anthropic")
    settings.locator("[name=model]").select_option(index=1)
    settings.locator("[name=credential]").fill("isolated-stub-only")
    settings.locator("[name=acceptCosts]").check()
    settings.locator("[name=password]").fill(password)
    assert admin.evaluate("document.documentElement.scrollWidth<=innerWidth")
    settings.locator("button[type=submit]").click()
    admin.locator("[data-sh=workspace-remove]").wait_for(state="attached")
    assert "isolated-stub-only" not in admin.content()

    page = sign_in("applicant","example passphrase")
    page.click('.mobile-nav a[href="#resume"]')
    find=page.locator
    upload=find("#private-form")
    assert "Workspace" in upload.inner_text()
    assert not find("[name=autoConsent]").is_checked()
    assert "isolated-stub-only" not in page.content()
    upload.locator("input[type=file]").set_input_files({
        "name":"practice.docx","mimeType":"application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "buffer":fixtures.fixtures.document(fixtures.RESUME)})
    find("[name=autoConsent]").check()
    upload.locator("[type=submit]").first.click()
    find(".coach-loading").first.wait_for()
    with closing(connect(fixture.dbfile)) as c, patch.object(personal_ai,"generate",return_value=REPORT) as mock:
        assert review_one(c)
        assert review_jobs.process(c)
        mock.assert_called_once()
    find(".pipeline [data-key=coach]").click(timeout=18000)
    selected = find(".rc-answer").first
    assert "Built Flask services" in selected.inner_text()
    assert selected.locator(".fb-edit").count() == 3
    assert selected.locator(".fb-text h4").count() >= 3
    assert selected.locator(".fb-question").count() == 1
    with page.expect_download() as text_file:
        selected.locator("[data-tool=coach-download]").click()
    text = text_file.value.path().read_text()
    assert "Built Flask services" in text and "###" not in text and "**" not in text
    page.evaluate("""() => {
        const privateNote = document.createElement('p');
        privateNote.textContent='Outside this report';
        document.getElementById('app').append(privateNote);
        window.print = () => {
            window.printCopy = document.getElementById('print-report').cloneNode(true);
        };
    }""")
    selected.locator("[data-tool=coach-print]").click()
    assert not find("#print-report").count()
    page.evaluate("() => { document.body.append(window.printCopy); }")
    page.emulate_media(media="print")
    assert find("#print-report .fb-after").is_visible()
    assert not find("#print-report button").count()
    assert not page.get_by_text("Outside this report").is_visible()
    assert not find("#app").is_visible()
    assert "isolated-stub-only" not in find("#print-report").inner_text()
    if os.getenv("PREVIEW_DIR"):
        page.pdf(path=os.path.join(os.environ["PREVIEW_DIR"],"feedback.pdf"),format="A4")
    page.emulate_media(media="screen")
    page.evaluate("() => window.printCopy.remove()")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    find('.result-tabs [data-key=plan]').click()
    find('[data-plan-step=gap]').check()
    page.get_by_text("1 of 6 complete").wait_for()
    with page.expect_download() as download:
        find('[data-tool=download-plan]').click()
    assert "[x]" in download.value.path().read_text()
    page.reload()
    find('.result-tabs [data-key=plan]').click()
    assert find('[data-plan-step=gap]').is_checked()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    find('[data-tool=plan-practice]').click()
    find('[data-sh=answer]').wait_for()
    assert not errors, errors
    print("Shared mobile review passed")


def run():
    f=fixtures.Connectors()
    with patch.dict(os.environ,SH_LOCAL_AI="1",SH_PERSONAL_AI="1",SH_WORKSPACE_AI="1"), patch.object(
            personal_ai.P,"request_json",side_effect=AssertionError("Unexpected network call")) as provider:
        try:
            f.setUp()
            os.environ["SH_LOCAL_AI"]="0"
            with make_server("127.0.0.1",0,f.app,threaded=True) as server:
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
                        check(browser,f"http://127.0.0.1:{server.server_port}/",f)
                        browser.close()
                finally:
                    server.shutdown()
            provider.assert_not_called()
        finally:
            f.doCleanups()


if __name__=="__main__":
    run()
