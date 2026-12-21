"""Offline end-to-end checks for provider-only resume workflows."""
import json
import os
import threading
from contextlib import closing
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import personal_ai
import test_connectors as fixtures
import review_jobs
from test_studio import SAMPLE, REPORT
from db import connect
from worker import review_one


def check(page, base, fixture):
    errors=[]
    page.on('pageerror',lambda exc:errors.append(str(exc)))
    page.on('dialog',lambda dlg:dlg.accept())
    page.set_default_timeout(6500)
    page.goto(base)
    find=page.locator
    from worker import screen_one
    fixture.submit("billing.docx",SAMPLE)
    with closing(connect(fixture.dbfile)) as c:
        assert screen_one(c)
    page.reload()
    page.fill('#auth-form [name=email]','owner@example.test')
    page.fill('#auth-form [name=password]','example passphrase')
    page.click('#auth-form button[type=submit]')
    find('[data-action=candidate]').first.wait_for()
    page.goto(base+'#api-key')
    find('select[name=model]').select_option('__custom__')
    find('[name=customModel]').fill('offline-model')
    find('[name=credential]').fill('synthetic-offline-test-key')
    page.click('[data-sh=pa-connect] [type=submit]')
    find('[data-tool=pa-test]').wait_for()
    page.goto(base+'#candidates')
    find('[data-action=candidate]').first.click()
    form=find('[data-sh=hiring]')
    form.wait_for()
    assert 'ChatGPT' not in page.locator('body').inner_text()
    form.locator('[name=consent]').check()
    from test_hiring import GUIDE
    with patch.object(personal_ai,'generate',return_value=json.dumps(GUIDE)) as provider:
        form.locator('[type=submit]').click()
        find('.brief-exercise').wait_for()
        provider.assert_called_once()
    assert find('.brief-item').count()==3
    find('.brief-item summary').nth(1).click()
    assert 'Developed Flask services' in find('.brief').inner_text()
    for width in (320,390,1280):
        page.set_viewport_size(dict(width=width,height=850))
        assert page.evaluate("document.querySelector('dialog').scrollWidth <= document.querySelector('dialog').clientWidth")
        if os.getenv('STUDIO_IMAGES'):
            find('.brief').screenshot(path=os.environ['STUDIO_IMAGES']+'/hiring'+str(width)+'.png')
    page.keyboard.press('Escape')
    page.goto(base+'#ai-work')
    find('.ai-record summary').first.click()
    find('.brief-item').first.wait_for()
    assert not errors,errors


def run():
    fixture=fixtures.Connectors()
    with patch.dict(os.environ,SH_API_ONLY_REVIEWS='1',SH_LOCAL_AI='1',SH_PERSONAL_AI='1'), \
            patch.object(personal_ai.P,'request_json',side_effect=AssertionError('Unexpected traffic')) as http:
        try:
            fixture.setUp()
            os.environ['SH_LOCAL_AI']='0'
            with make_server('127.0.0.1',0,fixture.app,threaded=True) as server:
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
                        check(browser.new_page(reduced_motion='reduce'),f'http://127.0.0.1:{server.server_port}/',fixture)
                        browser.close()
                finally:
                    server.shutdown()
            http.assert_not_called()
        finally:
            fixture.doCleanups()


if __name__=='__main__':
    run()
    print("Recruiter browser checks passed")

