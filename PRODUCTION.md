# SmartHire release and operations

## What a visitor can do

Sign in as an applicant and open **Resume**. Upload a text-based PDF or DOCX, choose a target and select **Save and review**. The checklist, evidence gaps, rewrites and practice questions work without a provider. A rating measures evidence in the document for this target. A changed target can also change the score.

For a model report, first go to **API Key**, select a provider and a text model, set a daily limit and save a restricted key. With **Full API review** checked, choose a report language and confirm the review. Keep this login active. The worker submits filtered text and target details to that provider, validates quotes against the submitted text, and saves the report. Check claims against the original before using any edit. Contact filtering can miss personal details. Review your provider's processing terms before sending real data. Removing a key prevents future requests using that connection. It cannot recall data already sent.

The default limit is 20 generation attempts per UTC day. Set 1–200 per connection. Attempts are counted across the account. Costs use optional per-million prices and reported token counts. Estimates can omit charges. Set hard spending controls with your provider. Failed and retried calls can count. A short rate limit allows one automatic retry. Check the status and switch providers manually if needed. The checklist stays available. ChatGPT via MCP requires a user-initiated conversation and a linked account.

Recruiters can inspect evidence and prepare consistent interview questions. Review the original submission and verify missing evidence with the applicant. Keep all employment decisions with a responsible human. Calendar export opens a one-hour event draft containing the time. Create and paste a Meet link separately. Browser speech features depend on device support.

## Deployment checks

1. Record the source revision and previous deployment ID. Use a staging database for rehearsals. Take a consistent database snapshot and preserve the original encryption key separately before a migration. New tables are created on startup. Never initialize a test suite against customer data.
2. Run `python -m unittest discover -s tests -v` and `python verify_https.py`. With Playwright and Chromium installed, run `PYTHONPATH=. python tests/workspace_browser.py` and `python tests/feedback_browser.py`. Browser tests use fictional files and simulated providers.
3. On Railway, run **one replica** with a persistent volume at `/data` and all four secrets described in [the hosting guide](CONNECTORS.md). A volume can cause brief downtime during deployments. The restricted launcher sets seven-day original file expiry, disables hosted model generation and permits encrypted personal connections unless `SH_PERSONAL_AI=0`. Original file expiry does not guarantee erasure of extracted text or all account records.
4. Check `/healthz` for the web service and `/readyz` for database access and a worker heartbeat less than 180 seconds old. Alert on sustained HTTP 503, disk pressure, queue growth, failed backups and delivery errors. Inspect the administrator's operations panel. Keep payloads and keys out of logs.
5. Smoke-test a fictional upload, review, export, role isolation and deletion. Verify MCP discovery and the unauthorized challenge. If checks fail, return to the recorded image, retain the same volume and secrets, and repeat checks. Only restore a snapshot after assessing writes since the snapshot.

## Before accepting paying customers

- Arrange durable hosting, uptime monitoring and encrypted off-site backups. A trial volume alone is insufficient. Use the [backup instructions](README.md) for Compose. Restore into isolated storage with the matching file key and verify decryption, record counts and access boundaries. Document the recovery time. For multi-instance deployments use PostgreSQL and test worker concurrency under the planned load first.
- Configure a verified sender, SMTP and password recovery. Railway requires `SH_ENABLE_SMTP=1` plus `SMTP_HOST`, `SMTP_FROM` and the server's port, security and credentials. Verify delivery and reset expiry before opening registration.
- Set privacy, retention and deletion policies for files, extracted data, feedback and backups. Review local employment and accessibility obligations. Evaluate bias and error rates on representative synthetic documents. Complete security and load testing before expanding beyond the pilot.
- Optional billing requires unique recurring Stripe Price IDs, server and webhook secrets and a verified webhook. Set `SH_ENABLE_BILLING=1` on Railway only after test-mode checkout, cancellation and entitlement tests. `STRIPE_TIER_STUDENT`, `STRIPE_TIER_PROFESSIONAL`, `STRIPE_TIER_RECRUITER` and `STRIPE_TIER_ENTERPRISE` enable their respective tiers. Existing Premium price IDs still work. No sale prices are assumed. Free includes 10 reviews or 10 bulk files per month. Student and Professional allow 50 and 150 reviews. Recruiter and Enterprise allow 500 and 2,000 bulk files. A batch accepts up to 100 files within the allowance.


## Optional workspace-funded resume reports

The free **My resume → Action plan** tab uses local checklist findings. Each applicant can check off six private tasks, download a text copy and rehearse a question with its follow-up. Steps are stored against the current review. Replacing the file, changing the target or deleting the review clears those steps. A completed report stays linked across sign-ins while the underlying review and report still exist.

The shared provider starts unconfigured. On self-hosted installations, set `SH_WORKSPACE_AI=1` on the web service and worker to make the setup available. The Railway launcher exposes setup to administrators by default. Use `SH_WORKSPACE_AI=0` to disable workspace requests. This feature has a separate switch from operator-defined processing routes and personal keys. Require HTTPS and the same protected `SH_FILE_KEY` on both processes.

1. As administrator, open **AI integrations → Workspace resume reviews**. Select a text model, supply a dedicated restricted key, set per-person and total daily limits plus the monthly limit, and optionally enter token prices. Review the provider's terms for personal data. Enter the administrator password and confirm potential charges to enable. The key is encrypted at rest and is never returned by the dashboard.
2. **Test connection** sends a fictional question to the saved provider. This can cost money. Do not use real applicant documents for connection checks. A workspace key cannot be used to send arbitrary prompts from an applicant or recruiter account.
3. Applicants can leave **Optional full review** unchecked for the ordinary checklist, or explicitly select the displayed workspace provider and consent to one review. If a personal connection is also present, changing the source clears consent. A new key revision requires a fresh request. Report languages are selected on each submission.
4. Limits count attempts in UTC, including tests and failed calls. Counters survive key rotation. Estimates exclude unreported token usage and can differ from billing. Enforce hard monetary limits at the provider. The dashboard reports aggregate usage without exposing document contents. Raw metering rows are pruned after about 31 days. Deleting a user removes the meter's user reference.
5. Removing the key blocks further dispatch and invalidates pending jobs. A request already transmitted cannot be recalled. Workspace requests do not retry or switch providers automatically. A failure leaves the local checklist available. The existing separate server API route for private reviews and a workspace provider cannot be enabled together.

Run `PYTHONPATH=. python tests/shared_browser.py` with Playwright and Chromium for an isolated two-account test. All provider responses are simulated.

