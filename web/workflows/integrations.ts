// Private data is fetched only on the corresponding role page. No browser storage.
let aiOffset=0;
const aiRefresh = () => tool('Refresh', 'ai-refresh', 'arrow-clockwise');
const aiShell = () =>
  '<div id="ai-panel" data-workbench class="sh-stack ai-panel" aria-live="polite"><p>Loading your workspace…</p></div>';
suitePages.integrations = () =>
  intro('AI integrations', 'Settings / AI integrations', aiRefresh()) + aiShell();
suitePages['ai-work'] = () =>
  intro(
    'AI workspace',
    role === 'recruiter'
      ? 'Review evidence and prepare interviews.'
      : 'Review your feedback and prepare for interviews in private.',
    aiRefresh(),
  ) + aiShell();

function integrationPage(data) {
  return workspaceControls(data)+providerLink(data.personal);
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
  const fields = r.fields.hiring ? hiringReport(r.fields.hiring) : Object.entries(feedbackView.fields(r.fields))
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
    <div><p>${e(r.title || 'General review')} · ${e(data.personal?.options?.[r.provider] || r.provider)} · ${dateLabel(r.generated, true)}</p>
    <small>Version ${e(String(r.resume_version).slice(0, 8))}${r.reviewed_at ? ' · Updated ' + dateLabel(r.reviewed_at, true) : ''}</small></div>
    <div class="sh-stack"><div class="ai-fields">${fields}</div>${data.blind?'':actionRow(feedbackActions())}${actions}</div></details>`;
}

function aiWorkPage(data) {
  return providerLink(data.personal)+card('Saved reviews',
    (data.blind ? '<p>Review details are hidden during blind screening.</p>' : '')+
    (data.results.map(r=>aiRecord(r,data)).join('') ||
      (role==='recruiter' ? '<p>Open a submitted application to review job evidence and prepare questions.</p>' :
       '<p>Start a private API review to see your feedback here.</p><a class="btn secondary" href="#resume">Review resume</a>'))+
    aiPager('results',aiOffset,data.more));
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
    if (demo) {
      node.innerHTML = card('API reviews','<p>Sign in to manage provider settings and view saved reports.</p>');
      return;
    }
    const data=await api(role==='admin'?'/integrations':'/ai-work?offset='+aiOffset);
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
for (const action of ['review','flag']) {
  toolHandlers['ai-'+action]=id=>aiChange('ai-work',{action,id});
}
toolHandlers['ai-page'] = (key) => {
  const [name, num] = key.split('/');
  if (name === 'results') aiOffset = Number(num);
  return loadAiPanel();
};
toolHandlers['ai-draft'] = (_, btn) =>
  toolHandlers['ai-copy'](feedbackView.text(btn.closest('details').querySelector('[data-field=draft]')));
