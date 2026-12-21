# SmartHire

[Release audit and commercial launch checks](RELEASE_AUDIT.md)

[اردو میں مکمل سیٹ اپ](START-UR.md)

SmartHire is a hiring workspace for small teams. Recruiters post roles, review ranked applications, access resumes submitted to their own jobs, shortlist candidates, and prepare interviews. Applicants can browse jobs, submit PDF or DOCX resumes, view role-specific feedback, and track or withdraw an application.

[Open the SmartHire pilot in GitHub Codespaces](https://codespaces.new/Shoaib-Ali-992/SmartHire)

Use the smallest available machine and check your personal [included usage](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces) before creating it. Use fictional data only. See [the setup steps](CONNECTORS.md#github-codespaces-pilot).

## Resume studio on Railway

The current [production workflow](PRODUCTION.md) uses your configured provider for private reviews. Upload or replace a file in **My resume**, or start with short notes in **Resume builder**. Select **Save only** to keep a file without analysis. After a successful review use **Edit AI resume**, check the English draft and download PDF or Word. The score evaluates writing evidence. Applicants should verify the feedback and all generated claims.

The offline pilot and its local scoring examples below use a separate configuration. They do not describe the API-only Railway release.

## Private action plan and optional shared reports

After a resume review, open **Action plan** for six steps, progress tracking, writing score history and interview rehearsal. This works without any API key. Administrators can also offer [opt-in workspace reports](PRODUCTION.md#optional-workspace-funded-resume-reports) with per-person, daily and monthly limits.

## Automatic review and release checks

Connect a personal API key and choose **Full API review** on a private upload. See [production checks and limits](PRODUCTION.md) for consent, usage, account tiers, verification and recovery.

## Direct answers with your own API key

Choose **API Key** in the main menu or Settings. Applicants and recruiters can also use AI workspace. Select a provider to populate the **Model** dropdown immediately. These suggestions are independent of your account. To replace them with the current provider list, enter a restricted API key and click **Load models**. Filter longer lists by name. Choose **Other** for a custom model ID. Select **Use for this session**. Loading a list checks access to model metadata only. After saving, **Test API** sends the displayed sample question to the chosen model. It can use provider credits. Only a successful reply verifies generation. Administrators can test their own key without changing the server configuration or accessing any applicant data.

Choose **Full review**, **ATS check**, **Interview prep** or ask your own question. Review what will be shared, confirm and select **Get answer here**. The response stays in your private review and AI workspace. Recruiters can draft job-based questions without sending applicant files. The standalone ATS and mock interview screens offer editable requests and display temporary replies. Quick guide and the existing ChatGPT connector remain available separately.

See [Personal API access](CONNECTORS.md#personal-api-access) for supported providers, privacy, limits and deployment settings.

## Connect ChatGPT Business

Start with the [Railway Free pilot](CONNECTORS.md#railway-free-pilot) or the [connector and hosting guide](CONNECTORS.md). The Render pilot uses a generated HTTPS address, an operator-only setup page and PostgreSQL. The included Docker Compose configuration is also available for a server you control. Review local AI and operator access before using real data.

## Account access

Each email has one role. The sign-in form asks for email and password. Optional Google sign-in is available for verified accounts. The server reads the role from the account, checks ownership on each request, and only returns records that the signed-in user can access.

| Account | Visible workspace | Access |
| --- | --- | --- |
| Applicant (including students) | Browse jobs, My applications, My resume, Resume builder, Career plan, Mock interview, Saved jobs, AI workspace, Settings | Open jobs and their own submissions, private file, ratings, coaching and interview practice |
| Recruiter | Overview, Job postings, Candidates, Interviews, Compare resumes, Hiring team, AI workspace, Settings | Their own job postings and applications submitted to those postings, including submitted files, decisions and reports. A delegated reviewer sees only role and skill summaries for shared applications. |
| Administrator | Administration, Accounts, Job moderation, Complaints, Activity log, AI integrations, Settings | Account access, company checks, reports, usage, spending limits and plan management. No access to submitted files, interview notes or private reviews. |

[اردو میں اکاؤنٹ اور بھرتی کی گائیڈ](ACCOUNT-GUIDE-UR.md)

Applicants and recruiters can register without a referral. Production sign-up requires a six-digit email code before the account is created. Configure Brevo or SMTP and run the worker before opening registration. New users see the verified address and role on a completion screen, receive a welcome email, and can follow the first steps on the dashboard. In Settings, users can see their join date and close other browser sessions. Offline development without mail skips the email step. Settings → Invite & earn provides a shareable referral link. See [email and reward setup](PRODUCTION.md#account-access-and-referral-credits). Use **Account menu → Sign out** to use a different account. Tabs in the same browser profile share a login and refresh on account changes. Signing out revokes that session on the server. Upgrading from a version without server-side session records requires users to sign in again.

## Final project walkthrough

1. Create a **Recruiter** account. Use **Post a job**, specify the skills to check and optionally set an application deadline in UTC. Sign out or use another browser profile for the applicant.
2. Create an **Applicant** account using another email. In **My resume**, save a private PDF or DOCX of up to 5 MB. No recruiter receives this file. To apply, choose **Browse jobs**, open the posting and explicitly select the saved resume or upload a different file. Select **Submit application**. The recruiter gets a copy of the submitted version. Replacing or removing the private file leaves that copy unchanged.
3. In **My applications**, open the resume review. Applicants see the role match, rating breakdown, skills evidence and specific edits. **Interview prep** provides practice questions, answer guidance, follow-ups, a checklist and a downloadable guide. **Application details** shows the submitted file, dated timeline and withdrawal option. Withdrawing removes the submission and revokes access through the app. It cannot recall copies already downloaded.
4. In the recruiter account, use **Candidates** to filter by job, status, score, skills, reported experience or date. Open **Interview guide** for a screened candidate to see the plan and download a scorecard. Download the filtered list as a CSV or PDF. A posting with applications can be closed, archived or restored as closed. A posting without applications can be deleted.
5. To check privacy, try the review link with a second applicant account and the candidate list with another recruiter. The second applicant cannot open the first review and the other recruiter cannot see applications submitted to jobs they do not own.

When sample mode is enabled, the sign-in page also offers separate **Applicant demo**, **Recruiter demo** and **Administrator demo** links. Use fictional data. For a private review, choose **Applicant demo → My resume → Use sample resume**, select **Python Developer** and click **Review resume**. For a job application, use **Browse jobs → Upload resume → Use sample resume → Submit application**. Demo changes are scoped to the tab and role. **Exit demo** clears the current demo. Use two real accounts for the end-to-end submission and review workflow, including private resume storage.

## Deploy on a single server

The default Compose file runs a web service and a background worker on a shared SQLite volume. An optional second Compose file runs PostgreSQL. Use a same-host HTTPS reverse proxy in front of port 3000. Compose binds the web service to loopback. The proxy must forward the request host, HTTPS protocol, and client address. Keep demo mode disabled for an installation that handles real applicant data.

1. Copy `.env.example` to `.env`. Generate a random `SH_SECRET_KEY`. For example, run `python3 -c 'import secrets; print(secrets.token_urlsafe(48))'` once. Generate `SH_FILE_KEY` with `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'`. Protect these keys separately from the database. Keep `.env` out of version control.
2. Set `SH_TRUSTED_HOSTS` to your application hostname and `127.0.0.1` for the internal health check. Set `SH_PUBLIC_URL` to the public HTTPS origin for OAuth, MCP or SMTP.
3. Run `docker compose up -d --build`. Use `docker compose ps` and `docker compose logs web worker` to check startup. Verify `/healthz` through the HTTPS address.
4. Select **Create an account** and choose **Recruiter** or **Applicant**. A referral code is optional and never grants elevated permissions.

5. Create a dedicated administrator account using `docker compose exec web flask --app wsgi create-admin admin@example.com`. Replace the address with an unregistered address you control. Enter a unique password when prompted, sign in through the normal sign-in page, and enable two-factor authentication in Settings. There is no public admin signup or default password. Use `flask --app wsgi create-admin admin@example.com` in a local virtual environment.

For a new PostgreSQL installation, set `POSTGRES_PASSWORD` to a random URL-safe value and run `docker compose -f compose.yml -f compose.postgres.yml up -d --build`. Use the same two `-f` options for later Compose commands. This creates a new database. Switching configurations does not migrate SQLite records. A managed PostgreSQL URL may also be supplied through `SH_DATABASE` in place of the SQLite path. Match the backup client to the server version. The included Debian client matches PostgreSQL 15. Writes are serialized for consistency and workers use leases. Load-test your specific deployment before increasing concurrency.

## Run locally

Use Python 3.12 and install Poppler so `pdftotext` is available on your path. Start the web service in one terminal.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python prepare_model.py
export SH_DATABASE="$PWD/instance/smarthire.sqlite3"
export SH_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
export SH_DEVELOPMENT=1
export SH_DEMO_ENABLED=1
uvicorn asgi:app --host 127.0.0.1 --port 3000 --no-access-log --no-proxy-headers
```

In another terminal, activate the same virtual environment and run the worker with the same database path. These local commands are for fictional data. Before using real files, configure the same persistent `SH_FILE_KEY` for both processes. Without it, development uploads are stored unencrypted.

```sh
. .venv/bin/activate
SH_DATABASE="$PWD/instance/smarthire.sqlite3" python worker.py
```

Open `http://127.0.0.1:3000`. Use a separate browser profile or an incognito window for the applicant account so the two accounts have separate sessions. For fictional data, set `SH_DEMO_ENABLED=1` before starting the web service. Sign out and select a demo from the sign-in page.

Run the included workflow tests with `python -m unittest discover -s tests -v` after installing dependencies and Poppler. They exercise PDF and DOCX screening, sign-in and logout, role and record ownership, private resume sharing and retention, application dates, archiving, PDF export and simulated AI provider failover.

## How resume reviews work

**My resume** works before you apply, including when there are no job postings. Choose **General resume quality**, an open job or **A role I specify**. For a custom role, enter its title and comma-separated skills. Choose **Save and review** or **Save only**. Use **Change review target** to review the same file against different requirements. This replaces the previous private review. Selecting the same target and revision again reuses its result. Replacement keeps the last completed rating, date, target and rubric for a comparison with the next reviewed version. Deleting the file removes that comparison and the review. The worker processes signed-in requests, so keep it running.

| Output | Basis | Interpretation |
| --- | --- | --- |
| General resume rating | Up to 30 for clear sections, 30 for examples, 20 for action verbs and 20 for measurable outcomes | Writing checklist out of 100 |
| Role match | Required skills found by explicit terms and known aliases, divided by the total requested skills | Documented skill coverage |
| Targeted resume rating | 50 for role coverage, 20 for work examples, 20 for recognizable sections and 10 for measured results | Resume feedback for that role |
| AI-selected examples | MiniLM retrieves up to two relevant excerpts from the resume | Starting points for practice or human verification |

Ratings describe the document. They cannot establish job performance, a percentile among applicants or the probability of being hired. Exact terms can miss equivalent skills. A keyword may appear without evidence of proficiency. Read each submission and evaluate job-related evidence before making a decision. SmartHire never automatically accepts or rejects applicants.

**Applicant practice.** Open **Interview prep** on a private review or a screened application. Each guide has five core exercises and an additional topic-specific exercise when the model finds a suitable topic. Practice aloud, expand the guidance, rehearse the follow-up and mark the exercise as practiced. Progress is local to that browser. The downloadable guide works offline.

**Recruiter interviews.** Open **Interviews → Interview guide** for a processed submission, including candidates still under review. A suggested 30-minute structure provides the same three core questions for the same posting criteria, evidence to listen for and a 1–5 scale. Use the optional resume prompts to clarify specific experience. The interviewer records evidence and scores manually. Use **Save evaluation** to retain notes in the private history or **Download scorecard** for a local copy. Closing without saving discards the draft. Review the questions for fairness and relevance, offer accommodations and refrain from asking about protected characteristics.

## AI configuration and cost control

The full ZIP includes the English [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) sentence transformer, its tokenizer and its Apache 2.0 license under `model/`. Source-only builds fetch the same pinned files with SHA-256 verification. It runs locally on the CPU via ONNX Runtime. It compares the meaning of resume excerpts, a target and practice topics. It selects examples and relevant exercises from a question library. All numerical ratings use an inspectable rubric. If the model cannot run, the service logs a warning and labels the rules-only result. The included container was tested on x86-64. Verify model compatibility on other hardware. English text and conventional section headings work best.

The worker extracts up to 12 pages of text from PDFs and the document body from DOCX files. Maximum upload size is 5 MB. A scanned or locked document needs readable text for scoring. In private reviews, replace the file. In submitted applications, the recruiter may review the original manually and the applicant can upload a readable replacement while still under review.

### Development

1. Keep `SH_LOCAL_AI=1` and `SH_EXTERNAL_AI=0`. The local model and workflow tests work without provider credentials. Demos always use local processing.
2. Use fictional data for testing. For API mode, configure a server key and model in both web and worker environments, set SH_EXTERNAL_AI=1 and enable the selected provider in Settings → AI integrations. The credential alone does not activate a route. Approve the cost and data transfer before saving API preferences.
3. Set `SH_AI_DAILY_LIMIT` to the maximum number of attempts per provider per UTC day. The default is 50. An administrator can override this for the deployment under **Administration → AI budget**. Set it to 0 to disable calls from the worker. This counter includes retries, persists across restarts and applies across all workers using the database. It is separate from provider quotas and does not guarantee a spending limit. Inspect counts and cooldowns with `docker compose exec web flask --app wsgi ai-usage`.
4. The worker reuses a result if application analysis and interview prompts use the same provider. Choosing different providers may send two separate requests. API routes fall back to local evidence on failure. Connector mode retains local checks and waits for user-initiated work in a linked client.
5. Check [active project limits](https://aistudio.google.com/rate-limit), [Gemini quotas](https://ai.google.dev/gemini-api/docs/rate-limits) and [current prices](https://ai.google.dev/gemini-api/docs/pricing). Google applies quotas per project. Multiple keys for that project share limits. Do not rotate accounts to bypass those limits. Request a higher quota or use a paid tier for sustained usage.

### Before using real applicant data

- The external integration sends job criteria and selected resume excerpts to the configured provider. Contact filtering reduces direct identifiers but cannot guarantee anonymity. Keep third-party processing off until you have approved data handling, eligibility, notices, retention and the appropriate lawful basis. Never submit real personal, sensitive or confidential data to Google's unpaid services. Google also restricts Gemini clients directed to or likely to be accessed by under-18s. For such student deployments keep Gemini disabled and review any other provider separately.
- Review the [Gemini terms](https://ai.google.dev/gemini-api/terms), [Google API terms](https://developers.google.com/terms), [prohibited uses](https://policies.google.com/terms/generative-ai/use-policy) and relevant hiring and privacy laws. Use individual service credentials with budget monitoring, rotate secrets for security, and keep them out of source code and browser storage. Evaluate accuracy and potential bias on representative examples before commercial use.
- Use synthetic examples for a demonstration. A private review does not create an application. Only the applicant can request its results. Recruiters see the analysis of the version explicitly submitted to their own posting.
- Configure SMTP credentials and `SH_PUBLIC_URL` for email verification, password recovery, application receipts, shortlist and rejection notices and a daily summary at UTC midnight for the previous day.

Design references include the [OPM structured interview guide](https://www.opm.gov/policy-data-oversight/assessment-and-selection/structured-interviews/) for consistency and the [Harvard career center resume guide](https://careerservices.fas.harvard.edu/resources/create-a-strong-resume/) for concrete actions and evidence. The numerical scoring rules are SmartHire design choices.

## Operations

- Store the SQLite volume and backups on access-controlled, encrypted storage. Set `SH_RESUME_RETENTION_DAYS` to expire both private files and submitted resumes after your chosen interval. The worker uses the upload date of each copy. Ranking summaries remain available until the applicant withdraws their application or the operator removes the relevant records. Apply the same retention policy to backups.
- Create a consistent backup with `docker compose exec web flask --app wsgi backup /data/smarthire-backup.sqlite3`, then copy it to protected storage using `docker compose cp web:/data/smarthire-backup.sqlite3 ./smarthire-backup.sqlite3`. To restore, stop web and worker, replace the database with the backup, remove stale SQLite WAL and SHM sidecars from the old database, then restart both services.
- To reset an account password, run `docker compose exec web flask --app wsgi set-password name@example.com`. This invalidates existing sessions.
- Candidate lists export as CSV or as downloadable PDF. Both formats use the current filters and candidate ranking. Keep downloaded reports within the organization’s data retention policy.

## Expanded project walkthrough

### Applicant

1. In **My resume**, drop a fictional text-based PDF or DOCX into the upload area. Preview the text to check the reading order. Select a role, then review. In a signed-in account replace the file with an edited version to compare the last completed rating with the new one. Use the same target for a meaningful comparison.
2. Choose **Edit in resume builder** after a review to import the extracted details. You can also start with a blank form. Check all data and any suggested action verbs. Complete bracketed prompts with verified results. Create the drafts again after editing and download the resume or cover letter. The builder uses an English layout and three PDF styles. It uses local semantic relevance, wording rules and templates. Drafts stay in page memory. Upload a finished PDF separately if you want it saved.
3. **Career plan** checks text readability, contact information, headings, reading order, examples, results and supplied keywords. This is an estimate. It does not replicate any third-party applicant tracking system. Recommendations count explicit skill coverage for up to 150 open roles using the entered skills and optionally the saved document. Select **Plan** to create a 30, 60 and 90-day learning plan around any gaps. Bookmark an opening with **Save** and report suspicious postings to the administrator.
4. In **Mock interview**, select a job, specify a role or start from the questions in a resume review. Submit three core responses and one follow-up. The practice score averages semantic relevance and English-language checklists for structure, reasoning and specificity. Download the report before leaving the page. Dictation is optional, requires browser support and microphone permission, and may use the browser vendor’s service. SmartHire receives the submitted text. It does not store the recording, share answers with recruiters or use them for hiring.
5. Check the bell and **My applications → Application details** for dated events, interview links, a downloadable calendar entry and any offer. Signed-in workspaces poll while visible. Email delivery requires SMTP. The theme and Urdu controls change presentation. Urdu support covers core navigation, common labels and selected help text. Generated guidance, exports, employer content and some forms remain in English.

### Recruiter

- **Post a job → Draft description & skills** uses the local sentence model to find a related role template. Edit the suggestion before publishing. The company name, logo, website and location come from **Settings**. A change to the company identity resets verification.
- **Compare resumes** accepts up to 20 documents per batch, uploaded one at a time. It shows side-by-side evidence from applications and the recruiter's uploaded files. Bulk processing stores file labels, coverage and prompts. The original bulk files are discarded. Obtain permission before processing these documents.
- In **Settings**, enable blind screening to hide names, contact information, submitted files, free text and private notes from the owner's review interface. Role criteria, skills and dates remain visible. The owner can switch it off. This is a reversible review aid. It cannot guarantee anonymity.
- **Hiring team** grants another registered recruiter access to de-identified skill lists for all the owner's applications. The reviewer can send feedback. The job owner keeps decisions, file access and scheduling rights. Revoke access from this screen.
- **Interviews → Schedule & notes** lets the owner add private notes at any stage. Shortlist first to set a future meeting time and HTTPS link. Dates are stored in UTC. Calendar entries default to 30 minutes. The owner can reschedule, cancel, mark completion, record the decision stage and issue an approved text offer. An offer is a communication to the applicant. No electronic signature or acceptance workflow is included. Changing status away from Shortlisted removes active meeting and offer details. The dated event history remains.
- Applicants and recruiters can request help or delete their account from **Settings**. Deletion requires a password, explicit confirmation and an authenticator code if enabled. Deleting a recruiter removes their postings and related live submissions. Downloads, email, backups and administrative change records may remain.

### Administrator

Create a separate administrator as described above. The administrative demo is fictional and isolated. Use **Accounts** to suspend or restore access, verify a company after independent checks, and grant Free or Premium access. Suspension revokes sessions and hides openings. **Job moderation** flags common scam phrases for manual inspection. The administrator can block and restore listings. **Complaints** supports private replies. **Activity log** shows recent recorded changes. **Administration** shows feature usage, estimated costs and external provider attempt limits.

| Monthly feature allowance | Free | Premium |
| --- | ---: | ---: |
| Applicant private reviews | 10 | 100 |
| Applicant mock answers | 30 | 300 |
| Recruiter bulk files | 10 | 500 |
| Writing drafts per account | 20 | 200 |

Allowances are configurable in `features.py`. They reset on the first day of each UTC month. An unchanged cached review does not consume another credit. These are sample plan defaults. Publication, applications and normal recruiter decisions remain available on either plan.

## Integration and release checklist

- **Identity**. Configure SMTP and `SH_PUBLIC_URL` to enable email verification links and one-time codes. Users can enroll an authenticator app under Settings. Store `SH_SECRET_KEY` securely and consistently across restarts. It also protects authenticator enrollment secrets. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` and register `https://your-host/auth/google/callback` in Google Cloud. Users must first have a verified SmartHire account. First linking accepts verified Gmail or managed Workspace identities. The provider never sets the SmartHire role.
- **Billing**. Manual grants work without payment credentials. For Stripe Checkout, configure the four Stripe variables in `.env.example`, a public HTTPS URL, recurring prices, and the Stripe customer portal. Use `/api/billing/webhook` with the events `customer.subscription.created`, `customer.subscription.updated` and `customer.subscription.deleted`. Test checkout, cancellation, renewals and payment failures in Stripe test mode. No payment credentials or mandatory prices are bundled.
- **Files**. AES-256-GCM protects newly stored resume files when `SH_FILE_KEY` is configured. Legacy plaintext files remain readable. Profile fields, extracted text, file names, notes, offers and analytics need encrypted disks, database access controls and protected backups. Configure an isolated ClamAV daemon with `SH_CLAMD_HOST` to scan uploads. Scanner outages then block uploads. Without it, the app only performs structural checks, active-content checks and a test signature check. Restrict upload size at the reverse proxy and keep Poppler and the antivirus definitions current.
- **Backups**. With `SH_BACKUP_DIR` configured, the worker makes one snapshot per UTC day. Place it on protected storage, monitor logs and disk usage, copy off-site, test restores and enforce a retention schedule. PostgreSQL uses a custom-format dump. Restore it to an empty database with `pg_restore --no-owner -d smarthire_restore backup.dump`. Retain both cryptographic keys separately. A database dump alone cannot decrypt files.
- **Testing**. Run `python -m unittest discover -s tests -v` and `python benchmarks.py`. To exercise the new workflows against PostgreSQL, set `SH_INTEGRATION_DATABASE` to a dedicated empty test database and run `python -m unittest discover -s tests -p test_suite.py -v`. Tests create accounts and change settings in that database. Never point the tests at production. Provider and billing tests use mock responses, including signed webhook fixtures.
- **Evaluation**. The benchmark uses 12 synthetic excerpts and a name swap per excerpt, with explicit expected skills. It reports precision, recall, disagreements and median warm processing time for the bundled PDF. These cases are regression fixtures used during development. They do not establish accuracy on real resumes, fairness across groups or predictive validity. Before commercial use, evaluate representative, independently labeled examples and review false matches, missing skills, accessibility and subgroup differences with qualified reviewers.
- **Launch**. Disable demonstrations and source downloads, enable HTTPS, set trusted hosts, review proxy configuration and rate limits, set a retention schedule, and replace the in-app policy summary with organization-specific privacy and service terms. Complete external service tests, security review, backup recovery drills and applicable hiring and data protection reviews. Use human decisions and provide a way to contest errors. A local preview is intended for project evaluation.

