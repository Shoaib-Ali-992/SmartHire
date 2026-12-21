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
    page.fill('#auth-form [name=email]','applicant@example.test')
    page.fill('#auth-form [name=password]','example passphrase')
    page.click('#auth-form button[type=submit]')
    page.click('.home-review .btn')
    find('.studio-drop').wait_for()
    def layout(label):
        for width,height in [(320,800),(375,812),(844,390),(1024,840),(1366,950)]:
            page.set_viewport_size(dict(width=width,height=height))
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),(label,width)
            if os.getenv('STUDIO_IMAGES') and width in (375,1366):
                page.screenshot(path=os.environ['STUDIO_IMAGES']+'/'+label+str(width)+'.png')
        assert not errors,errors
    layout('upload')
    assert not find('[name=autoConsent]').count()
    page.click('.studio-connect a')
    find('select[name=model]').select_option('__custom__')
    find('[name=customModel]').fill('offline-model')
    find('[name=credential]').fill('synthetic-offline-test-key')
    page.click('[data-sh=pa-connect] [type=submit]')
    find('[data-tool=pa-test]').wait_for()
    page.goto(base+'#resume')
    find('[name=autoConsent]').wait_for()
    file=dict(name='initial.docx',mimeType='application/vnd.openxmlformats-officedocument.wordprocessingml.document',buffer=SAMPLE)
    find('.studio-drop input').set_input_files(file)
    find('[name=autoConsent]').check()
    find('#private-form [type=submit]').first.click()
    find('.studio-wait').wait_for()
    def complete(report):
        with closing(connect(fixture.dbfile)) as c,patch.object(personal_ai,'generate',return_value=json.dumps(report)) as generate:
            assert review_one(c)
            assert review_jobs.process(c)
            generate.assert_called_once()
    complete(REPORT)
    find('.studio-gauge').wait_for(timeout=16000)
    assert find('.studio-gauge strong').text_content()=='36/100'
    assert find('.studio-criterion').count()==5
    assert find('.brief-grid article').count()==3
    layout('review')
    page.click('[data-tool=language]')
    page.click('[data-tool=theme]')
    layout('urdu')
    page.click('[data-tool=language]')
    page.click('[data-tool=theme]')
    page.click('.result-tabs [data-key=ats]')
    assert '5 / 6' not in find('.studio').inner_text()
    page.click('.result-tabs [data-key=interview]')
    assert find('.studio-item').count()==3
    page.click('.result-tabs [data-key=plan]')
    with page.expect_response(lambda r: r.url.endswith('/progress') and r.ok):
        find('[data-plan-step=gap]').check()
    page.click('.result-tabs [data-key=coach]')
    find('[data-sh=pa-ask]').wait_for()
    assert 'Quick guide' not in find('.rc-panel').inner_text()
    page.click('.result-tabs [data-key=interview]')
    page.click('[data-tool=plan-practice]')
    find('[name=answer]').fill('I tested a billing query with a fixture.')
    with patch.object(personal_ai,'generate',return_value='## Feedback\n- Describe the expected response.') as coach:
        page.click('[data-sh=answer] [type=submit]')
        find('#sh-practice .ai-text li').wait_for()
        coach.assert_called_once()
    assert 'Practice score' not in find('#sh-practice').inner_text()
    page.click('[data-tool=end-practice]')
    page.goto(base+'#resume')
    page.click('.result-tabs [data-key=review]')
    page.click('[data-tool=from-review]')
    find('#studio-paper').wait_for()
    assert 'Python mock inventory' in find('#studio-paper').inner_text()
    find('[name=target]').fill('Backend developer')
    find('[name=projects]').fill('Portfolio editor')
    assert 'Portfolio editor' in find('#studio-paper').inner_text()
    layout('builder')
    with patch.object(personal_ai,'generate',return_value=json.dumps(REPORT)) as generate:
        page.click('[data-sh=writer] [type=submit]')
        find('[data-tool=studio-undo]').wait_for()
        generate.assert_called_once()
    page.click('[data-tool=studio-undo]')
    assert 'Portfolio editor' in find('#studio-paper').inner_text()
    for kind in ('pdf','docx'):
        with page.expect_download() as export:
            page.click('.studio-export [data-key='+kind+']')
        assert export.value.suggested_filename.endswith('.'+kind)
    page.goto(base+'#resume')
    page.click('[data-action=save-file]')
    file['name']='replacement.docx'
    find('dialog .studio-drop input').set_input_files(file)
    page.check('dialog [name=autoConsent]')
    find('dialog #private-form [type=submit]').first.click()
    find('.studio-wait').wait_for()
    complete({'unexpected':'no score'})
    find('.studio-warning').wait_for(timeout=16000)
    assert 'replacement.docx' in find('.studio-heading').inner_text()
    assert not find('.studio-gauge').count()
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
    print("Studio browser checks passed")

