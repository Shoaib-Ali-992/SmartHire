"""Run with Python and Playwright Chromium. Uses fictional, offline content only."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

STATIC = Path(__file__).resolve().parents[1] / "static"
QUESTION = "How did you measure the dashboard's performance?"
SAMPLE = r"""\### Three Most Important Changes

1\. \*\*Show the scale of your work.\*\* Give one verified measure of impact.
2\. \*\*Expand the technical context.\*\* Name the database and test framework.&#x20;
3\. **Explain the outcome.** Who used the dashboard?

\---

### Truthful Bullet Rewrite
**Before:**
"Built an internal tool."

**After (using existing evidence):**
"Built a Flask dashboard for the inventory team."

### ATS Readability
- Use clear headings.
- Check the text order.
  * Compare it to the exported PDF.
*ATS limitation note:* Layout needs a separate review.

### Practice Interview
Q> """ + QUESTION + """
A> I recorded the time to load the same report before and after the change.
Follow-up: How did you choose your test data? [verify]"""


def run():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
        page = browser.new_page()
        page.set_content('<main class="rc-panel"><article class="rc-answer"></article></main>')
        for f in ["styles.css", "integrations.css", "feedback.css"]:
            page.add_style_tag(path=str(STATIC / f))
        page.add_script_tag(content="""let urdu=false;
            function e(text) {
              const t = document.createElement('div');
              t.textContent = text;
              return t.innerHTML;
            }""")
        page.add_script_tag(path=str(STATIC / "feedback.js"))
        page.evaluate("""([answer,q]) => {
            const data = {resume_summary:answer, interview_questions:[q]};
            const visible = feedbackView.fields(data);
            if (visible.interview_questions) throw Error('Duplicate question');
            if (feedbackView.questions(visible.resume_summary)[0] !== q) throw Error('Lost question');
            document.querySelector('article').innerHTML = feedbackView.render(visible.resume_summary);
        }""", [SAMPLE, QUESTION])
        article = page.locator("article")
        assert article.locator("h4").count() == 4
        assert article.locator("ol > li > strong").count() == 3
        assert article.locator("ul ul li").count() == 1
        assert article.locator("h5").count() == 2
        assert article.locator("em").inner_text() == "ATS limitation note:"
        assert article.locator(".fb-question p").inner_text() == QUESTION
        assert article.locator(".fb-answer p").count() == 1
        assert article.locator(".fb-follow p").count() == 1
        exported = article.evaluate("el => feedbackView.text(el)")
        assert all(x not in exported for x in ["\\", "###", "**", "&#x20;", "Q>", "A>"])
        assert "2. Expand" in exported and "• Use clear headings." in exported
        assert exported.count(QUESTION) == 1 and "[verify]" in exported
        for width in (390, 1200):
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate("document.documentElement.scrollWidth") <= width
            if os.environ.get("PREVIEW_DIR"):
                article.screenshot(path=str(Path(os.environ["PREVIEW_DIR"]) / f"review{width}.png"))
        page.evaluate("""() => {
            urdu=true;
            document.querySelector('article').innerHTML=feedbackView.render(
              '### اپنی مہارتیں دکھائیں\\n1. **تجربہ** تفصیل سے لکھیں\\nQ> آپ نے کیا بنایا؟\\nA> جواب\\n<img src=x onerror=alert(1)>');
        }""")
        assert article.locator("h4").evaluate("el=>getComputedStyle(el).direction") == "rtl"
        assert article.locator(".fb-question .fb-tag").inner_text().startswith("سوال")
        assert article.locator("img,script").count() == 0
        assert "<img" in article.inner_text()
        browser.close()


if __name__ == "__main__":
    run()
    print("Feedback browser checks passed")
