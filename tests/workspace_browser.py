"""Offline browser regression tests. Run with PYTHONPATH=. python tests/workspace_browser.py."""
import os
import threading
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

import personal_ai
import test_connectors as fixtures


def inspect_workspace(browser, base, email):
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

    if email == "applicant":
        navigate("resume")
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
        find("[data-key=coach]").click()
        question = find(".rc-ask textarea")
        question.fill("Can I explain my project better?")
        navigate("applications")
        navigate("resume")
        assert question.input_value() == "Can I explain my project better?"
        find(".provider-link a").click()
        find("[name=credential]").fill("offline-synthetic-key")
        find("[name=model]").fill("offline-model")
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


def run():
    fixture = fixtures.Connectors()
    with patch.dict(os.environ, SH_LOCAL_AI="1", SH_PERSONAL_AI="1"), patch.object(
        personal_ai.P, "request_json", side_effect=AssertionError("Unexpected provider request")
    ) as provider:
        try:
            fixture.setUp()
            os.environ["SH_LOCAL_AI"] = "0"
            fixture.upload()
            with make_server("127.0.0.1", 0, fixture.app, threaded=True) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    with sync_playwright() as pw:
                        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
                        for email in ["applicant", "owner"]:
                            inspect_workspace(browser, f"http://127.0.0.1:{server.server_port}/", email)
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
