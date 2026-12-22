"""Offline browser regression tests. Run with PYTHONPATH=. python tests/workspace_browser.py."""
import os
import threading
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from api_test import make_server

import personal_ai
import test_connectors as fixtures
from contextlib import closing
from test_release import REPORT
from db import connect
from worker import review_one
import review_jobs


def inspect_workspace(browser, base, email, dbfile):
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(base)
    find = page.locator
    find("#auth-form [name=email]").fill(email + "@example.test")
    find("#auth-form [name=password]").fill("example passphrase")
    find("#auth-form button[type=submit]").click()
    find(".mobile-nav").wait_for()
    assert find(".mobile-nav a").count() == 4
    assert find("header .key-access").is_visible()

    def navigate(route):
        find(f'.mobile-nav a[href="#{route}"]').click()

    def check_widths():
        for width in [320, 390, 768, 915, 1366, 390]:
            page.set_viewport_size({"width":width, "height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (email, width)

    if email == "applicant":
        assert find(".home-score strong").inner_text().endswith("/100")
        assert find(".home-stats strong").all_text_contents() == ["1","0","1","0"]
        assert not find(".pipeline-overview").count()
        check_widths()
        find("[data-tool=language]").click()
        find("[data-tool=theme]").click()
        check_widths()
        find("[data-tool=language]").click()
        find("[data-tool=theme]").click()
        from datetime import datetime, timezone, timedelta
        with closing(connect(dbfile)) as c:
            aid=c.execute("SELECT id FROM applications LIMIT 1").fetchone()["id"]
            for minutes, total in [(10,"1"),(-60,"0")]:
                start=(datetime.now(timezone.utc)+timedelta(minutes=minutes)).isoformat()
                c.execute("""INSERT INTO meetings(application_id,start_at,stage)
                          VALUES(?,?,'Interview scheduled')
                          ON CONFLICT(application_id) DO UPDATE SET start_at=excluded.start_at""",(aid,start))
                page.reload()
                find(".home-stats strong").first.wait_for()
                assert find(".home-stats strong").last.text_content()==total
                if minutes>0:
                    assert find(".home-next a").get_attribute("href").endswith("/details")
            c.execute("DELETE FROM meetings WHERE application_id=?",(aid,))
        find(".home-progress").click()
        with page.expect_response(lambda r: r.url.endswith("/progress") and r.ok):
            find("[data-plan-step=gap]").check()
        find(".home-link").click()
        assert find(".home-progress progress").get_attribute("value") == "1"
        find(".home-review .btn").click()
        find(".result-tabs [data-key=review][aria-pressed=true]").wait_for()
        edit = find("[data-tool=from-review]")
        box = edit.bounding_box()
        assert box["y"] + box["height"] < 844
        edit.click()
        work = find("[data-sh=writer] [name=work]")
        work.fill("Created the sample report")
        navigate("mock")
        navigate("resume")
        find('.context-nav a[href="#builder"]').click()
        assert work.input_value() == "Created the sample report"
        navigate("resume")
        find(".result-tabs [data-key=coach]").click()
        question = find(".rc-ask textarea")
        question.fill("Can I explain my project better?")
        navigate("applications")
        navigate("resume")
        assert question.input_value() == "Can I explain my project better?"
        find(".provider-link a").click()
        find("[name=credential]").fill("offline-synthetic-key")
        find("select[name=model]").select_option("__custom__")
        find("[name=customModel]").fill("offline-model")
        find("[data-sh=pa-connect] [type=submit]").click()
        find("[data-tool=pa-test]").wait_for()
        navigate("resume")
        direct = find("[data-sh=pa-ask]")
        assert direct.locator("textarea").input_value() == "Can I explain my project better?"
        direct.locator("[name=consent]").check()
        direct.locator("textarea").fill("Show me the first change.")
        navigate("browse")
        navigate("resume")
        assert direct.locator("textarea").input_value() == "Show me the first change."
        assert not direct.locator("[name=consent]").is_checked()
        find(".result-tabs [data-key=ats]").click()
        find(".coach-audit").wait_for()
        find(".result-tabs [data-key=interview]").click()
        find(".practice-header").wait_for()
    else:
        assert not find(".home-dashboard").count()
        find(".activity-data summary").click()
        find("[data-tool=language]").click()
        find("[data-tool=theme]").click()
        check_widths()
        find("[data-tool=language]").click()
        find("[data-tool=theme]").click()
        for days in ["14", "28", "7"]:
            find("#chart-period").select_option(days)
            assert find(".activity-data tbody tr").count() == 7
            assert find(".activity-data summary strong").text_content() == "1"
        check_widths()
        find(".activity-data button").click()
        assert find("[data-filter=from]").input_value() == find("[data-filter=to]").input_value()
        assert find(".candidate-list .person").count() > 0
        navigate("overview")
        find(".stage-grid [data-id='Interview scheduled']").click()
        assert find("[data-filter=stage]").input_value() == "Interview scheduled"
        assert find(".candidate-list .person").count() == 0
        find("[data-action=clear-filters]").click()
        navigate("candidates")
        find(".extra-filters summary").click()
        find("[data-filter=experience]").fill("55")
        assert find("[data-extra-count]").inner_text() == "1"
        find("[data-action=clear-filters]").click()
        find(".candidate-list .person").first.click()
        find("dialog[open] .resume-section[open] dl").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    page.close()


def automatic_upload(browser, base, fixture):
    page = browser.new_page(viewport={"width":390,"height":844})
    page.set_default_timeout(9000)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(base)
    find = page.locator
    find("#auth-form [name=email]").fill("applicant@example.test")
    find("#auth-form [name=password]").fill("example passphrase")
    find("#auth-form button[type=submit]").click()
    find(".mobile-nav").wait_for()
    assert not find(".home-score").count()
    find(".home-row[data-action=apply]").first.click()
    find("#apply-form").wait_for()
    page.keyboard.press("Escape")
    find(".home-review .btn").click()
    find("#private-form input[type=file]").wait_for()
    page.goto(base + "#api-key")
    service = find("[name=service]")
    picker = find("select[name=model]")
    credential = find("[name=credential]")
    picker.wait_for()
    assert "gemini-" in picker.text_content()
    for provider in personal_ai.SERVICES:
        service.select_option(provider)
        assert picker.locator("option").count() > 2
        assert picker.input_value() == ""
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        picker.select_option(index=1)
    service.select_option("anthropic")
    assert "claude-" in picker.text_content() and "gemini-" not in picker.text_content()
    find("[name=modelFilter]").fill("sonnet")
    assert "sonnet" in picker.text_content() and "haiku" not in picker.text_content()
    credential.fill("temporary-dummy-only")
    service.select_option("gemini")
    assert not credential.input_value() and not picker.input_value()
    assert "gemini-" in picker.text_content() and "claude-" not in picker.text_content()
    credential.fill("offline-example-only")
    with patch.object(personal_ai,"models",return_value=["test-model","test-model-2"]) as lookup:
        find("[data-tool=pa-models]").click()
        picker.select_option("test-model")
        lookup.assert_called_once_with("gemini","offline-example-only")
    assert "gemini-" not in picker.text_content()
    find("[data-sh=pa-connect] [type=submit]").click()
    find("[data-tool=pa-test]").wait_for()
    find('.mobile-nav a[href="#resume"]').click()
    find("#private-form input[type=file]").set_input_files({
        "name":"practice.docx",
        "mimeType":"application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "buffer":fixtures.fixtures.document(fixtures.RESUME)})
    find("[name=autoConsent]").check()
    find("#private-form [type=submit]").first.click()
    find(".coach-loading").first.wait_for()
    with closing(connect(fixture.dbfile)) as c, patch.object(personal_ai, "generate", return_value=REPORT) as generate:
        assert review_one(c)
        assert review_jobs.process(c)
        generate.assert_called_once()
    find(".pipeline [data-key=coach]").click(timeout=20000)
    find(".rc-answer").first.wait_for()
    assert "Built Flask services" in page.inner_text("body")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    page.close()


def run():
    fixture = fixtures.Connectors()
    with patch.dict(os.environ, SH_LOCAL_AI="1", SH_PERSONAL_AI="1"), patch.object(
        personal_ai.P, "request_json", side_effect=AssertionError("Unexpected provider request")
    ) as provider:
        try:
            fixture.setUp()
            os.environ["SH_LOCAL_AI"] = "0"

            with make_server("127.0.0.1", 0, fixture.app, threaded=True) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    with sync_playwright() as pw:
                        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
                        automatic_upload(browser, f"http://127.0.0.1:{server.server_port}/", fixture)
                        fixture.submit("cv.docx", fixtures.fixtures.document(fixtures.RESUME))
                        with closing(connect(fixture.dbfile)) as c:
                            assert fixtures.screen_one(c)
                        for email in ["applicant", "owner"]:
                            inspect_workspace(browser, f"http://127.0.0.1:{server.server_port}/", email,fixture.dbfile)
                        browser.close()
                finally:
                    server.shutdown()
                    thread.join()
            provider.assert_not_called()
        finally:
            fixture.doCleanups()


if __name__ == "__main__":
    run()
    print("Workspace browser checks passed")
