// Private data is fetched only on the corresponding role page. No browser storage.
let aiOffset = 0,
  taskOffset = 0;
const aiTitle = { connector: 'On demand', api: 'API', local: 'Local' };
const aiBadges = {
  chatgpt: 'chat-square-text',
  muse: 'stars',
  mini: 'cpu',
  ollama: 'hdd-network',
  openai: 'braces',
  gemini: 'diamond',
  groq: 'lightning-charge',
  custom: 'sliders',
};
const aiRefresh = () => tool('Refresh', 'ai-refresh', 'arrow-clockwise');
const aiShell = () =>
  '<div id="ai-panel" data-workbench class="sh-stack ai-panel" aria-live="polite"><p>Loading your workspace…</p></div>';
suitePages.integrations = () =>
  intro('AI integrations', 'Settings / AI integrations', aiRefresh()) + aiShell();
suitePages['ai-work'] = () =>
  intro(
    'AI workspace',
    role === 'recruiter'
      ? 'Review evidence, manage tasks and prepare interviews.'
      : 'Review your feedback and prepare for interviews in private.',
    aiRefresh(),
  ) + aiShell();

function integrationCard(item, data) {
  const isMcp = item.mode === 'connector',
    k = item.id;
  const controls = demo
    ? ''
    : actionRow(
        tool(
          item.enabled ? 'Disable' : 'Enable',
          'ai-toggle',
          item.enabled ? 'toggle-on' : 'toggle-off',
          'btn secondary',
          (item.enabled ? 'disable' : 'enable') + '/' + k,
        ),
        item.enabled ? tool('Test connection', 'ai-test', 'activity', 'btn secondary', k) : '',
        item.enabled || item.last ? tool('Disconnect', 'ai-disconnect', '', 'text-button', k) : '',
      );
  const endpoint = isMcp
    ? data.endpoint
      ? `<div class="ai-endpoint"><code>${e(data.endpoint)}</code>${tool('Copy URL', 'ai-copy', 'copy', 'text-button', data.endpoint)}</div>`
      : '<p>Set your public HTTPS address to generate the MCP URL.</p>'
    : '';
  const guide = `<details><summary>Configuration guide &amp; logs</summary>
    <div class="ai-guide"><strong>Authentication</strong><code>${e(item.auth)}</code><p>${e(item.instructions)}</p>
    ${k === 'chatgpt' ? '<a class="text-button" href="https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt" target="_blank" rel="noopener noreferrer">Open ChatGPT setup guide ↗</a>' : ''}
    ${k === 'muse' ? '<a class="text-button" href="https://platform.muse.ai/docs" target="_blank" rel="noopener noreferrer">Muse review requirements ↗</a>' : ''}
    <strong>Available features</strong><p>${isMcp ? 'Profile and resume reads, feedback, analysis drafts, interview preparation and queued reviews. You start each session in the connected app.' : 'Private resume coaching, application reviews and recruiter interview questions.'}</p>
    ${
      demo
        ? ''
        : `<strong>Last verified</strong><p>${item.last ? dateLabel(item.last, true) : 'No successful connection yet'}</p>
    <strong>Recent errors</strong>${item.errors.map((x) => `<p>${dateLabel(x.created, true)} · ${e(x.event)}</p>`).join('') || '<p>No errors logged.</p>'}`
    }</div>
    </details>`;
  const summary = {
    chatgpt: 'Start reviews in ChatGPT Business and save the results here.',
    muse: 'Available for a verified Meta Muse client after platform review.',
    mini: 'Find relevant examples on this server with the included model.',
    ollama: 'Generate guidance with a model on your own infrastructure.',
    openai: 'Use a separately billed OpenAI API project for automatic reviews.',
    gemini: 'Generate structured guidance with a configured Gemini model.',
    groq: 'Process selected excerpts with a configured Groq model.',
    custom: 'Use a trusted OpenAI-compatible chat endpoint.',
  };
  return `<section class="panel sh-card ai-card"><div class="ai-card-top">
    <span class="ai-mark">${icon(aiBadges[k])}</span><div><small>${aiTitle[item.mode]}${isMcp ? ' · MCP' : ''}</small><h3>${e(item.title)}</h3></div>
    <span class="ai-pill ${item.status === 'Connected' ? 'verified' : ''}">${e(demo ? 'Guide only' : item.status)}</span></div>
    <div><p>${summary[k]}</p>${endpoint}</div>${controls}${guide}</section>`;
}

function connectorSetup(data) {
  const chat = data.items.find((x) => x.id === 'chatgpt');
  const linked = !demo && chat.status === 'Connected';
  const ready = !demo && chat.enabled && chat.configured && data.endpoint;
  const copy = ready ? tool('Copy MCP URL', 'ai-copy', 'copy', 'btn primary', data.endpoint) : '';
  const note = demo
    ? 'This private preview cannot receive ChatGPT requests. For a trial, check your included GitHub usage before creating a Codespace. Use only fictional data. In its terminal, run python pilot.py info for setup instructions.'
    : linked
      ? 'An authorized SmartHire tool call succeeded. Each user signs in separately.'
      : ready
        ? 'Copy this endpoint and add SmartHire to your ChatGPT Business workspace.'
        : chat.configured
          ? 'Enable the ChatGPT Business connector below to start linking accounts.'
          : 'Configure a public HTTPS address, encrypted storage and secure cookies, and turn off demo mode.';
  return `<section class="panel sh-card ai-connect">
    <div class="ai-card-top"><span class="ai-mark">${icon('plug')}</span>
    <div><small>ChatGPT Business</small><h2>Connect SmartHire</h2></div>
    <span class="ai-pill ${linked ? 'verified' : ''}">${demo ? 'Setup guide' : e(chat.status)}</span></div>
    <p>${e(note)}</p>
    ${ready ? `<div class="ai-endpoint"><code>${e(data.endpoint)}</code>${copy}</div>` : ''}
    <ol class="ai-steps">
      <li><strong>Add a custom MCP server</strong><p>As a Business owner or admin, open Plugins in ChatGPT and select +. Name the server SmartHire.</p></li>
      <li><strong>Choose OAuth</strong><p>Paste the MCP URL. Use dynamic client registration and create the plugin. Review the tools before sharing.</p></li>
      <li><strong>Verify a read</strong><p>Link a recruiter or applicant account and request a read in ChatGPT. Then test the connection here.</p></li>
    </ol>
    ${actionRow(
      demo
        ? '<a class="btn primary" target="_blank" rel="noopener noreferrer" href="https://codespaces.new/Shoaib-Ali-992/SmartHire">Open GitHub Codespaces ↗</a>'
        : '',
      `<a class="btn secondary" href="https://chatgpt.com/plugins" target="_blank" rel="noopener noreferrer">Open ChatGPT Plugins ${icon('box-arrow-up-right')}</a>`,
      ready ? tool('Test connection', 'ai-test', 'activity', 'btn secondary', 'chatgpt') : '',
      `<a class="text-button" href="https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt" target="_blank" rel="noopener noreferrer">Official instructions ↗</a>`,
    )}
    <small>Connector use starts in ChatGPT. It does not require an OpenAI model API key.</small>
  </section>`;
}

function integrationPage(data) {
  const routes = Object.entries(data.features)
    .map(([name, title]) => {
      const selections = [
        ['rules', 'Local · Basic checks'],
        ...data.items
          .filter((p) => (p.enabled && p.configured) || p.id === data.routes[name])
          .map((p) => [p.id, aiTitle[p.mode] + ' · ' + p.title]),
      ];
      return selectBox(e(title), name, selections, data.routes[name]);
    })
    .join('');
  const apiEnabled = data.items.some((x) => x.mode === 'api' && x.enabled);
  const setup = `<div class="ai-routes">${routes}</div>
    ${check('queue', 'Add each new job application to Pending AI tasks', data.queue)}
    ${apiEnabled ? check('allowCosts', 'I authorize external processing and usage charges for selected API features.', false) : ''}`;
  const routing = demo
    ? `<fieldset disabled>${setup}</fieldset><p>This guide shows setup options only. Sign in as an administrator to configure your own deployment.</p>`
    : shForm('ai-routing', setup, 'Save preferences');
  return (
    `<div class="provider-link"><strong>Workspace settings · All users</strong>${demo?'':'<a class="text-button" href="#api-key">My personal API key</a>'}</div>` +
    workspaceControls(data) +
    card(
      'Processing preferences',
      routing + (!demo && data.items.some(x => x.id === 'chatgpt' && x.enabled && x.configured)
        ? tool('Select ChatGPT for all reviews', 'chat-routes', 'chat-square-text') : ''),
      'ChatGPT reviews start in your linked chat. SmartHire checks readable text and skills immediately. API routes require a separate account and can incur charges.',
    ) +
    `<section><div class="ai-group"><h2>Enabled services</h2><span>Workspace</span></div>
      <div class="ai-grid">${data.items.filter(x => x.enabled).map(x => integrationCard(x,data)).join('') ||
        '<p>No services enabled. Basic checks are available.</p>'}</div></section>
    <details class="panel workspace-fold"><summary>ChatGPT Business setup</summary>${connectorSetup(data)}</details>
    <details class="panel workspace-fold"><summary>Available services (${data.items.filter(x=>!x.enabled).length})</summary>
      <div class="ai-grid">${data.items.filter(x=>!x.enabled).map(x=>integrationCard(x,data)).join('')}</div>
    </details>`
  );
}

function sessionPrompt() {
  return role === 'applicant'
    ? 'Use SmartHire to read my private resume. Show my strengths, skills that need better evidence, and five practice questions. Save the feedback and interview preparation as private drafts. Do not invent experience.'
    : 'Use SmartHire to list pending tasks for jobs I own. Claim one task at a time. Review the submitted resume against the job requirements. Summarize relevant experience, separate evidenced skills from skills to verify, suggest improvements, and prepare ten job-related interview questions. Save each task result and mark it completed. If a draft exists, finish it without regenerating. Never make a hiring decision.';
}

function aiInstructions(connectors) {
  return card(
    'Start a connector review',
    `<p>${e(sessionPrompt())}</p>` +
      actionRow(
        tool('Copy prompt', 'ai-copy', 'copy', 'btn secondary', sessionPrompt()),
        connectors.includes('chatgpt')
          ? '<a href="https://chatgpt.com/" target="_blank" rel="noopener noreferrer" class="text-button">Open ChatGPT ↗</a>'
          : '',
      ),
    connectors.length
      ? 'Choose SmartHire in your linked app, then send this prompt. Check what you share before approving any action.'
      : 'A workspace administrator must enable a connector first. You can still use the local resume tools.',
  );
}

const aiPager = (name, offset, more) =>
  actionRow(
    offset ? tool('Previous', 'ai-page', 'chevron-left', 'text-button', name + '/' + (offset - 10)) : '',
    more ? tool('Next', 'ai-page', 'chevron-right', 'text-button', name + '/' + (offset + 10)) : '',
  );
function aiRecord(r, data) {
  const c = getCandidate(r.application_id);
  const title = r.application_id
    ? data.blind
      ? 'Application ' + r.application_id.slice(0, 8)
      : c?.name || 'Application ' + r.application_id.slice(0, 8)
    : 'Private resume';
  const fields = Object.entries(feedbackView.fields(r.fields))
    .map(
      ([field, v]) =>
        `<div><h3>${e((field[0].toUpperCase() + field.slice(1)).replaceAll('_', ' '))}</h3>${
          Array.isArray(v)
            ? feedbackView.formattedList(v,field==='interview_questions')
            : `<div data-field="${e(field)}">${feedbackView.render(v)}</div>`
        }</div>`,
    )
    .join('');
  const actions = data.blind
    ? '<p>Only structured skills are visible in blind screening.</p>'
    : actionRow(
        r.review_status === 'Reviewed'
          ? ''
          : tool('Mark reviewed', 'ai-review', 'check2', 'btn secondary', r.id),
        r.review_status === 'Needs revision'
          ? ''
          : tool('Needs revision', 'ai-flag', 'flag', 'text-button', r.id),
        r.fields.draft ? tool('Copy draft', 'ai-draft', 'copy', 'text-button', r.id) : '',
        r.application_id && c
          ? button('View application', 'candidate', 'file-earmark-text', 'secondary', r.application_id)
          : '',
      );
  return `<details class="sh-record ai-record" data-result="${e(r.id)}">
    <summary><span>${e(r.category)} · ${e(title)}</span> <span class="ai-pill ${r.review_status === 'Reviewed' ? 'verified' : ''}">${e(r.review_status)}</span></summary>
    <div><p>${e(r.title || 'General review')} · ${e(data.providers[r.provider] || 'Local rules')} · ${dateLabel(r.generated, true)}</p>
    <small>Version ${e(String(r.resume_version).slice(0, 8))}${r.reviewed_at ? ' · Updated ' + dateLabel(r.reviewed_at, true) : ''}</small></div>
    <div class="sh-stack"><div class="ai-fields">${fields}</div>${data.blind?'':actionRow(feedbackActions())}${actions}</div></details>`;
}

function aiWorkPage(d) {
  const rec = role === 'recruiter';
  const results = card(
    'Saved reviews',
    d.results.map((r) => aiRecord(r, d)).join('') +
      (d.results.length
        ? ''
        : empty(
            'No reviews yet',
            rec
              ? 'Review an application or request a draft from a linked app.'
              : 'Upload a private resume and run your first review.',
            'file-earmark-text',
          )) +
      aiPager('results', aiOffset, d.more),
    rec
      ? 'Check each claim against the original. Only a recruiter can change an application status.'
      : 'These drafts are private. They never replace an upload or change an application.',
  );
  const provider = (id) => e(d.providers[id] || 'Local rules');
  const settings = card(
    'Processing',
    Object.entries(d.routes)
      .map(([label, id]) => line(e(label), `<strong>${provider(id)}</strong>`))
      .join('') + (rec ? line('Queue new applications', d.queue ? 'On' : 'Off') : ''),
  );
  const links = card(
    'Linked accounts',
    d.grants
      .map((g) =>
        line(
          `<strong>${provider(g.provider)}</strong><p>${g.scopes.includes('smart.write') ? 'Read and save' : 'Read only'} · ${dateLabel(g.created)}</p>`,
          tool('Revoke', 'ai-revoke', '', 'text-button', g.id),
        ),
      )
      .join('') || '<p>No linked accounts.</p>',
  );
  const candidates = state.candidates.filter((c) => c.canDownload !== false);
  const queue = rec
    ? card(
        'Pending AI tasks',
        (candidates.length
          ? shForm(
              'ai-enqueue',
              selectBox(
                'Add an existing application',
                'id',
                candidates.map((c) => [
                  c.id,
                  (d.blind ? 'Application ' + c.id.slice(0, 8) : c.name) +
                    ' · ' +
                    (getJob(c.jobId)?.title || c.title || c.id.slice(0, 8)),
                ]),
                '',
              ),
              'Add to queue',
            )
          : '') +
          (d.tasks
            .map((t) =>
              line(
                `<strong>${e(t.title)}</strong><p>${e(t.application_id.slice(0, 8))} · ${dateLabel(t.created)}${t.issue ? ' · ' + e(t.issue.replaceAll('_', ' ')) : ''}</p>`,
                `<span class="ai-pill">${e(t.status)}</span>${t.status === 'Failed' ? tool('Retry', 'ai-retry', 'arrow-clockwise', 'text-button', t.id) : ''}`,
              ),
            )
            .join('') || '<p>No queued applications.</p>') +
          aiPager('tasks', taskOffset, d.moreTasks),
        'Each version enters the queue once. Start a review in your connected app. Refresh here to see updates.',
      )
    : '';
  return providerLink(d.personal) + split(results + queue, settings + links + aiInstructions(d.connectors));
}

async function loadAiPanel() {
  const node = $sh('#ai-panel');
  if (!node) return;
  try {
    if (!demo && currentPage()[0] === 'api-key') {
      const config = await api('/personal-ai');
      if (node.isConnected) {
        node.innerHTML = personalSettings(config, true);
        showKeyStatus(config);
      }
      return;
    }
    if (demo && role !== 'admin') {
      node.innerHTML =
        aiInstructions([]) +
        card(
          'Private workspace',
          '<p>Sign in with your own account to manage linked apps and review saved drafts. Connector access is disabled in this demo.</p>',
        );
      return;
    }
    const data = await api(
      role === 'admin'
        ? demo
          ? '/demo/integrations'
          : '/integrations'
        : `/ai-work?offset=${aiOffset}&tasks=${taskOffset}`,
    );
    if (node.isConnected) {
      node.innerHTML = role === 'admin' ? integrationPage(data) : aiWorkPage(data);
      if (data.personal) showKeyStatus(data.personal);
    }
  } catch (err) {
    node.innerHTML = card('Could not load this page', `<p>${e(err.message)}</p>` + aiRefresh());
  }
}
async function aiChange(path, data) {
  const out = await post('/' + path, data);
  await loadAiPanel();
  notify(out.message || 'Workspace updated.');
}
toolHandlers['ai-refresh'] = () => loadAiPanel();
toolHandlers['ai-copy'] = async (value) => {
  await navigator.clipboard.writeText(value);
  notify('Copied to clipboard.');
};
toolHandlers['ai-toggle'] = (key) => {
  const [action, provider] = key.split('/');
  if (
    action === 'disable' &&
    !confirm('Disable this integration, revoke access and return matching features to local processing?')
  )
    return;
  return aiChange('integrations', { action, provider });
};
toolHandlers['ai-test'] = (provider) => aiChange('integrations', { action: 'test', provider });
toolHandlers['ai-disconnect'] = (provider) =>
  confirm(
    'Disconnect this provider and remove linked grants? Reconnecting may require registration again.',
  ) && aiChange('integrations', { action: 'disconnect', provider });
formHandlers['ai-routing'] = (d) =>
  aiChange('integrations', {
    action: 'routing',
    routes: { application: d.application, private: d.private, interview: d.interview },
    queue: !!d.queue,
    allowCosts: !!d.allowCosts,
  });
formHandlers['ai-enqueue'] = (d) => {
  taskOffset = 0;
  return aiChange('ai-work', { action: 'enqueue', id: d.id });
};
for (const action of ['review', 'flag', 'retry', 'revoke']) {
  toolHandlers['ai-' + action] = (id) => {
    if (action === 'revoke' && !confirm('Revoke this connection and release its pending claims?')) return;
    return aiChange('ai-work', { action, id });
  };
}
toolHandlers['ai-page'] = (key) => {
  const [name, num] = key.split('/');
  if (name === 'results') aiOffset = Number(num);
  else taskOffset = Number(num);
  return loadAiPanel();
};
toolHandlers['ai-draft'] = (_, btn) =>
  toolHandlers['ai-copy'](feedbackView.text(btn.closest('details').querySelector('[data-field=draft]')));
