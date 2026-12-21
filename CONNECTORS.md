# SmartHire with ChatGPT Business

The SmartHire web app and the official Python MCP SDK share an HTTPS origin. The SDK serves stateless Streamable HTTP at **/mcp**. ChatGPT runs the model when a person asks it to use SmartHire. The private data stays in SmartHire until an authorized user invokes a tool or a user authorizes a separate API request. Access through ChatGPT is subject to the workspace's controls and usage limits. No OpenAI model API key is required for the connector.

## Personal API access

This path is independent of MCP and automatic processing. Railway enables it by default. On other hosts set `SH_PERSONAL_AI=1`, configure an HTTPS public origin, secure cookies, a trusted proxy if needed and a persistent file encryption key. Signed-in applicants, recruiters and administrators can configure a personal key. The Test API action uses a fixed sample without applicant data. Administrators can test only and cannot use another account’s credentials or reviews. Never log request bodies or authorization headers.

- OpenAI and xAI use Responses, Gemini uses generateContent and Claude uses Messages. Groq, DeepSeek, Mistral, OpenRouter and Together use Chat Completions. Select a compatible text model. The local dropdown contains suggestions. **Load models** sends only the key to the selected provider for a metadata lookup, replaces suggestions on success and keeps an editable fallback. Selecting a different provider clears the unsaved key and selection. Model availability and charges depend on the account. OpenRouter may route to another provider. No automatic retries or paid fallback. Only fixed service URLs in `personal_ai.py` are accepted.
- One API key is encrypted on the server and bound to the login session, model and provider. Replacing it supersedes the previous key. Signing out or removing the key deletes its live row. Expired logins cannot use it and expired rows are cleaned at sign-in. Encrypted backups can persist. Removing a key does not revoke it at its provider, erase saved feedback or recall a request already sent.
- A confirmed private review sends a filtered text excerpt (up to 24,000 characters), job target, ATS checks, question and the last direct exchange if it used the same provider. Filtering cannot guarantee anonymity. The original file is not sent. Recruiter requests send job criteria and the entered question only. Keep personal details out of questions. Standalone practice sends the edited request and language preference without saving the answer.
- The personal route allows 30 answer attempts per user per hour, independent of operator routing. Provider limits and prices still apply. Use a dedicated restricted key and enforce spending limits with the provider where available. Never use a website password or login cookie. No model is contacted automatically on upload or by the worker for this feature.

## Railway Free pilot

Use an eligible Free workspace or a no-charge trial only. The [Railway Free plan](https://docs.railway.com/pricing/free-trial) has resource credits, a storage limit and idle sleep. Services can stop after credits expire. Trial accounts may need to switch to Free at the end of the trial. Use fictional data and a single app replica. The free setup is for testing and project demonstrations.

1. Create a service with an attached GitHub repository or upload a reviewed release through the Railway CLI as described below. Use the production environment of a dedicated test project. Keep automatic deploys off if you want to review source revisions before they go live.
2. Attach a persistent volume at `/data` and generate one Railway HTTPS domain for the web service. Set `PORT=3000` and choose that target port. The service reads `RAILWAY_PUBLIC_DOMAIN` and `RAILWAY_VOLUME_MOUNT_PATH` automatically.
3. Set independent, randomly generated values for `SH_SECRET_KEY`, `SH_FILE_KEY`, and `SH_SETUP_CODE`. Generate each using 32 random bytes encoded as URL-safe Base64 without padding (43 characters). Set private values in Railway only. Keep the signing and file keys stable and backed up separately from the database. The operator code becomes unusable after setup on this database. Keep all three variables present on restarts. An existing legacy invitation is optional.
4. For a root-owned Railway volume set `RAILWAY_RUN_UID=0` with the supplied startup command. The launcher grants access to its own data subdirectory, drops privileges to UID 10001 and only then starts the web service and worker. It refuses a missing volume, unsupported origin or invalid keys. It disables MiniLM and operator-funded model requests. Personal keys are available for explicit requests. Set `SH_PERSONAL_AI=0` to disable this feature.
5. After the service is healthy, open `/setup` over HTTPS. Enter the private operator code and set a unique administrator password. Leave the ChatGPT checkbox selected. Enable two-factor authentication and test the public origin with `check_connector.py`. Link an applicant or recruiter using [Link to ChatGPT](#link-to-chatgpt). The connector requires a successful authenticated call for live status.
6. File expiry is seven days, processed by the worker when running. A sleeping service pauses work. Monitor disk usage as the database contains uploads and activity history. Set up separate backups, monitoring, retention, security review and adequate capacity before any commercial use.

### Upload an existing Railway service from the CLI

If Railway cannot find the repository, you can deploy the same files from a clean, reviewed checkout. The CLI upload is a snapshot. Future GitHub commits need a new upload. No GitHub installation permission is needed for this method. Use the official [Railway CLI](https://docs.railway.com/cli/deploying) and sign into the workspace that owns the existing service.

In the service settings select the root Dockerfile, start command `python railway_start.py`, health check `/healthz` with a 120-second timeout, two retries on failure and one replica. Keep idle sleep enabled for the free pilot. Set these values on the service itself. Railway is retiring the legacy `railway.json` format. Confirm the volume, domain and variables in steps 2 to 4 before deploying.

From the repository root in Bash, set `PROJECT_ID` and `SERVICE_ID` to the existing Railway identifiers. Use a Python 3.12 environment. Inspect the tracked files first. The following command exports the checked-in runtime files into a new folder outside the working tree and verifies the two model assets before upload.

```bash
(
  set -euo pipefail
  : "${PROJECT_ID:?Set the existing project ID}"
  : "${SERVICE_ID:?Set the existing service ID}"
  railway status --project "$PROJECT_ID" --environment production
  release=$(mktemp -d)
  git archive HEAD -- Dockerfile railway.json requirements.txt '*.py' static model | tar -x -C "$release" --exclude='tests/*'
  cd "$release"
  python prepare_model.py
  railway up --detach --project "$PROJECT_ID" --environment production --service "$SERVICE_ID"
)
```

Check the target service for a successful deployment and open `/healthz`. A new database requires step 5 above. An existing installation keeps its administrator and records on the mounted volume. Do not rotate signing or encryption keys during an update. After setup, run `python check_connector.py https://YOUR-HOST` from a checkout with the project dependencies installed. The check verifies discovery and authentication boundaries. Only an authorized call from ChatGPT confirms a user connection.

## GitHub Codespaces pilot

1. Open [the Codespace creation page](https://codespaces.new/Shoaib-Ali-992/SmartHire). Check the remaining included compute and storage on your personal GitHub account. Do not enable paid overages. Choose the smallest machine and wait for setup. The container installs dependencies, downloads the pinned local model, and starts a separate SQLite database, web server and worker.
2. In your private Codespaces terminal run `python pilot.py setup`. Enter an administrator email and a unique SmartHire password twice. The password stays hidden. This one-time command enables the ChatGPT endpoint and pending queue. It leaves paid APIs off. For web setup instead, run `python pilot.py info` and use the displayed setup link and operator code. This command also displays the separate recruiter invitation. Keep the codes private. If startup was interrupted after installation, run `bash .devcontainer/start.sh`.
3. Keep the port private until you have finished setting up the administrator. For a live ChatGPT test use **Ports → 3000 → Port Visibility → Public** if your GitHub policy permits it. Keep HTTP as the forwarding protocol. GitHub provides the external HTTPS origin. Anyone can reach the sign-in and registration pages while the port is public. Never upload real records.
4. Run `.venv/bin/python check_connector.py https://YOUR-CODESPACE-3000.app.github.dev` using your own origin. The command checks the endpoint through the forwarding service. Follow [Link to ChatGPT](#link-to-chatgpt). If the port serves a GitHub sign-in or interstitial page, the public connection cannot work until the forwarding restriction is resolved.
5. Return the port to private when done. Revoke the test grant. Stop the Codespace to end compute usage and delete it when finished to stop storage usage. The URL works only when that Codespace is running and the port is reachable. Do not commit the instance directory. This development option is separate from Render.

## First deployment with a generated HTTPS address

The included `render.yaml` defines a **fictional-data pilot**. It provisions one free Docker web service with a supervised worker and one free PostgreSQL database, both in Oregon. The database accepts private-network connections only. Public signup stays locked until the operator sets up the first account. Provider requests and their budget default to zero. Before approving, check the workspace, both compute plans and current pricing.

1. Connect the repository to Render as a Blueprint using `main` and `render.yaml`. Use the URL under the web service in Render. The pilot derives its OAuth issuer from `RENDER_EXTERNAL_URL`. When using a custom hostname instead, set `SH_PUBLIC_URL` to the canonical HTTPS origin and start a new connection.
2. In the web service's **Environment** page, reveal `SH_SETUP_CODE` privately. Open **/setup** at the service address. Enter the code, a dedicated administrator email and a new password. Leave the connector checkbox selected to enable ChatGPT, on-demand routing and the pending queue. The setup page closes on first use. Remove `SH_SETUP_CODE` in your host's environment after setup. Keep `SH_SECRET_KEY` and `SH_FILE_KEY` stable across deployments and back them up securely.
3. Sign in as the SmartHire administrator. Set up two-factor authentication and open **Settings → AI integrations**. Check the MCP endpoint, then copy the URL. The initial status is **Awaiting verification**.
4. Sign out before linking a personal role. Register a separate recruiter or applicant. Leave the optional referral field empty unless you received a code. Use fictional records for the pilot. Administrator credentials never authorize résumé tools.
5. For a recruiter test, create an open position. In the applicant account, save a private PDF or DOCX and explicitly submit a copy to that position. A private review alone does not create a recruiter task.

Free services can sleep after 15 idle minutes. Open the web service to wake it before connecting. The worker also stops during sleep. Free Render Postgres expires after **30 days** and storage is limited. Do not rely on this setup for permanent data, backups or continuous processing. Free web services restrict SMTP. Verify [current limits](https://render.com/docs/free), usage and billing before upgrading. Automatic deploys are off.

## Link to ChatGPT

1. As a ChatGPT Business owner or administrator, open [Plugins](https://chatgpt.com/plugins) and choose **+ → Add custom MCP server**. Use **SmartHire** as the name.
2. Paste the public HTTPS URL from SmartHire, including `/mcp`. Select **OAuth** and dynamic client registration (DCR) if a registration choice appears. The public OAuth client uses PKCE with S256 and no client secret. Review the permissions and risk notice. Select **Create as a plugin**. A private preview link, loopback URL or demo server cannot be used here.
3. Review the tool descriptions and test privately. When prompted, sign into SmartHire as an applicant or recruiter. Review the email and role on the consent page. You can restrict access to reads. Grant write access only for saving drafts or managing tasks.
4. In a new chat, choose SmartHire and ask “List the jobs I own using SmartHire” as a recruiter or “Read my SmartHire profile” as an applicant. Approve only the intended tools. In SmartHire, run **Test connection**. The connector status requires recent authenticated tool use and a valid access grant. Metadata discovery by itself cannot mark it connected.
5. The Business owner or admin can publish the reviewed plugin to eligible members. Each member links a separate SmartHire account. External job seekers do not receive your Business subscription. Keep local coaching available for people without connector access.
6. Users can revoke individual grants under **AI workspace → Linked accounts**. An administrator can disable the integration and revoke all of its grants. Disconnect also clears registrations, so re-register the plugin on the next connection.

### Ask from the SmartHire screen

1. In **My resume**, upload a PDF or DOCX. Select a role, or enter your own title, skills and optional job description. Leave the question blank for a private checklist. On Railway, MiniLM is disabled. SmartHire checks the extracted text and evidence with rules. A saved older review keeps its original source.
2. In **ChatGPT resume coach**, choose a topic and language. **Prepare ChatGPT review** lets your linked ChatGPT session read the request, checks, target and redacted resume. Adding a question at upload does the same when the form specifies ChatGPT. For a private checklist choose **Quick guide**. For a chat without the connector, choose **Copy without linking**, preview the content and attach your own file there. Standalone replies stay in ChatGPT.
3. Choose **Copy prompt & open ChatGPT**, select the connected app (named **SMART HIRA** in this pilot), paste and send. Approve only the expected actions. The link opens the plain ChatGPT homepage. If clipboard access is blocked, expand **View prompt** to copy manually. The prompt contains a reference, never your resume text or access token.
4. Return to the same review. SmartHire checks for saved results while the page is visible. A saved reply closes the matching request. Select **Practice these questions** to rehearse saved questions or **Download feedback** for a text copy. **Check now** refreshes immediately. A chat answer alone cannot update the site until the connector saves the draft. **Cancel question** removes the pending request. It cannot recall information already shared. **New question** clears the temporary guide. Earlier saved drafts stay in **AI workspace** until the file is replaced, removed or expires.
5. From an application, **Open in Resume coach** makes a private copy of the submitted version against the original requirements. Replacing an existing private file needs confirmation. The submission stays unchanged.

Recruiters open the candidate record for a targeted prompt and saved interview guidance. Only the owner can read this draft. Blind screening hides the free-text panel. Role-specific OAuth, access checks and current document versions apply to all returned drafts. No model can change a hiring decision.

The ChatGPT client still initiates each MCP interaction. A Business subscription cannot supply automatic API calls to website visitors. The private quick guide uses rules on Railway. A shared question waits for the connector without generating a second local answer. The hosted pilot keeps operator-funded routes disabled.

### Recruiter prompt

> Use SmartHire to find my Software Engineer job. List its pending tasks one page at a time. Claim one task, read its submitted job requirements and résumé, and summarize only job-related evidence. Separate relevant skills from skills needing verification. Suggest truthful improvements and prepare ten interview questions. Save the draft with save_task_result and mark the task completed. If a result already exists, complete the task without regenerating it. If the document cannot be read, flag the task as unreadable. Do not decide whom to hire. Stop after three applications and report progress.

### Applicant prompt

> Read my private SmartHire résumé. Identify strengths and gaps in the evidence, suggest improvements without inventing achievements, and prepare five interview questions with a practice plan. Save private feedback, an improved draft and the preparation guide in SmartHire.

Review outputs under **AI workspace**. Mark a draft reviewed or in need of revision. Copying a draft leaves the uploaded file untouched. A human handles all application status changes in the existing recruiter workspace.

## Operator checks

Run from the repository root after installing the dependencies in the README.

```sh
python prepare_model.py
python -m unittest discover -s tests -v
python verify_https.py
python check_connector.py https://your-host.example
```

The HTTPS test needs OpenSSL and a local loopback socket. It uses generated certificates and fictional users, and never contacts a model provider. The public checker needs the actual HTTPS origin. It verifies metadata, TLS, the 401 challenge and tool discovery without credentials. Complete a live read in ChatGPT to verify the account connection.

For your own infrastructure, use the web and worker services in `compose.yml` and optionally `compose.postgres.yml`. The web command must run `asgi:app`. The legacy WSGI entry point is still available to Flask CLI commands. Set `SH_SECRET_KEY`, `SH_FILE_KEY`, `SH_DATABASE`, `SH_RECRUITER_INVITE`, `SH_PUBLIC_URL` and `SH_TRUSTED_HOSTS`. Keep `SH_DEMO_ENABLED=0` and `SH_DEVELOPMENT=0`. Use the CLI to create an admin or generate `SH_SETUP_CODE` with at least 32 random bytes for an empty database. Existing installs use their existing administrator and settings.

Terminate TLS at a trusted proxy. Forward the original Host, replace X-Forwarded-Proto and X-Forwarded-For, and keep the upstream inaccessible from the public internet. Set `SH_BEHIND_PROXY=1` for a single trusted hop. Forward Authorization and allow POSTs to `/mcp`. Disable logging of request bodies, cookies, authorization headers, OAuth codes and query strings. Apply edge request size and rate limits. Allow file uploads up to the app's 5 MB limit plus multipart overhead.

| Public path | Expected behavior |
| --- | --- |
| `/healthz` | App and database respond |
| `/.well-known/oauth-protected-resource/mcp` | Canonical resource and issuer |
| `/.well-known/oauth-authorization-server` | Issuer, scopes, registration, token and authorization endpoints |
| `/oauth/register` | DCR for the exact ChatGPT callback |
| `/oauth/authorize` | First-party sign-in and consent |
| `/oauth/token` and `/oauth/revoke` | Code exchange, rotating refresh and revocation |
| `/mcp` | Discovery without personal records, authenticated tools over HTTP POST |

If registration fails, verify the exact issuer and the callback `https://chatgpt.com/connector_platform_oauth_redirect`. Authorization responses include `iss`. Unexpected callback URLs are rejected. Check DCR settings before changing the server. Do not use wildcard callbacks. For a 401, sign in again and check the resource URL. For 404, check demo mode, public URL, file key and connector enablement. A 405 for an authenticated GET is expected on this POST-only server.

## Processing and cost controls

- **Connector** keeps local evidence checks and adds user-initiated drafts. A pending entry does not start ChatGPT. The queue switch controls new submissions. Recruiters can also enqueue eligible earlier applications.
- **Local** runs bundled MiniLM or rules on the server. To use your own Ollama instance, configure `OLLAMA_URL` and `OLLAMA_MODEL` on both services. Pull an appropriate local model on that host, disable cloud execution, keep the network private and use **Test connection**. Compute, storage and electricity are still required.
- **API** requires `SH_EXTERNAL_AI=1`, server credentials, an enabled provider and cost acknowledgment when saving the chosen routes. Configure `OPENAI_API_KEY` and `OPENAI_MODEL`, `GEMINI_API_KEY` and `GEMINI_MODEL`, `GROQ_API_KEY` and `GROQ_MODEL` or `SH_CUSTOM_URL`, `SH_CUSTOM_API_KEY` and `SH_CUSTOM_MODEL`. The custom endpoint must support HTTPS OpenAI-style model lookup and JSON chat completions. The administrator can set independent routes for private coaching, application analysis and recruiter interview questions. `SH_AI_DAILY_LIMIT` is a request count per provider, subject to administrator overrides. Use the provider's own budget controls as well. An API failure preserves local results. No automatic switch to another paid provider is configured.
- **Meta Muse** is gated. First confirm which provider owns the subscription and whether the deployment, region and hiring use case are eligible. Apply through the [Muse Connector Platform](https://platform.muse.ai/docs). Only use client metadata, redirect and JWKS addresses supplied for a verified review or approved deployment. Configure `SH_MUSE_CLIENT_ID`, `SH_MUSE_REDIRECT`, `SH_MUSE_JWKS` and `SH_MUSE_REVIEW=1`. Enable Muse in Settings. The signed-in Poppy bridge offers `/.well-known/poppy.json` and authenticated MCP tools. The client must use a signed assertion, PKCE and the MCP resource. Local fixture testing does not establish Muse approval or the ability to spend a personal token balance.

## Security and data lifecycle

- Permissions are derived from the SmartHire grant and current account, with ownership checked on each call. Team sharing does not grant connector access to files. Blind screening suppresses free text for recruiter résumé reads. The anonymous catalog describes the tools but contains no candidate data.
- Access tokens expire in 15 minutes. Refresh grants last up to 30 days and rotate. Password changes, suspension, revocation and deactivation invalidate access. Keep the hosting secrets private. Never paste passwords, setup codes, session cookies or API keys into a chat.
- Input and result fields are bounded. Résumé text is untrusted evidence. Detected contacts and obvious prompt directives are filtered, but filtering is imperfect. Review the evidence and tool permissions before sharing. Do not infer sensitive traits, treat gaps as proof of missing ability, or automate hiring decisions.
- `ai_results` stores owner, applicant, optional job, versioned résumé reference, provider, mode, category, encrypted structured payload, generation time and review history fields. Fields include summaries, skills, verification gaps, suggestions and interview prompts. `ai_tasks` uses one row per submission version. A claim expires in 15 minutes. Failed work can be retried. A saved result is protected against duplicate writes. Reads use bounded cursor pages. Actor and action audits exclude document text and token values.
- Replacing a private file removes the old drafts and retains version metadata. Withdrawal removes the submission's queue and results. The worker expires original files and linked AI drafts after 7 days in Codespaces or 14 days on Render when running. Legacy analysis and event records can remain. Deletion cannot recall copies already shared with a third party.
- Back up the existing database and encryption key before migration. Startup adds tables and a default submission version. Test restoration, concurrency and access isolation on a staging copy. For rollback, restore the previous code and matching database snapshot together. Review retention, lawful basis for sharing, secure backups, monitoring, incident response, accessibility and model bias with qualified reviewers before commercial deployment.

## Official references

[ChatGPT custom MCP setup](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) · [OAuth for ChatGPT](https://developers.openai.com/plugins/build/auth) · [MCP authorization](https://modelcontextprotocol.io/specification/latest/basic/authorization) · [Poppy protocol](https://personalagentprotocol.org/docs/1.0/spec.md) · [Ollama](https://docs.ollama.com/api/chat) · [Render Blueprints](https://render.com/docs/blueprint-spec)

