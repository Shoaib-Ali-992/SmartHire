# SmartHire release audit

For the Next.js and FastAPI branch, start with [build checks and PostgreSQL cutover](MIGRATION.md). Treat prior hosted observations below as historical until verified on the target deployment.

**Release decision** — suitable for a controlled pilot with fictional records. Hold commercial onboarding until the recovery, email, availability, privacy and model-quality checks below have owners and evidence. A green web check alone cannot confirm that a worker, mail service or AI provider is usable.

This review covers the 15 original functional requirements, the current applicant, recruiter and administrator flows, report formatting and release operations. It combines source inspection, synthetic tests and read-only endpoint checks. No real customer resume or paid generation was needed. Provider replies were simulated. Configuration observations belong to the time of testing and must be checked again at launch.

## API-only resume studio release

The Railway launcher now requires a provider for private scoring, rewriting and interview answer feedback. The earlier checklist and fallback descriptions below apply to previous releases or the offline pilot. Local extraction and keyword checks supply diagnostics only. No new billing plan or workspace key is enabled by this change.

Run `python -m unittest discover -s tests` and `PYTHONPATH=.:tests python tests/studio_browser.py` with Playwright Chromium installed. The studio tests use fictional documents and simulated provider responses. They check all listed provider formats, authorization, consent, malformed replies, evidence validation, failure recovery, replacement, editing, practice and export. Before a commercial rollout, evaluate real provider output, latency, Urdu feedback, false claims, score consistency and rate limits on a consented test set. Verify provider spending caps and data processing terms separately.

## Requirements and evidence

| # | Area | Assessment | Acceptance check or remaining work |
|---|---|---|---|
| 1 | Registration, roles and sign-out | Tested | A login keeps the assigned role. Applicant, recruiter and administrator actions have separate server checks. Recheck invitation policy, recovery and administrator MFA before launch. |
| 2 | Job lifecycle | Implemented | Create, edit, close and archive are present. Deletion is limited to jobs without applications. Preserve the job snapshot on submissions. |
| 3 | Browse and apply | Tested | Applicants can submit a saved resume or a new PDF or DOCX. Check deadline behavior across time zones. |
| 4 | Text extraction | Partial | The file limit is 5 MB. PDF extraction reads pages 1–12. Text is capped at 150,000 characters. Image-only PDFs may require manual review. Add an extraction preview and a warning for omitted pages. |
| 5 | Structured resume parsing via AI | Partial | The application extracts structured fields locally. A shared model report adds coaching when authorized. Do not claim that a model verified all extracted details or processed every submission. Add field-by-field applicant correction and evaluate complex layouts. |
| 6 | Evidence and match score | Tested with synthetic cases | Requirement coverage and resume writing quality are separate measurements. Explain weak evidence and missing skills. Never interpret scores as hiring probabilities. |
| 7 | Ranked view and filtering | Implemented | Recruiters can filter by role, skill, score, experience, status and date. Validate performance on a large single job. Keep individual evidence visible. |
| 8 | Recruiter decisions | Tested | Review, shortlist, hold and rejection remain human actions. Confirm stage changes and dated events with both roles. |
| 9 | Interview preparation | Partial | Local questions and answer practice work. The personal recruiter API prompt uses job details. Check real provider responses with synthetic data before promising personalized external interviews. |
| 10 | Applicant feedback | Tested locally | Checklists, action steps, mock interviews and formatted feedback are usable without a paid provider. Provider-backed reports depend on model access and per-request consent. |
| 11 | Applicant emails | Configuration required | Verify receipt, shortlist, rejection and password recovery through a real test inbox. Check duplicate prevention, expiry, bounce and delivery failures. |
| 12 | Daily recruiter digest | Configuration required | The worker schedules a UTC digest. Validate the time window across a restart and a day boundary. An idle or sleeping worker cannot guarantee timely delivery. |
| 13 | Recruiter exports | Implemented | Candidate CSV and PDF are separate from individual feedback exports. Check filtered rows, long names, right-to-left labels and pagination with representative data. |
| 14 | Dashboard statistics | Implemented | Activity is available as a chart and a date table. The average shows scored and total counts. Stage buttons and table rows open matching candidate lists. |
| 15 | Validation, retries and failure handling | Partial | File checks and usage limits are present. Personal automatic reviews may retry one short rate limit. Workspace requests avoid automatic retry. The checklist remains available. Cross-provider transfer needs an approved route and permission. |

## Dashboard checks

- After signing in as an applicant, open **Home**. A new account has an upload action. A completed private review shows the writing score, separate from any job match. Open **Action plan**, mark a task and return home. Replacing the review resets this count. Opening Home does not trigger a model request.
- Check a saved job, a submitted application and an upcoming interview. Only future scheduled interviews count. Interview times use the device time zone. Closing dates use UTC. The job list omits roles already applied to, while the open count includes all roles shown in Browse jobs.
- Sign in as the recruiter and select a pipeline stage. The candidate filters show the corresponding status or interview stage. The bars use all applications as the denominator. Shortlist status can overlap with a meeting or offer. The average match uses only applications with numeric match scores.
- Expand **View date breakdown**. The 7, 14 and 28 day windows include today and group applications into seven UTC ranges. Select **View** to inspect the matching candidates using the same inclusive UTC dates. Check that the selected range count matches the table before changing the filters.
- Check each role in English and Urdu, light and dark modes, at phone and desktop widths. Existing links to jobs, applications and private reviews remain available. No data migration is required.

## Feedback defects addressed in this release

| Observed input or failure | Change | How to verify |
|---|---|---|
| Literal line breaks, escaped Markdown, fenced reports, inline bullets and short headings | Normalized text is rendered as headings, paragraphs and lists. | Open the same saved answer on a phone and desktop. Check numbering, indents and mixed Urdu and English. |
| Markdown tables appear as pipes | Real header and data cells, with local horizontal scrolling for wide tables. | Try a three-column skills comparison at 320 px and navigate with the keyboard. |
| Edits and interview answers run together | Before, After and Why blocks and labeled question, answer and follow-up sections. | Rehearse questions from a saved answer and verify that repeated questions do not appear twice. |
| Array fields use inconsistent formatting | Structured items use the same safe renderer as free text. | Inspect AI workspace and the linked private report. |
| Plain-text download loses structure | Copy report, download text, and print or save only the selected report as PDF. | Confirm headings, table data, numbered items and privacy. Disable browser print headers if the URL should be omitted. |
| Model stops at its output limit | Incomplete provider replies are rejected with an actionable message or a separate status. | Use synthetic finish reasons from each supported response family. No paid retry should start. |

The renderer supports a restricted Markdown subset. It does not run model-provided HTML, fetch images or create interactive external links. Free-form formatting is best effort. Templates that use explicit headings, one bullet per line and short comparisons remain the most reliable. The application does not rewrite historical source records during display.

## Launch gates

| Priority | Owner | Evidence needed to open the gate |
|---|---|---|
| P0 | Operations | Encrypted off-site snapshot, independently retained file key and a timed restore into an isolated database. Verify file decryption, access boundaries, counts and recent submissions after recovery. |
| P0 | Operations | Durable host and continuously available worker. Monitor both `/healthz` and `/readyz`, queue age, failed email delivery, disk, backup age and provider failure rates. Exercise a failure alert and a rollback. |
| P0 | Identity and support | Verify sender domain, SMTP delivery, recovery links, account lockout recovery and privileged account MFA. Never publish credentials or setup codes. |
| P0 | Product and privacy | Data inventory and retention for originals, parsed profiles, answers, logs, exports and backups. Validate deletion on each surface. A seven-day file expiry alone cannot demonstrate full erasure. Review provider terms, hiring rules and privacy notices for the deployment jurisdiction. |
| P0 | Engineering and security | Review least privilege, current dependencies, upload isolation and malware handling. Add scanning or equivalent quarantine for untrusted originals before wider use. Obtain an independent security assessment. |
| P0 for AI marketing | AI lead | Verify each advertised provider and model with a restricted account, explicit spending limits and fictional data. Test redaction, missing evidence, no invented achievements, Urdu quality, quota errors, expiration and revocation. |
| P0 for paid subscriptions | Finance | Approve prices, refunds and support. Exercise test checkout, signature verification, replay, cancellation and role entitlements before switching to live payments. |
| P1 | Engineering | Benchmark the documented 20-job, several-thousand-resume workload outside production. Compare p50 and p95 page rendering and queue-to-result latency against the 3-second and 30-second goals. Include cold starts, bursts, scanned files, provider outages and mail backlog. |
| P1 | Engineering | The workspace currently returns broad candidate lists, and the worker handles background tasks in sequence. Add server-side filtering and pagination, separate slow model requests from mail, and test PostgreSQL migration before increasing replicas. |
| P1 | Design | Make the upload and review action primary, show the selected provider and costs beside consent, and keep account configuration in settings. Add a one-screen checklist for the first recruiter job and a clear recovery path for unreadable files. |
| P1 | Accessibility | Test keyboard-only navigation, focus after dialogs, chart alternatives, screen-reader announcements, dark mode, 200% zoom, text direction and local-language coverage. The current mobile tests cover selected flows only. |
| P2 | Product | Add resume variants, compare like-for-like targets, evaluate live voice on supported devices and integrate calendar authorization before promising two-way sync. |

## Repeatable release checks

Run in a disposable environment with fictional fixtures. See [production operations](PRODUCTION.md) for deployment and rollback.

```sh
python -m unittest discover -s tests -v
python verify_https.py
SH_LOCAL_AI=0 python benchmarks.py
PYTHONPATH=. python tests/feedback_browser.py
PYTHONPATH=. python tests/workspace_browser.py
PYTHONPATH=. python tests/shared_browser.py
python tests/release_smoke.py "$SH_PUBLIC_URL"
```

The browser scripts require Playwright and Chromium. Set `CHROMIUM` to a local executable when needed. The public smoke check compares served assets against this checkout, verifies the anonymous session and security headers, and checks the web and worker endpoints. Add `--require-email` to enforce mail checks as release conditions. Configuration and discovery checks cannot prove inbox delivery or authenticated use.

The local run passed 66 unit and integration checks, the three browser scripts and the isolated HTTPS test. Five workspace cases were also exercised on a disposable PostgreSQL cluster. The 12 synthetic skill examples produced 16 expected hits with no misses or extra matches. All 12 paired name substitutions retained the same score. This small regression set cannot establish general accuracy, fairness, production capacity or job performance. No production load test, real payment, paid AI generation or disaster-recovery drill was performed.

