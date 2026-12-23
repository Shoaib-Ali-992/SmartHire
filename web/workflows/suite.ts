// All persisted actions are authorized again by the server. Demonstrations use isolated tab data.
const $sh = (selector, root = document) => root.querySelector(selector);
const e = (value) => escapeHtml(value ?? '');
const post = (path, body = {}) => api(path, { method: 'POST', body });
const intro = (title, copy, actions = '') => pageHeading(title, copy, actions);
const card = (title, content, subtitle = '') =>
  `<section class="panel sh-card"><div><h2>${title}</h2>${subtitle ? `<p>${subtitle}</p>` : ''}</div>${content}</section>`;
const line = (a, b = '') => `<div class="sh-line"><div>${a}</div>${b}</div>`;
const split = (a, b) =>
  `<div class="sh-split"><div class="sh-stack">${a}</div><div class="sh-stack">${b}</div></div>`;
const actionRow = (...controls) => `<div class="sh-actions">${controls.join('')}</div>`;
const tool = (label, name, symbol = '', style = 'btn secondary', id = '') =>
  `<button type="button" class="${style}" data-tool="${name}" data-key="${e(id)}">${symbol ? icon(symbol) : ''}${e(label)}</button>`;
const field = (label, name, value = '', kind = 'text', attrs = '') =>
  `<label class="field">${e(label)}${kind === 'area' ? `<textarea name="${name}" ${attrs}>${e(value)}</textarea>` : `<input name="${name}" type="${kind}" value="${e(value)}" ${attrs}>`}</label>`;
const selectBox = (label, name, choices, value) =>
  `<label class="field">${label}<select name="${name}" required>${choices.map(([key, title]) => option(key, title, value)).join('')}</select></label>`;
const check = (name, label, checked) =>
  `<label class="sh-check"><input type="checkbox" name="${name}" ${checked ? 'checked' : ''}>${label}</label>`;
const shForm = (name, content, submit, id = '') =>
  `<form class="sh-form" data-sh="${name}" data-key="${e(id)}">${content}<p class="form-error" role="alert" hidden></p><button type="submit" class="btn primary">${submit}</button></form>`;
const box = (title, copy, contents, footer = '') =>
  showDialog(title, copy, '<div class="dialog-main sh-stack">' + contents + '</div>', footer);
const stamp = () => new Date().toISOString();
const saveText = (content, name) =>
  saveReport(new Blob([content], { type: 'text/plain;charset=utf-8' }), name + '.txt');
const pct = (label, value, max = 100) =>
  `<div class="sh-meter">${line(e(label), `<strong>${value} / ${max}</strong>`)}<progress value="${value}" max="${max}"></progress></div>`;
const roleList = () => state.jobs.filter((j) => j.open).map((j) => [j.id, j.title + ' · ' + j.team]);
const toolHandlers = {},
  formHandlers = {};
document.addEventListener('submit', async (event) => {
  const form = event.target;
  if (!form.dataset.sh) return;
  event.preventDefault();
  const submit = $sh('[type=submit]', form);
  if (submit.disabled) return;
  const label = submit.textContent;
  submit.disabled = true;
  submit.textContent = 'Working…';
  formError(form, '');
  const data = new FormData(form);
  try {
    await formHandlers[form.dataset.sh](Object.fromEntries(data), form.dataset.key, form, data);
  } catch (error) {
    formError(form, error.message);
    if (!form.isConnected) notify(error.message);
  } finally {
    submit.disabled = false;
    submit.textContent = label;
  }
});
document.addEventListener('click', async (event) => {
  const btn = event.target.closest('[data-tool]');
  if (!btn) return;
  btn.disabled = true;
  try {
    await toolHandlers[btn.dataset.tool](btn.dataset.key, btn);
  } catch (error) {
    notify(error.message);
  } finally {
    btn.disabled = false;
  }
});
async function changed(message = 'Saved.', close = true) {
  if (demo) save();
  else await refreshWorkspace();
  if (close && dialog.open) dialog.close();
  render();
  notify(message);
}
function demoHub() {
  const profile = {
    plan: 'Free',
    skills: role === 'applicant' ? 'Python, SQL, Flask, Git' : '',
    company: role === 'recruiter' ? 'Northstar Labs' : '',
    location: '',
    about: '',
    blind: false,
  };
  const users = [
    {
      id: 'u1',
      name: 'Alex Rivera',
      email: 'alex@example.test',
      role: 'recruiter',
      company: 'Northstar Labs',
      plan: 'Free',
    },
    { id: 'u2', name: 'Aisha Shah', email: 'aisha@example.test', role: 'applicant', plan: 'Premium' },
  ];
  const admin = {
    users,
    jobs: state.jobs.map((j) => ({ ...j, email: users[0].email })),
    tickets: [
      {
        id: 't1',
        email: users[1].email,
        created: relativeDate(1),
        details: 'Please check the application deadline for the internship.',
      },
    ],
    audit: [{ event: 'Company profile submitted', created: relativeDate(1) }],
    usage: [{ feature: 'Reviews', total: 42 }],
    providers: [],
    applications: state.candidates.length,
    budget: 50,
    unit: 0,
  };
  const companies = Object.fromEntries(
    state.jobs.map((j, i) => [
      j.id,
      {
        company: ['Northstar Labs', 'Forma Studio', 'Lumen Data', 'Sawyer Systems'][i],
        approved: i !== 1,
        about: 'A sample company hiring for ' + j.team + '.',
        location: j.mode,
      },
    ]),
  );
  return {
    profile,
    companies,
    saved: [],
    notes: [],
    events: [],
    team: [],
    bulk: [],
    shared: [],
    tickets: [],
    meetings: {},
    admin: role === 'admin' ? admin : undefined,
    limits:
      role === 'applicant'
        ? { Reviews: [10, 100], 'Writing drafts': [20, 200], 'Practice answers': [30, 300] }
        : { 'Bulk files': [10, 500], 'Writing drafts': [20, 200] },
    usage: {},
  };
}
function preferences() {
  return `<div class="sh-prefs">${tool('', 'theme', document.documentElement.dataset.theme === 'night' ? 'sun' : 'moon-stars', 'icon-button').replace('type="button"', 'aria-label="Change theme" title="Change theme" type="button"')}${tool(urdu ? 'EN' : 'اردو', 'language', '', 'text-button')}</div>`;
}
function otpDialog() {
  box(
    'Two-factor authentication',
    'Use your authenticator app.',
    shForm(
      'otp',
      field(
        'Six-digit code',
        'code',
        '',
        'text',
        'inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" required',
      ),
      'Sign in',
    ),
  );
}
function jobExtras(job, applicant) {
  if (!applicant) return state.hub.blocked?.includes(job.id) ? '<strong>Hidden by administrator</strong>' : '';
  const co = state.hub.companies[job.id],
    saved = state.hub.saved.includes(job.id);
  return `<div class="sh-company">${co ? `<button class="text-button" type="button" data-tool="company" data-key="${e(job.id)}">${co.logo ? `<img alt="" src="${e(co.logo)}">` : ''}${e(co.company)} ${co.approved ? icon('patch-check-fill') : ''}</button>` : ''}
    ${tool(saved ? 'Saved' : 'Save', 'save-job', saved ? 'bookmark-fill' : 'bookmark', 'text-button', job.id)}${tool('Report', 'report-job', 'flag', 'text-button', job.id)}</div>`;
}
function versionComparison(rating, title) {
  const previous = state.hub.previous;
  if (!previous) return '';
  const delta = rating.score - previous.score;
  return `<details class="panel sh-card"><summary>Compare versions · ${previous.score} → ${rating.score} (${delta > 0 ? '+' : ''}${delta})</summary>
    <p>Previous review · ${e(previous.title)} · ${dateLabel(previous.created, true)}. ${title !== previous.title ? 'Different targets may affect the scores.' : ''}</p>
    ${rating.criteria.map((c) => line(e(c.label), `<strong>${previous.criteria.find((i) => i.label === c.label)?.earned ?? '–'} → ${c.earned} / ${c.max}</strong>`)).join('')}</details>`;
}
let lastSeenEvent;
function hasNewEvents() {
  const first = state.hub.events?.[0];
  return first && lastSeenEvent !== first.application_id + first.occurred + first.label;
}
function notifications() {
  const first = state.hub.events[0];
  lastSeenEvent = first.application_id + first.occurred + first.label;
  $sh('[data-action=activity] b')?.remove();
  box(
    'Notifications',
    'Most recent application updates.',
    state.hub.events
      .map((event) =>
        line(
          button(e(event.title), 'candidate', '', 'text-button', event.application_id) +
            '<p>' +
            e(event.label) +
            '</p>',
          `<small>${dateLabel(event.occurred, true)}</small>`,
        ),
      )
      .join(''),
  );
}
Object.assign(toolHandlers, {
  'save-job': async (id) => {
    const saved = state.hub.saved,
      adding = !saved.includes(id);
    if (demo) state.hub.saved = adding ? [...saved, id] : saved.filter((i) => i !== id);
    else await post('/bookmark', { id, save: adding });
    await changed(adding ? 'Job saved.' : 'Bookmark removed.');
  },
  company: (id) => {
    const co = state.hub.companies[id];
    box(
      co.company,
      co.approved ? 'Verified company' : 'Company profile',
      `<p>${e(co.location)}</p><p>${e(co.about)}</p>${co.website ? `<a class="text-button" target="_blank" rel="noopener noreferrer" href="${e(co.website)}">Company website ${icon('arrow-up-right')}</a>` : ''}`,
    );
  },
  'report-job': (id) =>
    box(
      'Report a job',
      getJob(id).title,
      shForm(
        'ticket',
        field('What should we check?', 'details', '', 'area', 'required maxlength="1500"'),
        'Send report',
        id,
      ),
    ),
  'email-code': async () => {
    await post('/verify/code');
    box(
      'Check your email',
      'Your code is valid for ten minutes.',
      shForm(
        'verify',
        field('Verification code', 'code', '', 'text', 'inputmode="numeric" required'),
        'Verify email',
      ),
    );
  },
  legal: () =>
    box(
      'Privacy & terms',
      'How SmartHire handles your information.',
      `<h3>Applicants</h3><p>Your profile and private review stay in your account. Applying shares a copy with the job owner. Authorized team reviewers can see skill matches and gaps. Withdraw an application to remove its live record.</p>
    <h3>Processing</h3><p>SmartHire extracts document text and analyzes job-related evidence. ${sessionInfo.aiEnabled ? 'Selected excerpts may be sent to an external AI provider.' : 'Automatic external analysis is off.'} Optional personal AI uses your own key and sends the data described at confirmation to your provider. Sign out to remove the session key. Voice dictation may use your browser’s speech service. Avoid sensitive information.</p>
    <h3>Hiring decisions</h3><p>Only submit lawful, accurate material you have permission to share. Verify generated content. Recruiters must use job-related evidence, offer accommodations and make decisions themselves. Never charge applicants to apply.</p>
    <h3>Account controls</h3><p>Sessions use cookies. Interface preferences and practice progress may be kept on your device. Account deletion removes live account records. A keyed fingerprint of rewarded addresses remains to prevent repeat referral claims. Previously downloaded files, sent email and backups may remain. Use Settings to contact the administrator.</p>`,
    ),
});
Object.assign(formHandlers, {
  otp: async (data) => {
    sessionInfo = await post('/auth/confirm', data);
    dialog.close();
    sessionChannel?.postMessage('changed');
    await startWorkspace();
  },
  verify: async (data) => {
    await post('/verify/code', data);
    location.replace('/');
  },
  ticket: async (data, id) => {
    if (demo) state.hub.tickets.unshift({ ...data, created: stamp() });
    else await post('/tickets', { ...data, job: id });
    await changed(demo ? 'Saved in this demo.' : 'Report submitted.');
  },
});

let writer = null,
  planned = null;
// Keep only editable text in memory, never keys, consent, or browser storage.
let writerDraft = null;
const unsentQuestions = new Map();
function questionSlot(form) {
  const record = form.closest('[data-report]');
  if (!record) return null;
  return JSON.stringify([record.dataset.report, record.dataset.version, form.dataset.sh==="rc-ask"?"pa-ask":form.dataset.sh]);
}
function rememberEdits(event) {
  const form = event.target.form;
  if (!form || leaving || (event.type === 'change' && !event.isTrusted)) return;
  if (form.dataset.sh === 'writer') {
    if(sessionInfo.apiOnly && !demo)return;
    writerDraft = Object.fromEntries(new FormData(form));
    const hint = document.querySelector('[data-writer-hint]');
    if (hint) hint.innerHTML = '<span>Changes kept in this tab. Create drafts to refresh the preview.</span>';
    return;
  }
  if (!['rc-ask','pa-ask'].includes(form.dataset.sh) ||
      !['question','provider','replyLanguage'].includes(event.target.name)) return;
  const slot = questionSlot(form);
  if (slot) unsentQuestions.set(slot, {
    question: form.elements.question.value,
    replyLanguage: form.elements.replyLanguage?.value,
    provider: form.elements.provider?.value,
  });
}
document.addEventListener('input', rememberEdits);
document.addEventListener('change', rememberEdits);
function restoreQuestions(body) {
  for (const form of body.querySelectorAll('.rc-ask, [data-sh="pa-ask"]')) {
    const slot = questionSlot(form);
    const saved = unsentQuestions.get(slot);
    for (const [name,value] of Object.entries(saved || {})) {
      const field = form.elements[name];
      if (field && (!field.options || [...field.options].some(o => o.value === value))) field.value = value;
    }
    form.elements.provider?.dispatchEvent(new Event('change', { bubbles: true }));
  }
}
function submittedQuestion(form) {
  const slot = questionSlot(form);
  const sent = unsentQuestions.get(slot);
  return () => {
    if (sent === unsentQuestions.get(slot)) unsentQuestions.delete(slot);
  };
}
window.addEventListener('beforeunload', event => {
  if (leaving || (!writerDraft && ![...unsentQuestions.values()].some(q => q.question.trim()))) return;
  event.preventDefault();
  event.returnValue = true;
});
function builderPage() {
  if(sessionInfo.apiOnly && !demo)return studioEditor();
  const profile = state.hub.profile;
  const data = writerDraft || writer?.fields || {
    name: sessionInfo.user?.name,
    contact: sessionInfo.user?.email,
    skills: profile.skills,
    summary: profile.about,
  };
  return (
    intro(
      'Resume builder',
      'Create a single-column resume and a matching cover letter.',
      demo ? tool('Load example', 'writer-example', 'file-earmark-text') : '',
    ) +
    `<div data-workbench>${split(
      card(
        'Your experience',
        shForm(
          'writer',
          `<div class="form-grid">${field('Full name', 'name', data.name, 'text', 'required maxlength="120"')}${field('Email or phone', 'contact', data.contact, 'text', 'required maxlength="220"')}
      ${field('Target role', 'target', data.target, 'text', 'required maxlength="100"')}${field('Company', 'company', data.company, 'text', 'maxlength="100"')}</div>` +
            field('Skills', 'skills', data.skills, 'text', 'required maxlength="1000"') +
            field(
              'Professional summary',
              'summary',
              data.summary,
              'area',
              'maxlength="1000" placeholder="Leave blank for a suggested summary"',
            ) +
            field(
              'Work and projects · one example per line',
              'work',
              data.work,
              'area',
              'required maxlength="4500"',
            ) +
            field('Education', 'education', data.education, 'text', 'maxlength="1000"') +
            field('Why this company?', 'motivation', data.motivation, 'area', 'maxlength="800"') +
            selectBox(
              'PDF style',
              'theme',
              ['Modern', 'Classic', 'Forest'].map((i) => [i, i]),
              data.theme,
            ),
          'Create drafts',
        ) + `<p data-writer-hint role="status"><span>${writerDraft ? 'Changes kept in this tab. Create drafts to refresh the preview.' : 'Drafts stay in this tab until you reload or sign out.'}</span></p>`,
      ),
      `<div id="sh-draft" class="sh-stack">${card('Document preview', empty('Add your experience', 'Review examples, refine your wording and check the facts before exporting.', 'file-earmark-text'))}</div>`,
    )} </div>`
  );
}
function paintWriter() {
  const r = writer.result;
  const target = $sh('#sh-draft');
  if (!target) return;
  target.innerHTML =
    card(
      'Resume',
      `<article class="sh-paper ${e(writer.fields.theme)}">${r.resume.map(([text, level]) => `<p class="sh-${level}">${e(text)}</p>`).join('')}</article>` +
        actionRow(tool('Resume PDF', 'save-pdf', 'download', 'btn primary', 'resume'),
          tool('Resume DOCX','save-docx','file-earmark-text','btn secondary','resume')),
    ) +
    card(
      'Suggested rewrites',
      r.rewrites.map((x, i) => line(e(x), tool('Use draft', 'rewrite', '', 'text-button', i))).join(''),
      'Check each verb and replace bracketed prompts with real results before exporting.',
    ) +
    card(
      'Cover letter',
      `<textarea id="sh-letter" rows="16" aria-label="Cover letter draft">${e(r.cover)}</textarea>` +
        actionRow(tool('Cover letter PDF', 'save-pdf', 'download', 'btn secondary', 'cover'),
          tool('Cover letter DOCX','save-docx','file-earmark-text','btn secondary','cover'),
          !demo && sessionInfo.personalAI ? tool('Write with API','ai-compose','stars','btn secondary','cover'):''),
    );
}
formHandlers.writer = async (fields,_,form) => {
  if(sessionInfo.apiOnly && !demo)return writeStudio(form);
  const pending = writerDraft;
  const before = writer;
  const result = await post('/tools/documents', fields);
  if (leaving || before !== writer) return;
  writer = { fields, result };
  if (writerDraft === pending) writerDraft = null;
  if (!$sh('#sh-draft')) return;
  if (!writerDraft) $sh('[data-writer-hint]').innerHTML = '<span>Preview updated. Export before reloading or signing out.</span>';
  paintWriter();
  $sh('#sh-draft')?.scrollIntoView({ block: 'nearest' });
};
toolHandlers['writer-example'] = () => {
  if (writerDraft && !confirm('Replace your edits with the example?')) return;
  writerDraft = null;
  writer = {
    fields: {
      name: 'Aisha Shah',
      target: 'Python Developer',
      contact: 'aisha@example.test',
      skills: 'Python, Flask, SQL',
      company: 'Northstar Labs',
      work: 'Built a Flask service for a class project serving 60 students.\nResponsible for testing SQL queries',
      education: 'BS Computer Science · 2026',
      motivation: 'Your work on accessible education tools interests me.',
    },
  };
  render();
};
toolHandlers.rewrite = (idx) => {
  const area = $sh('[data-sh=writer] [name=work]');
  const line = writer.result.resume.filter(([text]) => text.startsWith('• '))[idx][0].slice(2);
  area.value = area.value.replace(line, writer.result.rewrites[idx]);
  area.dispatchEvent(new Event('input', {bubbles:true}));
  area.focus();
  notify('Edit the suggested wording and create drafts again.');
};
toolHandlers['save-docx'] = kind => exportDraft(kind,'docx');
toolHandlers['save-pdf'] = kind => exportDraft(kind,'pdf');
async function exportDraft(kind,format) {
  const fields = Object.fromEntries(new FormData($sh('[data-sh=writer]')));
  if (JSON.stringify(fields) !== JSON.stringify(writer.fields))
    throw Error('Create drafts again to include your changes.');
  const response = await fetch('/api/tools/'+format, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': sessionInfo.csrf },
    body: JSON.stringify({ ...fields, kind, cover: $sh('#sh-letter').value }),
  });
  if (!response.ok) throw Error((await response.json()).error);
  saveReport(await response.blob(), 'SmartHire-' + kind + '.' + format);
};
function careerPage() {
  const p = state.hub.profile;
  return (
    intro(
      'Career plan',
      'Check resume readability, compare your skills with open roles and plan your next steps.',
    ) +
    `<div class="sh-stack" data-workbench>${split(
      card(
        'ATS compatibility',
        shForm(
          'ats',
          `<label class="field resume-picker">${state.savedResume ? 'Choose a different file or leave blank to use your saved resume' : 'Drop a PDF or DOCX here'}<input type="file" name="resume" accept=".pdf,.docx" ${state.savedResume ? '' : 'required'}></label>` +
            field('Required skills, separated by commas', 'skills', p.skills),
          'Check resume',
        ) + '<div id="ats-output" class="sh-stack" aria-live="polite"></div>',
        'A practical checklist for applicant tracking systems.',
      ),
      card(
        'Job recommendations',
        shForm(
          'recommend',
          field('Your skills, separated by commas', 'skills', p.skills) +
            (state.savedResume ? check('include', 'Include my private resume', true) : ''),
          'Find matching jobs',
        ) + '<div class="sh-stack" id="recommendations"></div>',
        'Compare your evidence with the skills each job lists.',
      ),
    )}
    ${card(
      '90-day roadmap',
      shForm(
        'roadmap',
        field(
          'Target role',
          'target',
          planned?.target || roleList()[0]?.[1].split(' · ')[0],
          'text',
          'required',
        ) +
          field(
            'Skills to develop',
            'skills',
            planned?.skills || '',
            'text',
            'required placeholder="SQL, testing, teamwork"',
          ),
        'Build plan',
      ) + '<div id="roadmap"></div>',
      'Choose a recommended job or enter your own goals.',
    )}</div>`
  );
}
formHandlers.ats = async (_, id, form, data) => {
  const result = await post('/tools/ats', data);
  if (!form.isConnected) return;
  const target = $sh('#ats-output');
  target.assessment = result;
  target.innerHTML = atsFindings(result) + personalAction('ats') +
    `<details><summary>Preview extracted text</summary><pre>${e(result.preview)}</pre></details><small>Different tracking systems may read the same document differently.</small>`;
};
let matches = [];
formHandlers.recommend = async (data) => {
  const jobs = state.jobs
    .filter((j) => j.open)
    .slice(0, 150)
    .map(({ id, skills }) => ({ id, skills }));
  matches = (await post('/tools/recommend', { ...data, jobs })).results;
  $sh('#recommendations').innerHTML =
    matches
      .map((m) =>
        line(
          `<strong>${e(getJob(m.id)?.title)} · ${m.score}%</strong>
    <p>Found · ${e(m.matched.join(', ') || 'No matches')}</p><p>To verify · ${e(m.missing.join(', ') || 'All listed skills found')}</p>`,
          actionRow(
            tool('Plan', 'plan-job', '', 'text-button', m.id),
            tool('View', 'view-job', '', 'text-button', m.id),
          ),
        ),
      )
      .join('') || '<p>No openings yet. You can still build a roadmap.</p>';
};
toolHandlers['view-job'] = (id) => box('Job details', '', jobCard(getJob(id), true));
toolHandlers['plan-job'] = (id) => {
  const form = $sh('[data-sh=roadmap]');
  form.elements.target.value = getJob(id).title;
  form.elements.skills.value =
    matches.find((m) => m.id === id)?.missing.join(', ') || getJob(id).skills.join(', ');
  form.requestSubmit();
  form.scrollIntoView({ block: 'center' });
};
formHandlers.roadmap = (data) => {
  planned = data;
  const skills = data.skills
    .split(',')
    .map((i) => i.trim())
    .filter(Boolean);
  if (!skills.length) throw Error('Add at least one skill.');
  const blocks = [
    [
      'Days 1–30',
      `Choose a beginner exercise for ${skills[0]}. Complete two guided tasks each week, then repeat one without a guide. Record what you needed help with.`,
    ],
    [
      'Days 31–60',
      `Build a small ${data.target} project using ${skills.slice(0, 3).join(', ')}. Ask a peer to test it. Fix one issue and measure the change.`,
    ],
    [
      'Days 61–90',
      `Publish a short case study, explain your choices around ${skills.at(-1)}, and practice a project interview. Add the verified result to your resume and review it for ${data.target} openings.`,
    ],
  ];
  $sh('#roadmap').innerHTML =
    `<div class="sh-columns">${blocks.map(([title, copy]) => `<article><h3>${title}</h3><p>${e(copy)}</p></article>`).join('')}</div>` +
    tool('Download plan', 'save-plan', 'download');
};
toolHandlers['save-plan'] = () => saveText($sh('#roadmap .sh-columns').innerText, 'career-plan');

let practiceSession = null;
function mockPage() {
  return (
    intro(
      'Mock interview',
      'Practice in private. Your answers are never shown to a recruiter.',
      practiceSession ? tool('End session', 'end-practice', 'x-lg') : '',
    ) +
    `<div id="sh-practice" data-workbench>${split(
      card(
        'Choose a role',
        shForm(
          'start-mock',
          selectBox('Interview for', 'job', [['custom', 'Enter a role'], ...roleList()], roleList()[0]?.[0]) +
            field('Custom role', 'title', '', 'text', 'maxlength="100" placeholder="Data analyst"') +
            field('Focus skill', 'skill', '', 'text', 'maxlength="65" placeholder="SQL"'),
          'Start mock interview',
        ),
      ),
      card(
        'How it works',
        `<p>Answer three core questions and a follow-up based on your first answer. Review the feedback after each response and download your report at the end.</p>
        <p>Get a quick structure check in English or request detailed AI feedback. You choose what to share.</p>
        <a href="#resume" class="text-button">Practice from a resume review ${icon('arrow-right')}</a>`,
      ),
    )}${practiceSession ? '' : customInterviewPanel()}</div>`
  );
}
function startPractice(title, questions, fromChat = false, custom = false) {
  practiceSession = { title, fromChat, custom, questions: questions.slice(0, fromChat || custom ? 20 : 3), rounds: [], feedback: false };
  go('mock');
}
toolHandlers['practice-review'] = () =>
  startPractice(
    'Resume interview',
    [...document.querySelectorAll('.practice-card h3')].map((i) => i.textContent),
  );
formHandlers['start-mock'] = (data) => {
  const job = getJob(data.job);
  const title = job?.title || data.title.trim();
  if (!title) throw Error('Enter a role or select a job.');
  const skill = data.skill.trim() || job?.skills[0] || 'a core skill';
  startPractice(title, [
    `Tell me about a project where you used ${skill}. What was your contribution and what changed?`,
    `As a ${title}, how would you check the quality of your work involving ${job?.skills[1] || skill}?`,
    'Describe a disagreement about a deadline. What options did you consider, and how did the team resolve it?',
  ]);
};
function feedbackBlock(r) {
  if(r.aiText)return `<div class="ai-text" dir="auto" translate="no">${feedbackView.render(r.aiText)}</div>`;
  return (
    pct('Practice score', r.score) +
    Object.entries(r.metrics)
      .map(([k, v]) => pct(k, v))
      .join('') +
    r.advice.map((a) => `<p>${e(a)}</p>`).join('') +
    `<h3>Try this structure</h3><p>${e(r.outline)}</p>`
  );
}
function paintPractice() {
  const s = practiceSession,
    target = $sh('#sh-practice');
  if (!s || !target) return;
  const last = s.rounds.at(-1);
  const q = s.questions[s.rounds.length];
  if (s.feedback) {
    target.innerHTML = split(
      card(
        'Your answer',
        `<h3>${e(last.question)}</h3><p>${e(last.answer)}</p>` +
          tool(q ? 'Next question' : 'View report', 'next', 'arrow-right', 'btn primary'),
      ),
      last.aiText ? card('AI feedback',feedbackBlock(last)) : card('Quick structure check', feedbackBlock(last) + personalAction('feedback')),
    );
  } else if (q) {
    target.innerHTML = split(
      card(
        `Question ${s.rounds.length + 1} · ${e(s.title)}`,
        `<h2>${e(q)}</h2>` +
          (window.speechSynthesis ? tool('Listen to question','speak','volume-up','text-button') : '') +
          shForm(
            'answer',
            field('Your answer', 'answer', '', 'area', 'rows="8" required maxlength="5000"') +
              (window.SpeechRecognition || window.webkitSpeechRecognition
                ? tool('Dictate answer', 'dictate', 'mic') +
                  '<small>Dictation may send audio to your browser’s speech provider. Check the transcript before submitting.</small>'
                : '<small>Browser dictation is unavailable. Type your answer or use keyboard dictation.</small>'),
            'Review answer',
          ),
      ),
      card(
        'Practice tips',
        `<p>Start with a specific situation. Explain the decision you made, the action you took and the outcome you checked.</p><p>Use only examples you can support. This exercise assesses answer structure, not your qualifications.</p>`,
      ),
    );
  } else {
    target.innerHTML = card(
      'Practice report',
      (s.rounds[0].aiText ? '' : pct('Average practice score', Math.round(s.rounds.reduce((a, b) => a + b.score, 0) / s.rounds.length))) +
        s.rounds
          .map(
            (r, i) =>
              `<details><summary>${i + 1}. ${e(r.question)}${r.aiText?'':' · '+r.score+'/100'}</summary><p>${e(r.answer)}</p>${feedbackBlock(r)}</details>`,
          )
          .join('') +
        actionRow(
          tool('Download report', 'practice-report', 'download', 'btn primary'),
          tool('Practice again', 'end-practice', 'arrow-repeat'),
        ),
    );
  }
}
formHandlers.answer = async (data, id, form) => {
  const s = practiceSession,
    question = s.questions[s.rounds.length];
  if(sessionInfo.apiOnly && !demo){
    const config=await api('/personal-ai');
    if(!form.isConnected || s!==practiceSession || leaving)return;
    if(!config.active)throw Error('Connect your personal API key to get interview feedback.');
    const provider=config.options[config.active.provider]+' · '+config.active.model;
    if(!confirm('Send this interview question and your answer to '+provider+'? Provider charges may apply.'))return;
    const prompt='Coach this interview answer. Give specific strengths, missing evidence, a STAR rewrite using only supplied facts, and one follow-up question. Use headings and bullets. Respond in '+(urdu?'Urdu':'English')+'.\nQuestion: '+question+'\nAnswer: '+data.answer;
    const reply=await post('/personal-ai/practice',{question:prompt,revision:config.active.revision,consent:true});
    if(!form.isConnected || s!==practiceSession || leaving)return;
    if(form.elements.answer.value.trim()!==data.answer.trim())throw Error('Answer changed. Submit the updated answer for review.');
    s.rounds.push({question,answer:data.answer,aiText:reply.answer});
    s.feedback=true;
    paintPractice();
    return;
  }
  const result = await post('/tools/answer', { topic: s.title, question, answer: data.answer });
  if (s !== practiceSession) return;
  s.rounds.push({ ...result, question, answer: data.answer });
  if (!s.fromChat && !s.custom && s.rounds.length === 1) s.questions.splice(1, 0, result.follow);
  s.feedback = true;
  paintPractice();
};
toolHandlers.next = () => {
  practiceSession.feedback = false;
  paintPractice();
};
toolHandlers['end-practice'] = () => {
  practiceSession = null;
  render();
};
toolHandlers['practice-report'] = () =>
  saveText(
    [
      practiceSession.title,
      dateLabel(stamp(), true),
      ...practiceSession.rounds.flatMap((r) => r.aiText ? ['', r.question, r.answer, r.aiText] : [
        '',
        r.question,
        r.answer,
        `Practice score ${r.score}/100`,
        ...Object.entries(r.metrics).map(([k, v]) => k + ' ' + v + '/100'),
        ...r.advice,
        r.outline,
      ]),
    ].join('\n'),
    'SmartHire-practice',
  );
toolHandlers.dictate = (_, btn) => {
  window.speechSynthesis?.cancel();
  const dictation = new (window.SpeechRecognition || window.webkitSpeechRecognition)();
  const input = $sh('[name=answer]', btn.form);
  dictation.lang = urdu ? 'ur-PK' : 'en-US';
  dictation.onresult = (ev) => {
    input.value = (input.value + ' ' + ev.results[0][0].transcript).trim().slice(0, 5000);
  };
  dictation.onerror = () => notify('Dictation unavailable. You can type your answer.');
  dictation.onend = () => (btn.textContent = 'Dictate answer');
  dictation.start();
  btn.textContent = 'Listening…';
};
function meetingCard(id, compact = false) {
  const m = state.hub.meetings?.[id];
  if (!m) return '';
  if (compact) return `<a class="text-button" href="${reviewLink(id, 'details')}">${e(m.stage)}</a>`;
  return `<div class="sh-meeting"><h3>${e(m.stage)}</h3>
    ${googleCalendar(m)}
    ${m.start_at && m.link ? `<p>${e(new Date(m.start_at).toLocaleString())} · ${e(Intl.DateTimeFormat().resolvedOptions().timeZone)}</p>${actionRow(`<a href="${e(m.link)}" target="_blank" rel="noopener noreferrer" class="btn primary">Join meeting</a>`, tool('Add to calendar', 'calendar', 'calendar3', 'btn secondary', id))}` : ''}
    ${m.offer ? `<pre>${e(m.offer)}</pre>` + tool('Download offer', 'offer', 'download', 'btn secondary', id) : ''}</div>`;
}
function workflow(id) {
  const c = getCandidate(id);
  const h = state.hub;
  const notes = h.notes.filter((n) => n.application_id === id);
  const scheduled = h.meetings[id]?.stage === 'Interview scheduled';
  const form = shForm(
    'schedule',
    field('Interview date and time · local', 'start', '', 'datetime-local', 'required') +
      field('Meeting link', 'link', '', 'url', 'required placeholder="https://…"'),
    scheduled ? 'Reschedule interview' : 'Schedule interview',
    id,
  );
  box(
    c.name,
    'Interview management · ' + (getJob(c.jobId)?.title || ''),
    meetingCard(id) +
      (c.status==='Shortlisted' ? '<a href="https://meet.google.com/new" class="text-button" target="_blank" rel="noopener noreferrer">Create a Google Meet link ↗</a><small>Paste the meeting link below. No invitation is sent by this link.</small>' : '')+
      (c.status === 'Shortlisted'
        ? `<details ${scheduled ? '' : 'open'}><summary>Interview scheduling</summary>${form}</details>` +
          (scheduled
            ? actionRow(
                tool('Mark completed', 'complete', '', 'btn secondary', id),
                tool('Cancel interview', 'cancel-interview', '', 'btn secondary', id),
              )
            : '') +
          `<details><summary>Decision & offer</summary><p>Applicants see these updates. Use the application status to record a rejection.</p>${tool('Mark final decision stage', 'decision-stage', '', 'btn secondary', id)}
      ${shForm('offer-letter', field('Offer letter · visible to applicant', 'offer', '', 'area', 'required maxlength="7000"') + check('confirm', 'I approve this offer and am authorized to issue it.', false).replace('type="checkbox"', 'type="checkbox" required'), 'Issue offer', id)}</details>`
        : '<p>Shortlist the applicant in their review to schedule an interview or issue an offer.</p>') +
      shForm(
        'note',
        field('Private note', 'detail', '', 'area', 'required maxlength="2400"'),
        'Save note',
        id,
      ) +
      `<h3>Evaluation history</h3>${h.profile.blind ? '<p>Notes are hidden while blind screening is on.</p>' : notes.map((n) => `<div class="sh-record"><strong>${e(n.category)} · ${e(n.name)}</strong><p>${dateLabel(n.created, true)}</p><pre>${e(n.detail)}</pre></div>`).join('') || '<p>No notes or evaluations yet.</p>'}`,
    button('Review application', 'candidate', 'arrow-left', 'secondary', id),
  );
}
async function manageInterview(id, action, data = {}) {
  if (demo) {
    const h = state.hub,
      created = stamp();
    if (data.detail)
      h.notes.unshift({
        application_id: id,
        category: action,
        detail: data.detail,
        created,
        name: 'Demo reviewer',
      });
    else {
      h.meetings[id] = {
        stage: action,
        link: data.link,
        start_at: data.start,
        offer: data.offer,
        updated: created,
      };
      const c = getCandidate(id);
      c.timeline ||= [{ label: 'Application submitted', occurred: c.applied }];
      c.timeline.push({ label: action, occurred: created });
      h.events.unshift({ application_id: id, title: getJob(c.jobId).title, label: action, occurred: created });
    }
  } else await post('/interview/' + id, { action, ...data });
  await changed(action + ' saved.');
  if (action !== 'Team feedback') workflow(id);
}
Object.assign(toolHandlers, {
  workflow,
  complete: (id) => manageInterview(id, 'Interview completed'),
  'cancel-interview': (id) => manageInterview(id, 'Interview cancelled'),
  'decision-stage': (id) => manageInterview(id, 'Final decision'),
  offer: (id) => saveText(state.hub.meetings[id].offer, 'offer-letter'),
  calendar: (id) => {
    const m = state.hub.meetings[id];
    const time = (ms) => new Date(ms).toISOString().replaceAll(/[-:]/g, '').split('.')[0] + 'Z';
    const start = Date.parse(m.start_at);
    const lines = [
      'BEGIN:VCALENDAR',
      'VERSION:2.0',
      'PRODID:-//SmartHire//Interviews//EN',
      'BEGIN:VEVENT',
      'UID:' + id + '@smarthire',
      'DTSTAMP:' + time(Date.now()),
      'DTSTART:' + time(start),
      'DTEND:' + time(start + 1800000),
      'SUMMARY:Job interview',
      'URL:' + encodeURI(m.link),
      'END:VEVENT',
      'END:VCALENDAR',
      '',
    ];
    saveReport(new Blob([lines.join('\r\n')], { type: 'text/calendar' }), 'interview.ics');
  },
  evaluate: (id) => {
    const answers = [...dialog.querySelectorAll('[data-answer]')],
      ratings = [...dialog.querySelectorAll('[data-rating]')];
    if (!answers.some((a) => a.value.trim()) && !ratings.some((r) => r.value))
      throw Error('Enter an observation or choose a rating.');
    const detail = interviewSheet.core
      .map((q, i) =>
        [q.label + ' · ' + (ratings[i].value || 'Unrated'), q.question, answers[i].value].join('\n'),
      )
      .join('\n\n');
    return manageInterview(id, 'Evaluation', { detail });
  },
  'draft-job': async (_, btn) => {
    const f = btn.form.elements;
    if (!f.title.value.trim()) {
      f.title.reportValidity();
      return;
    }
    const result = await post('/tools/description', { title: f.title.value });
    const hint = document.createElement('div');
    hint.className = 'sh-meeting';
    btn.form.querySelector('.sh-meeting')?.remove();
    hint.innerHTML =
      `<strong>Suggested draft</strong><pre>${e(result.description)}</pre><p>${e(result.skills)}</p>` +
      tool('Use this draft', 'accept-job', 'check2');
    hint.querySelector('button').addEventListener(
      'click',
      () => {
        f.description.value = result.description;
        f.skills.value = result.skills;
        hint.remove();
      },
      { once: true },
    );
    btn.after(hint);
  },
  'accept-job': () => {},
});
Object.assign(formHandlers, {
  schedule: (data, id) => {
    if (!data.link.startsWith('https://') || Date.parse(data.start) <= Date.now())
      throw Error('Use a future date and a secure HTTPS link.');
    return manageInterview(id, 'Interview scheduled', {
      start: new Date(data.start).toISOString(),
      link: data.link,
    });
  },
  'offer-letter': (data, id) => manageInterview(id, 'Offer letter', { offer: data.offer }),
  note: (data, id) => manageInterview(id, 'Private note', data),
  feedback: (data, id) => manageInterview(id, 'Team feedback', data),
});
let comparisonJob = '';
function comparePage() {
  const h = state.hub;
  const jobs = state.jobs.map((j) => [j.id, j.title]);
  if (!jobs.length)
    return intro(
      'Compare resumes',
      'Post a job to set the comparison criteria.',
      button('Post a job', 'new-job', 'plus', 'primary'),
    );
  const job = getJob(comparisonJob) || state.jobs[0];
  comparisonJob = job.id;
  const records = [
    ...state.candidates.filter((c) => c.jobId === job.id && (c.score != null || c.processing==='Ready')),
    ...h.bulk
      .filter((i) => i.job_id === job.id)
      .map((i) => ({
        bulk: true,
        id: i.id,
        name: h.profile.blind ? 'File ' + i.id.slice(0, 8) : i.label,
        score: i.result.score,
        hiring:i.result.hiring,
        skills: i.result.matched,
        missing: i.result.missing,
        questions: i.result.questions,
      })),
  ];
  return (
    intro(
      'Compare resumes',
      'Compare evidence for the same role. Only a person can change a hiring decision.',
    ) +
    `<div data-workbench class="sh-stack">${card(
      'Role & files',
      selectBox('Job posting', 'comparison', jobs, job.id) +
        tags(job.skills) +
        (sessionInfo.apiOnly&&!demo&&h.profile.blind?'<p>File analysis is unavailable in blind screening.</p>':shForm(
          'bulk',
          `<label class="field resume-picker">Drop up to 100 PDF or DOCX files here · 5 MB each<input type="file" required name="files" multiple accept=".pdf,.docx"></label>
        ${sessionInfo.apiOnly&&!demo?`<div data-batch-provider></div>
        <label class="pa-consent"><input required type="checkbox" name="consent">I have permission to send each filtered file and job to my API provider. Personal details may remain. Each file can incur a charge.</label>`:''}
        <progress id="batch-meter" value="0" max="100" hidden></progress>
        <p id="bulk-progress" role="status"></p><button type="button" data-tool="batch-stop" hidden class="text-button">Stop after current file</button>`,
          'Analyze files',
          job.id,
        )),
      'Bulk review saves file labels and reports. It does not create applications.',
    )}
      ${card(
        'Side-by-side review',
        evidenceGrid(job, records) + `<div class="sh-compare">${
          records
            .map(
              (
                c,
              ) => `<article class="sh-record"><h3>${e(c.name)}</h3><small>${c.bulk ? 'Uploaded file' : 'Application'}</small>
        ${c.score==null?'':pct('Skill coverage', c.score)}<strong>Evidence found</strong>${tags(c.skills)}<strong>To verify</strong>${tags(c.missing)}
        ${c.bulk && c.hiring?`<details><summary>Evidence and interview</summary>${hiringReport(c.hiring)}</details>`+tool('Remove','remove-bulk','trash','text-button',c.id):c.bulk ? `<details><summary>Interview prompts</summary>${c.questions.map((q) => '<p>' + e(q) + '</p>').join('')}</details>` + tool('Remove', 'remove-bulk', 'trash', 'text-button', c.id) : button('Open review', 'candidate', '', 'secondary', c.id)}</article>`,
            )
            .join('') || '<p>No reviewed files for this role yet.</p>'
        }</div>`,
        'Check the original job requirements. Unverified evidence needs clarification.',
      )}</div>`
  );
}
document.addEventListener('change', (event) => {
  if (event.target.name === 'comparison') {
    comparisonJob = event.target.value;
    render();
  }
});
toolHandlers['batch-stop']=(_,btn)=>{btn.form.dataset.stop='yes';};
formHandlers.bulk = async (_, id, form, data) => {
  const revision=sessionInfo.apiOnly&&!demo?form.querySelector('[data-batch-provider]').dataset.revision:null;
  if(sessionInfo.apiOnly&&!demo&&(!revision||!data.has('consent')))throw Error('Connect a personal API key and confirm sharing.');
  const files = data.getAll('files'),
    errors = [],
    job = getJob(id);
  if (files.length > 100) throw Error('Choose up to 100 files.');
  const limits=state.hub.limits['Bulk files'];
  const remaining=limits[state.hub.profile.plan!=='Free'?1:0]-(state.hub.usage['Bulk files']||0);
  if(files.length>remaining)throw Error('Your plan has '+Math.max(0,remaining)+' files remaining this month.');
  const meter=$sh('#batch-meter');
  meter.max=files.length;
  meter.hidden=false;
  form.querySelector('[data-tool=batch-stop]').hidden=false;
  let completed=0;
  const seen=new Set();
  delete form.dataset.stop;
  const progress = $sh('#bulk-progress');
  for (const [idx, file] of files.entries()) {
    if(form.dataset.stop || !form.isConnected || leaving) break;
    progress.textContent = `Reviewing ${idx + 1} of ${files.length}…`;
    const sent = new FormData();
    sent.append('resume', file);
    if(revision){
      sent.append('consent','yes');sent.append('revision',revision);sent.append('language',urdu?'Urdu':'English');
    }
    sent.append('job', id);
    sent.append('title', job.title);
    sent.append('skills', job.skills.join(','));
    try {
      if (!file.size || file.size>5242880) throw Error('Choose a file up to 5 MB.');
      const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await file.arrayBuffer()))).join('.');
      if(seen.has(digest))throw Error('Duplicate skipped.');
      const result = await post('/tools/bulk', sent);
      seen.add(digest);
      completed++;
      if (demo) state.hub.bulk.unshift(result);
    } catch (err) {
      errors.push((state.hub.profile.blind?'File '+(idx+1):file.name) + ' · ' + err.message);
      if(err.code===429 || revision && [403,409,502].includes(err.code)) break;
    } finally {
      meter.value=idx+1;
    }
  }
  if(leaving)return;
  if(!form.isConnected){await refreshWorkspace();return;}
  await changed(`${completed} of ${files.length} files reviewed.`);
  if (errors.length)
    box('Files needing attention', 'Other results have been saved.', `<pre>${e(errors.join('\n'))}</pre>`);
};
toolHandlers['remove-bulk'] = async (id) => {
  if (demo) state.hub.bulk = state.hub.bulk.filter((b) => b.id !== id);
  else await api('/bulk/' + id, { method: 'DELETE' });
  await changed('Review removed.');
};
function teamPage() {
  const h = state.hub;
  return (
    intro('Hiring team', 'As the job owner, you control decisions, interview invitations and offers.') +
    split(
      card(
        'Reviewer access',
        (demo
          ? '<p>Team invitations require a signed-in recruiter.</p>'
          : shForm(
              'team',
              field('Recruiter email', 'email', '', 'email', 'required'),
              'Grant reviewer access',
            )) +
          h.team.map((t) => line(e(t.email), tool('Revoke', 'revoke', '', 'text-button', t.email))).join(''),
        'Reviewers can see skill lists for all your applications and send feedback. They cannot access files, contact details or private notes.',
      ),
      card(
        'Shared with me',
        h.shared
          .map(
            (c) =>
              `<details><summary>${e(c.title)} · ${e(c.id.slice(0, 8))}</summary><p>${e(c.company)} · ${e(c.processing)}</p><strong>Evidence found</strong>${tags(c.matched)}<strong>To verify</strong>${tags(c.missing)}${shForm('feedback', field('Feedback for owner', 'detail', '', 'area', 'required maxlength="2400"'), 'Send feedback', c.id)}</details>`,
          )
          .join('') ||
          empty('No shared applications', 'Reviews delegated to this account will appear here.', 'people'),
      ),
    )
  );
}
formHandlers.team = async (data) => {
  await post('/team', data);
  await changed('Reviewer added.');
};
toolHandlers.revoke = async (email) => {
  await post('/team', { email, remove: true });
  await changed('Access revoked.');
};

function referralCard(data){
  if(!data||demo)return '';
  return card('Invite & earn',`<div class="reward-head">
    <span class="reward-gift">${icon('gift')}<strong>${data.balance} <span>credits available</span></strong></span>
    <small>${data.pending} <span>pending</span> · ${data.earned} <span>earned</span></small></div>
    <p>Share your link or code. Earn 5 SmartHire credits when a new user signs up with it and verifies their email. Up to 10 rewards per month.</p>
    <div class="reward-code"><code dir="ltr" translate="no">${e(data.code)}</code>${tool('Copy code','copy-ref','copy','text-button','code')}</div>
    ${actionRow(tool('Copy invite link','copy-ref','link-45deg','btn primary','link'),'<a class="btn secondary" href="#api-key">API Key</a>')}
    <small>At your daily limit, redeem one credit for one extra SmartHire API call. Your provider still charges your own key.</small>
    ${data.joined?'<p>Referral code applied.</p>':''}
    ${data.confirmed?'':sessionInfo.recoveryEnabled?tool('Verify my email','email-code','envelope-check'):
       '<small>Rewards stay pending until email verification is available.</small>'}`);
}
toolHandlers['copy-ref']=async which=>{
  const {code}=state.hub.referral;
  const value=which==='link'?location.origin+'/signin#ref='+encodeURIComponent(code):code;
  try {await navigator.clipboard.writeText(value);notify('Copied.');}
  catch{box('Share your invitation','Select and copy the text.',`<input dir="ltr" readonly value="${e(value)}">`); $sh('input',dialog).select();}
};
toolHandlers['redeem-ref']=async(revision,btn)=>{
  if(!confirm('Use one credit to allow one more API call today with this key? Your provider may charge you. The extra allowance expires at midnight UTC, sign-out or key change.'))return;
  await post('/personal-ai',{action:'redeem',revision,confirm:true});
  await refreshWorkspace();
  await refreshPersonal(btn,'One extra call enabled for today.');
};
function rewardBoost(config){
  const r=state.hub?.referral, stats=config.usage;
  if(!r||!stats||(!r.balance&&!stats.extra))return '';
  return `<div class="reward-boost">${icon('gift')}<strong>${r.balance} <span>credits available</span></strong>
    ${stats.extra?`<span>+${stats.extra} <span>calls unlocked today</span></span>`:''}
    ${r.balance && stats.calls===stats.cap && stats.cap<200?tool('Use 1 credit','redeem-ref','plus-lg','btn primary',config.active.revision):''}
    <small>Redeem at your daily limit for an extra call on this key. Provider charges apply. Maximum 200 calls a day.</small></div>`;
}

toolHandlers['sign-out-others']=async(_,btn)=>{
  if(!confirm(accountText('Sign out of SmartHire on all other browsers? Their session API keys will also be removed.','تمام دوسرے براؤزرز سے سائن آؤٹ کریں؟ ان سیشنز کی API کلیدیں بھی ہٹ جائیں گی۔')))return;
  btn.disabled=true;
  try{
    await post('/account/sign-out-others',{confirm:true});
    await refreshWorkspace();
    render();
    notify(accountText('Other browsers signed out.','دوسرے براؤزرز سے سائن آؤٹ کر دیا گیا۔'));
  }finally{btn.disabled=false;}
};
function settingsPage() {
  const h = state.hub,
    p = h.profile,
    owner = role === 'recruiter';
  const apiLink = demo ? '' : '<a class="btn secondary" href="#api-key">' + icon('key') + ' API Key</a>';
  const security = card(
    'Account security',
    demo
      ? '<p>Sign in with your own account to manage two-factor authentication and deletion.</p>'
      : `<div class="security-summary">
          <bdi dir="ltr" translate="no">${e(sessionInfo.user.email)}</bdi>
          ${h.referral?.confirmed?`<span class="verified-badge">${icon('patch-check-fill')} ${accountText('Email verified','ای میل تصدیق شدہ')}</span>`:
            role!=='admin'?`<span>${accountText('Email not yet verified','ای میل تصدیق باقی ہے')}</span>`:''}
          ${p.created?`<small>${accountText('Member since','شمولیت')} ${dateLabel(p.created)}</small>`:''}
          ${p.sessions?`<small>${accountText('Active browser sessions','فعال براؤزر سیشن')} · ${p.sessions}</small>`:''}
          ${p.sessions>1?tool(accountText('Sign out other browsers','باقی براؤزرز سے سائن آؤٹ کریں'),'sign-out-others','box-arrow-right','btn secondary'):''}
          <div>${accountText('Two-factor authentication','دو مرحلوں کی تصدیق')} · ${p.twoFactor?accountText('Enabled','فعال'):accountText('Off','بند')}</div></div>` +
          tool(
            p.twoFactor ? 'Disable two-factor authentication' : 'Set up two-factor authentication',
            'security',
            'shield-lock',
          ) +
          (role === 'admin' ? '' : tool('Delete account', 'delete-account', 'trash', 'text-button')),
  );
  if (role === 'admin') return intro('Settings','Administrator account',apiLink) + '<div class="sh-stack">' + card('AI integrations',textLink('Manage integrations','integrations'),'Set a workspace API provider, review permissions and spending limits.') + security + '</div>';
  const filled =
    [
      p.about,
      p.location,
      owner ? p.company : p.skills,
      owner ? p.website : state.savedResume || demoReview,
    ].filter(Boolean).length * 25;
  return (
    intro(
      'Settings',
      'Manage your profile, privacy and plan.',
      actionRow(apiLink, tool('Privacy & terms', 'legal', 'shield-check')),
    ) +
    `<div data-workbench>${split(
      card(
        owner ? 'Company profile' : 'My profile',
        pct('Profile completion', filled) +
          shForm(
            'profile',
            (owner
              ? field('Company name', 'company', p.company, 'text', 'maxlength="100"') +
                field('Website', 'website', p.website, 'url', 'placeholder="https://…"') +
                `<label class="field">Company logo · PNG or JPEG, 110 KB max<input type="file" name="image" accept="image/png,image/jpeg"></label>${p.logo ? `<img src="${e(p.logo)}" alt="Company logo" width="68">` + check('clear', 'Remove logo', false) : ''}` +
                `<small>${p.approved ? 'Verified company' : 'Company verification is managed by the administrator.'}</small>`
              : field('Skills', 'skills', p.skills, 'text', 'maxlength="800"')) +
              field('Location', 'location', p.location) +
              field(
                owner ? 'About the company' : 'Professional summary',
                'about',
                p.about,
                'area',
                'maxlength="1200"',
              ) +
              (owner
                ? check(
                    'blind',
                    'Blind screening · hide identities, attached files and free-text notes',
                    p.blind,
                  )
                : ''),
            'Save profile',
          ),
        owner
          ? 'Shown with your public openings. Identity changes require verification again.'
          : 'Private details used to prefill your career tools.',
      ) + security,
      card(
        p.plan + ' plan',
        Object.entries(h.limits)
          .map(([k, [a, b]]) => pct(k, h.usage[k] || 0, p.plan !== 'Free' ? b : a))
          .join('') +
          `<details><summary>Compare monthly allowances</summary>${Object.entries(h.tiers || {}).map(([tier,limits])=>
            `<div class="tier-item"><strong>${e(tier)}</strong><p>${Object.entries(limits).map(([k,n])=>e(k)+' · '+n).join(' / ')}</p></div>`).join('')}</details>` +
          (p.billing
            ? p.subscribed ? tool('Manage billing','billing','arrow-up-right','btn primary') :
              actionRow(...p.checkout.map(tier=>tool('View '+tier+' checkout','billing','arrow-up-right','btn secondary',tier)))
            : '<p>Online billing is off. Use the support form to request a plan change.</p>'),
        'Monthly usage resets on the first day of each month, UTC.' +
          (p.plan_until ? ' Access through ' + e(p.plan_until) + '.' : ''),
      ) +
        referralCard(h.referral) +
        card(
          'Help & complaints',
          shForm(
            'ticket',
            field('Message to the administrator', 'details', '', 'area', 'maxlength="1500" required'),
            demo ? 'Save demo request' : 'Send request',
          ) +
            h.tickets
              .map(
                (t) =>
                  `<details><summary>${dateLabel(t.created)} · ${t.answer ? 'Answered' : 'Open'}</summary><p>${e(t.details)}</p><p>${e(t.answer)}</p></details>`,
              )
              .join(''),
        ),
    )}</div>`
  );
}
function manageButton(title, action, id, value) {
  return tool(title, 'manage', '', 'btn secondary', [action, id, Number(value)].join('|'));
}
async function manage(data) {
  if (!demo) await post('/manage', data);
  else {
    const h = state.hub.admin;
    const target = h.users.find((u) => u.id === data.id);
    if (data.action === 'budget') Object.assign(h, { budget: data.budget, unit: data.unit });
    else if (data.action === 'block') h.jobs.find((j) => j.id === data.id).blocked = data.value;
    else if (data.action === 'answer') h.tickets.find((t) => t.id === data.id).answer = data.answer;
    else target[data.action] = data.action === 'plan' ? (data.value ? 'Premium' : 'Free') : data.value;
    h.audit.unshift({ event: data.action + ' updated', created: stamp() });
  }
  await changed(demo ? 'Demo updated.' : 'Change recorded.');
}
function adminPage() {
  const a = state.hub.admin;
  const calls = a.providers.reduce((sum, p) => sum + p.calls, 0);
  return (
    intro('Administration', 'Service activity, moderation and spending controls.') +
    `<div class="sh-stack" data-workbench>
    <div class="sh-columns">${[
      ['Accounts', a.users.length, 'users'],
      ['Job listings', a.jobs.length, 'moderate'],
      ['Open tickets', a.tickets.filter((t) => !t.answer).length, 'support'],
    ]
      .map(
        ([title, value, page]) =>
          `<a href="#${page}"><h3>${title} ${icon('arrow-up-right')}</h3><b>${value}</b></a>`,
      )
      .join('')}</div>` +
    (a.operations ? card('Service readiness', Object.entries(a.operations).map(([name,value])=>line(e(name),e(String(value)))).join('')) : '')+
    split(
      card(
        'Service usage',
        line('Applications', a.applications) +
          a.usage.map((u) => line(e(u.feature) + ' this month', u.total)).join('') +
          a.providers.map((p) => line(e(p.provider) + ' calls today', p.calls)).join('') +
          line('External calls today', calls) +
          line('Estimated cost today', a.unit > 0 ? '$' + (calls * a.unit).toFixed(4) : 'No estimate'),
      ),
      card(
        'AI budget',
        shForm(
          'budget',
          field('Daily attempts per provider', 'budget', a.budget, 'number', 'min="0" max="1000000" required') +
            field(
              'Estimated USD per attempt',
              'unit',
              a.unit,
              'number',
              'min="0" max="1000" step="0.000001" required',
            ),
          'Save limits',
        ),
        'Zero daily attempts disables external calls. Cost estimates use your average rate. Verify actual charges with the provider.',
      ),
    ) +
    '</div>'
  );
}
function userPage() {
  return (
    intro('Accounts', 'Verify company identities, manage access and grant plans.') +
    card(
      'Registered members',
      state.hub.admin.users
        .map((u) =>
          line(
            `<strong>${e(u.name)} · ${e(u.role)}</strong><p>${e(u.email)} · ${e(u.plan || 'Free')} ${u.plan_until ? 'through ' + e(u.plan_until) : ''}</p><p>${e(u.company)} ${e(u.website)}</p>`,
            actionRow(
              u.company
                ? manageButton(
                    u.approved ? 'Revoke verification' : 'Verify company',
                    'approved',
                    u.id,
                    !u.approved,
                  )
                : '',
              manageButton(
                (u.plan && u.plan !== 'Free') ? 'Set Free' : 'Grant plan',
                'plan',
                u.id,
                !u.plan || u.plan === 'Free',
              ),
              manageButton(u.suspended ? 'Reinstate' : 'Suspend', 'suspended', u.id, !u.suspended),
            ),
          ),
        )
        .join('') || '<p>No members yet.</p>',
    )
  );
}
function moderationPage() {
  return (
    intro(
      'Job moderation',
      'Flagged wording calls for human review. Blocking hides a posting and stops new applications.',
    ) +
    card(
      'Job listings',
      [...state.hub.admin.jobs]
        .sort((a, b) => Number(b.flag) - Number(a.flag))
        .map((j) =>
          line(
            `<details><summary>${j.flag ? '⚑ Review · ' : ''}${e(j.title)} · ${j.blocked ? 'Hidden' : 'Allowed'}</summary><p>${e(j.email)}</p><pre>${e(j.description)}</pre></details>`,
            manageButton(j.blocked ? 'Unblock' : 'Block', 'block', j.id, !j.blocked),
          ),
        )
        .join('') || '<p>No postings yet.</p>',
    )
  );
}
function supportPage() {
  const a = state.hub.admin;
  return (
    intro('Complaints', 'Respond privately to reports and support requests.') +
    `<div class="sh-stack" data-workbench>${
      a.tickets
        .map((t) =>
          card(
            e(t.email),
            `<p>${e(t.details)}</p>${t.job_id ? '<strong>' + e(a.jobs.find((j) => j.id === t.job_id)?.title) + '</strong>' : ''}` +
              shForm(
                'reply',
                field('Response', 'answer', t.answer, 'area', 'required maxlength="1200"'),
                'Save response',
                t.id,
              ),
            dateLabel(t.created, true),
          ),
        )
        .join('') || empty('No reports', 'New messages will appear here.')
    }</div>`
  );
}
function logsPage() {
  return (
    intro('Activity log', 'Latest 150 recorded changes.') +
    card(
      'Audit trail',
      state.hub.admin.audit
        .map((a) => line(e(a.event) + '<p>' + e(a.email || 'System') + '</p>', dateLabel(a.created, true)))
        .join('') || '<p>No activity recorded yet.</p>',
    )
  );
}
const suitePages = {
  builder: builderPage,
  career: careerPage,
  mock: mockPage,
  saved: () => '',
  settings: settingsPage,
  compare: comparePage,
  team: teamPage,
  admin: adminPage,
  users: userPage,
  moderate: moderationPage,
  support: supportPage,
  logs: logsPage,
};
const totpInput = () =>
  field('Authenticator code', 'code', '', 'text', 'inputmode="numeric" required pattern="[0-9]{6}"');
Object.assign(toolHandlers, {
  security: () =>
    state.hub.profile.twoFactor
      ? box(
          'Disable two-factor authentication',
          'Enter a fresh code.',
          shForm('totp', totpInput(), 'Disable', 'disable'),
        )
      : box(
          'Two-factor authentication',
          'Confirm your password to generate a setup key.',
          shForm(
            'totp',
            field('Current password', 'password', '', 'password', 'required'),
            'Continue',
            'start',
          ),
        ),
  'delete-account': () =>
    box(
      'Delete account',
      'This deletes live applications, profile data, uploaded files and any jobs you own. This cannot be undone.',
      shForm(
        'erase',
        field('Current password', 'password', '', 'password', 'required') +
          (state.hub.profile.twoFactor ? totpInput() : '') +
          field('Type DELETE', 'confirm', '', 'text', 'required pattern="DELETE"'),
        'Permanently delete account',
      ),
    ),
  billing: async (tier) => {
    location.href = (await post('/billing',{tier})).url;
  },
  manage: (key) => {
    const [action, id, value] = key.split('|');
    if (action === 'plan' && value === '1')
      return box(
        'Grant plan',
        'Leave the end date blank for ongoing access.',
        shForm(
          'grant',
          selectBox('Plan','tier',(state.hub.admin.users.find(u=>u.id===id)?.role==='recruiter'?
            ['Recruiter','Enterprise','Premium']:['Student','Professional','Premium']).map(v=>[v,v]),'Premium')+
          field('End date', 'until', '', 'date', 'min="' + stamp().slice(0, 10) + '"'),
          'Grant access',
          id,
        ),
      );
    return manage({ action, id, value: value === '1' });
  },
});
Object.assign(formHandlers, {
  profile: async (data) => {
    let logo = data.clear ? '' : state.hub.profile.logo || '';
    if (data.image?.size) {
      if (data.image.size > 112640 || !['image/png', 'image/jpeg'].includes(data.image.type))
        throw Error('Choose a PNG or JPEG up to 110 KB.');
      logo = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(data.image);
      });
    }
    delete data.image;
    const values = { ...data, logo, blind: !!data.blind };
    if (demo) {
      Object.assign(state.hub.profile, values);
      if (role === 'recruiter')
        for (const c of state.candidates) {
          if (values.blind) {
            c.realName ||= c.name;
            c.name = 'Candidate ' + c.id.split('-').at(-1);
            c.hiddenProfile ||= c.profile;
            delete c.profile;
          } else if (c.realName) {
            c.name = c.realName;
            c.profile = c.hiddenProfile;
          }
        }
    } else await post('/profile', values);
    await changed('Profile updated.');
  },
  totp: async (data, action) => {
    const result = await post('/security/totp', { ...data, action });
    if (result.secret)
      return box(
        'Add SmartHire to your authenticator',
        'Enter this setup key manually in your authenticator app. Keep it private.',
        '<code>' +
          e(result.secret) +
          '</code>' +
          shForm('totp', totpInput(), 'Enable two-factor authentication', 'enable'),
      );
    await changed('Security updated.');
  },
  erase: async (data) => {
    await post('/account/delete', data);
    location.replace('/');
  },
  budget: (data) => manage({ ...data, action: 'budget' }),
  reply: (data, id) => manage({ ...data, id, action: 'answer' }),
  grant: (data, id) => manage({ ...data, id, action: 'plan', value: true }),
});
for (const type of ['dragover', 'dragleave', 'drop'])
  document.addEventListener(type, (event) => {
    const target = event.target.closest('.resume-picker');
    if (!target) return;
    event.preventDefault();
    target.classList.toggle('sh-hover', type === 'dragover');
    if (type !== 'drop') return;
    const file = $sh('input[type=file]', target);
    if (!file || file.disabled) return;
    if (!file.multiple && event.dataTransfer.files.length > 1) return notify('Choose a single file.');
    file.files = event.dataTransfer.files;
    file.dispatchEvent(new Event('change', { bubbles: true }));
  });
document.addEventListener('change', (event) => {
  const f = event.target;
  if (f.name !== 'resume' || f.type !== 'file' || role !== 'applicant') return;
  const box = f.closest('.resume-picker');
  box?.querySelector('.sh-preview')?.remove();
  if (box && f.files[0])
    box.insertAdjacentHTML(
      'beforeend',
      '<div class="sh-preview">' + tool('Preview extracted text', 'preview', '', 'text-button') + '</div>',
    );
});
toolHandlers.preview = async (_, btn) => {
  const parent = btn.closest('.resume-picker');
  const data = new FormData();
  data.set('resume', $sh('input[type=file]', parent).files[0]);
  const res = await post('/tools/ats', data);
  btn.parentElement.innerHTML = `<details open><summary>Preview extracted text</summary><pre>${e(res.preview)}</pre></details>`;
};

// Locale entries apply to interface text only. User documents and employer content retain their original language.
const translations = {
  'Verify your email':'اپنے ای میل کی تصدیق کریں',
  'Verify code':'کوڈ کی تصدیق کریں',
  'Email verified. Choose a new password within 5 minutes.':'ای میل کی تصدیق ہو گئی۔ پانچ منٹ کے اندر نیا پاس ورڈ بنائیں۔',
  'The code is invalid or expired. Request a new code after five attempts.':'کوڈ غلط ہے یا اس کی مدت ختم ہو گئی ہے۔ پانچ کوششوں کے بعد نیا کوڈ منگوائیں۔',
  'Welcome back': 'دوبارہ خوش آمدید',
  'Choose the workspace you’ll use with this email.': 'اس ای میل کے لیے اپنے اکاؤنٹ کی قسم منتخب کریں۔',
  'Sign in to your SmartHire workspace.': 'اپنا اسمارٹ ہائر اکاؤنٹ کھولیں۔',
  'Secure access': 'محفوظ رسائی',
  'From resume': 'ریزیومے سے',
  'to interview.': 'انٹرویو تک',
  'Find your next role or your next teammate. Review the evidence and prepare for the conversation.': 'اگلی ملازمت یا اپنی ٹیم کے لیے نئے ساتھی تلاش کریں۔ تجربے کی مثالوں کا جائزہ لیں اور انٹرویو کی تیاری کریں۔',
  'Waiting for applications': 'درخواستوں کا انتظار ہے',
  'Start hiring': 'بھرتی شروع کریں',
  'Hiring workspace': 'بھرتی کا ڈیش بورڈ',
  'Manage job postings': 'ملازمتوں کے اشتہارات دیکھیں',
  'Your open roles are listed. New applications will appear here for review.': 'آپ کی آسامیاں شائع ہو گئی ہیں۔ نئی درخواستیں جائزے کے لیے یہاں نظر آئیں گی۔',
  'Add the role, skills and closing date so applicants know what to expect.': 'عہدہ، ضروری مہارتیں اور آخری تاریخ شامل کریں۔',
  'Check the resume evidence and decide who moves to the next stage.': 'ریزیومے کے شواہد کی بنیاد پر خود اگلے مرحلے کا فیصلہ کریں۔',
  'Identify evidence gaps and practice interview questions before you apply.': 'درخواست دینے سے پہلے ریزیومے کی کمیاں تلاش کریں اور انٹرویو کے سوالات کی مشق کریں۔',
  'Received': 'موصول ہو گئی',
  'Choose an open role and submit your resume to get started.': 'کسی دستیاب آسامی کا انتخاب کر کے اپنا ریزیومے جمع کریں۔',
  'Ready for review': 'جائزے کے لیے تیار',
  'Readable files awaiting review': 'جائزے کی منتظر قابل مطالعہ فائلیں',
  'Open roles you bookmarked for later.': 'آپ کی محفوظ کردہ دستیاب آسامیاں۔',
  'Create, close, and manage active or archived postings.': 'ملازمتوں کے اشتہارات شائع کریں، بند کریں اور پرانے اشتہارات دیکھیں۔',
  'Most common skills in reviewed files': 'جائزہ شدہ فائلوں میں عام مہارتیں',
  'Forgot password?':'پاس ورڈ بھول گئے؟','Email code':'ای میل کوڈ','Send email code':'ای میل پر کوڈ بھیجیں',
  'Referral code (optional)':'ریفرل کوڈ (اختیاری)','Confirm password':'پاس ورڈ دوبارہ لکھیں',
  'Change email address':'ای میل پتہ بدلیں','Invite & earn':'دعوت دیں اور کریڈٹ پائیں','Copy code':'کوڈ کاپی کریں',
  'Copy invite link':'دعوتی لنک کاپی کریں','credits available':'دستیاب کریڈٹس','earned':'کمائے گئے','pending':'زیر التوا',
  'Passwords do not match.':'دونوں پاس ورڈ مختلف ہیں۔','Verify my email':'میری ای میل کی تصدیق کریں',
  'Enter your account email to receive a one-time code.':'عارضی کوڈ حاصل کرنے کے لیے اکاؤنٹ کا ای میل پتہ درج کریں۔',
  'If your account exists, check your inbox for a six-digit code. It expires in 10 minutes.':'اگر اکاؤنٹ موجود ہے تو چھ ہندسوں کا کوڈ ای میل میں دیکھیں۔ یہ دس منٹ کے لیے مؤثر ہے۔',
  'Email recovery is temporarily unavailable. Please contact your SmartHire administrator.':'فی الحال ای میل کے ذریعے پاس ورڈ بحال کرنے کی سہولت دستیاب نہیں۔ اپنے اسمارٹ ہائر کے منتظم سے رابطہ کریں۔',
  'Share your link or code. Earn 5 SmartHire credits when a new user signs up with it and verifies their email. Up to 10 rewards per month.':'اپنا لنک یا کوڈ شیئر کریں۔ نیا صارف اس کے ذریعے اکاؤنٹ بنا کر ای میل کی تصدیق کرے تو آپ کو پانچ کریڈٹس ملیں گے۔ ہر ماہ زیادہ سے زیادہ دس انعامات۔',
  'At your daily limit, redeem one credit for one extra SmartHire API call. Your provider still charges your own key.':'روزانہ کی حد پوری ہونے پر ایک کریڈٹ سے ایک اضافی کال کی اجازت مل سکتی ہے۔ فراہم کنندہ کی فیس آپ کی اپنی کلید پر لاگو ہوگی۔',
  'Rewards stay pending until email verification is available.':'ای میل کی تصدیق دستیاب ہونے تک انعام زیرِ التوا رہے گا۔',
  'Referral code applied.':'ریفرل کوڈ لگ گیا ہے۔','Use 1 credit':'ایک کریڈٹ استعمال کریں',
  'New password':'نیا پاس ورڈ','Set a new password':'نیا پاس ورڈ بنائیں','Reset your password':'پاس ورڈ تبدیل کریں',
  'Save new password':'نیا پاس ورڈ محفوظ کریں','Back to sign in':'سائن اِن پر واپس جائیں',
  "AI resume review": "اے آئی سے سی وی کا جائزہ",
  "Upload new resume": "نئی سی وی اپ لوڈ کریں",
  "Upload your resume": "اپنی سی وی اپ لوڈ کریں",
  "Resume studio": "سی وی اسٹوڈیو",
  "Build from notes": "نوٹس سے بنائیں",
  "Upload your resume or start with a few notes.": "سی وی اپ لوڈ کریں یا چند نوٹس سے آغاز کریں۔",
  "Choose a resume or drop it here": "سی وی منتخب کریں یا فائل یہاں چھوڑیں",
  "PDF or DOCX · Up to 5 MB": "پی ڈی ایف یا ورڈ، زیادہ سے زیادہ ۵ ایم بی",
  "Analyze your saved resume": "اپنی محفوظ سی وی کا جائزہ لیں",
  "Connect a provider to run AI analysis": "اے آئی تجزیے کے لیے اپنا فراہم کنندہ منسلک کریں",
  "Analyze resume": "سی وی کا تجزیہ کریں",
  "Replace and analyze": "فائل بدلیں اور تجزیہ کریں",
  "Private to your account. Saving alone never calls a provider.": "یہ فائل صرف آپ دیکھ سکتے ہیں۔ صرف محفوظ کرنے پر فائل فراہم کنندہ کو نہیں بھیجی جاتی۔",
  "Inside your report": "رپورٹ میں کیا ہے",
  "Score breakdown": "اسکور کی تفصیل",
  "See what earned points across five writing criteria.": "پانچ معیاروں پر تحریر کے نمبر اور ان کی وجہ دیکھیں۔",
  "Editable ATS resume": "قابلِ ترمیم اے ٹی ایس سی وی",
  "Review rewritten sections and export to Word or PDF.": "بہتر کیے گئے حصے دیکھیں اور ورڈ یا پی ڈی ایف میں ڈاؤن لوڈ کریں۔",
  "Practice questions based on your actual experience.": "اپنے تجربے سے متعلق سوالوں کی مشق کریں۔",
  "AI review and rewrite": "اے آئی سے جائزہ اور نئی تحریر",
  "Uses your personal API key. A rate limit may trigger one retry.": "آپ کی ذاتی اے پی آئی کی استعمال ہوگی۔ حد لگنے پر ایک بار پھر کوشش ہو سکتی ہے۔",
  "Send filtered resume text, job requirements and checklist findings to the provider above for this review. Contact filtering can miss details.": "جائزے کے لیے چھانا ہوا سی وی کا متن، ملازمت کی شرائط اور فائل کی جانچ کے نتائج اوپر دیے گئے فراہم کنندہ کو بھیجیں۔ کچھ رابطہ معلومات متن میں رہ سکتی ہیں۔",
  "I agree to potential provider charges.": "میں فراہم کنندہ کے ممکنہ اخراجات سے اتفاق کرتا ہوں۔",
  "Includes line edits, evidence gaps and interview practice. The editable resume is in English.": "اس میں تحریر کی اصلاح، ثبوت کی کمی اور انٹرویو کی مشق شامل ہیں۔ قابلِ ترمیم سی وی انگریزی میں ہے۔",
  "Reading your resume": "سی وی پڑھی جا رہی ہے",
  "Waiting for the AI report": "اے آئی رپورٹ کا انتظار ہے",
  "You can leave this page. Your report will appear automatically.": "آپ صفحہ چھوڑ سکتے ہیں۔ رپورٹ تیار ہوتے ہی نظر آئے گی۔",
  "Edit AI resume": "اے آئی کی بنائی سی وی میں ترمیم کریں",
  "Priority edits": "اہم اصلاحات",
  "Results and impact": "نتائج اور اثرات",
  "Project and work evidence": "پروجیکٹس اور کام کے ثبوت",
  "Skills and relevance": "مہارتیں اور مطابقت",
  "Writing and structure": "تحریر اور ترتیب",
  "Expand a criterion to see the evidence and suggested edit.": "ثبوت اور تجویز کردہ بہتری کے لیے متعلقہ معیار کھولیں۔",
  "Writing quality for this target. This is not a hiring prediction or an ATS pass rate.": "اسکور تحریر کے معیار کا ہے۔ اس سے ملازمت یا اے ٹی ایس میں کامیابی کی پیش گوئی نہیں ہوتی۔",
  "Evidence to add": "مزید درکار ثبوت",
  "File readability": "فائل کی پڑھنے میں آسانی",
  "These checks describe extracted text. Actual applicant tracking systems may read the file differently.": "یہ جانچ اخذ کردہ متن کی ہے۔ بھرتی کے مختلف نظام فائل کو مختلف انداز میں پڑھ سکتے ہیں۔",
  "Answer outline": "جواب کا خاکہ",
  "Follow-up": "اگلا سوال",
  "Details to confirm": "تصدیق طلب معلومات",
  "Project ideas": "پروجیکٹس کی تجاویز",
  "These are suggestions for future work. They are excluded from the resume.": "یہ آئندہ کام کی تجاویز ہیں۔ انہیں سی وی میں شامل نہیں کیا گیا۔",
  "Start with short notes. Review the AI draft and edit any section.": "مختصر نوٹس سے آغاز کریں۔ اے آئی کا مسودہ دیکھیں اور کسی بھی حصے میں ترمیم کریں۔",
  "Your details": "آپ کی معلومات",
  "Contact and links": "رابطہ اور لنکس",
  "Projects": "پروجیکٹس",
  "Write with AI": "اے آئی سے لکھوائیں",
  "Undo AI rewrite": "پچھلا مسودہ واپس لائیں",
  "API settings": "اے پی آئی کی ترتیبات",
  "Only your role and career notes are sent for writing. Leave contact details out of your notes.": "تحریر کے لیے صرف مطلوبہ عہدہ اور پیشہ ورانہ نوٹس بھیجے جاتے ہیں۔ نوٹس میں رابطے کی تفصیلات شامل نہ کریں۔",
  "Certifications and achievements": "اسناد اور کامیابیاں",
  "Achievements": "کامیابیاں",
  "Cover letter details": "کور لیٹر کی تفصیل",
  "Drafts stay in this tab until reload or sign-out. Download a copy to keep your work.": "صفحہ دوبارہ کھولنے یا سائن آؤٹ تک مسودہ اسی ٹیب میں رہے گا۔ محفوظ رکھنے کے لیے ڈاؤن لوڈ کریں۔",
  "Live preview": "فوری پیش نظارہ",
  "AI draft · Verify every fact before applying.": "اے آئی کا مسودہ۔ درخواست دینے سے پہلے ہر بات کی تصدیق کریں۔",
  "The report was incomplete or included unsupported evidence. No score was saved.": "رپورٹ نامکمل تھی یا اس میں غیر مصدقہ معلومات تھیں۔ اسکور محفوظ نہیں کیا گیا۔",
  "This replaces your private file and its report. Previous applications keep their submitted copies.": "اس سے آپ کی نجی فائل اور رپورٹ بدل جائیں گی۔ پچھلی درخواستوں میں جمع شدہ فائلیں برقرار رہیں گی۔",
  'Track open roles, review candidates, and prepare for interviews.': 'دستیاب نوکریاں اور درخواستیں دیکھیں، انٹرویو کی تیاری کریں۔',
  'Application review': 'درخواست کا جائزہ', 'application to review': 'درخواست کا جائزہ باقی ہے',
  'applications to review': 'درخواستوں کا جائزہ باقی ہے', 'You’re all caught up': 'تمام درخواستوں کا جائزہ مکمل ہے',
  'Review match details and decide who moves to the next stage.': 'مہارتوں اور شواہد کا جائزہ لیں اور اگلے مرحلے کا فیصلہ کریں۔',
  'Review candidates': 'درخواستیں دیکھیں', 'View all candidates': 'تمام امیدوار دیکھیں',
  'Average match': 'اوسط مطابقت', 'Across the workspace': 'تمام نوکریوں میں',
  'awaiting review': 'زیرِ جائزہ', 'Ready for interview prep': 'انٹرویو کی تیاری کے لیے منتخب',
  'Shortlisted now': 'موجودہ فہرست میں منتخب', 'Offers recorded': 'پیشکشیں درج ہوئیں',
  'Application activity': 'درخواستوں کا رجحان', 'Last 4 weeks': 'پچھلے چار ہفتے',
  'Last 2 weeks': 'پچھلے دو ہفتے', 'Last 7 days': 'پچھلے سات دن',
  'Top candidate skills': 'امیدواروں کی نمایاں مہارتیں', 'Most common matches across applications': 'درخواستوں میں سب سے زیادہ ملنے والی مہارتیں',
  'Recent candidates': 'حالیہ امیدوار', 'Latest applications across your job postings': 'آپ کی نوکریوں پر تازہ درخواستیں',
  'Applications per role': 'ہر نوکری کے لیے درخواستیں', 'Select a role to open its ranked list.': 'فہرست دیکھنے کے لیے نوکری منتخب کریں۔',
  'Match score': 'مطابقت', Status: 'حیثیت',
  Home: 'مرکزی صفحہ', 'Welcome,': 'خوش آمدید،', 'My dashboard': 'میرا ڈیش بورڈ',
  'Get your first resume review': 'اپنے سی وی کا پہلا جائزہ لیں',
  'Upload a PDF or DOCX for a writing score, practical edits and interview questions.': 'تحریر کا اسکور، بہتری کی تجاویز اور انٹرویو کے سوالات کے لیے پی ڈی ایف یا ورڈ فائل اپ لوڈ کریں۔',
  'Review your writing score and see which edits to make next.': 'تحریر کا اسکور اور بہتری کی اگلی تجاویز دیکھیں۔',
  'View my review': 'جائزہ دیکھیں', 'Check your resume file': 'سی وی کی فائل چیک کریں',
  'Open the upload details to see what went wrong and replace your file.': 'مسئلہ جاننے کے لیے تفصیل دیکھیں اور فائل تبدیل کریں۔',
  'Check file': 'فائل چیک کریں', 'Reviewing your resume': 'سی وی کا جائزہ جاری ہے',
  'Your review will appear here when it’s ready.': 'جائزہ مکمل ہوتے ہی یہاں نظر آئے گا۔',
  'View progress': 'پیش رفت دیکھیں', 'Your resume is saved': 'آپ کا سی وی محفوظ ہے',
  'Choose a job or start a general review of your saved file.': 'نوکری منتخب کریں یا محفوظ فائل کا عمومی جائزہ شروع کریں۔',
  'Review saved resume': 'محفوظ سی وی کا جائزہ لیں', 'Writing score': 'تحریر کا اسکور',
  'General resume review': 'سی وی کا عمومی جائزہ', 'Open roles': 'دستیاب نوکریاں',
  'Upcoming interviews': 'آنے والے انٹرویو', Applied: 'درخواست دی', Closes: 'آخری تاریخ',
  'Interview practice': 'انٹرویو کی مشق', 'Practice your answers': 'جوابات کی مشق کریں',
  'Rehearse a role-specific question and get feedback on your answer.': 'ملازمت سے متعلق سوال کا جواب دیں اور اس پر رائے لیں۔',
  'Start practice': 'مشق شروع کریں', 'Recent applications': 'حالیہ درخواستیں', 'View all': 'سب دیکھیں',
  'Track each application here after you apply.': 'درخواست دینے کے بعد اس کی پیش رفت یہاں دیکھیں۔',
  'You’ve applied to all current openings.': 'آپ تمام دستیاب نوکریوں کے لیے درخواست دے چکے ہیں۔',
  'There are no open roles today.': 'آج کوئی نوکری دستیاب نہیں۔', 'Career tools': 'کیرئیر کے وسائل',
  'applications scored': 'درخواستوں کا اسکور موجود ہے', 'View date breakdown': 'تاریخ وار تفصیل دیکھیں',
  total: 'کل', 'Dates (UTC)': 'تاریخیں (UTC)', Count: 'تعداد', View: 'دیکھیں',
  'All stages': 'تمام مراحل', 'Hiring stage': 'بھرتی کا مرحلہ',
  'New applications across all roles (UTC)': 'تمام نوکریوں پر نئی درخواستیں (UTC)',
  'Share of all applications · stages may overlap': 'تمام درخواستوں میں حصہ · ایک درخواست کئی مراحل میں شمار ہو سکتی ہے',
  'Offer letter': 'پیشکش کا خط', 'Interview completed': 'انٹرویو مکمل', 'Interview scheduled': 'انٹرویو طے ہے',
  'Action plan': 'عملی منصوبہ',
  'Private action plan': 'میرا نجی منصوبہ',
  'Improve your resume': 'ریزیومے بہتر بنائیں',
  'Prepare for interviews': 'انٹرویو کی تیاری کریں',
  'Download action plan': 'منصوبہ ڈاؤن لوڈ کریں',
  'Example to adapt': 'ترمیم کے لیے مثال',
  'Score history': 'پچھلے اسکور',
  'Workspace resume reviews': 'ادارے کی طرف سے ریزیومے کا جائزہ',
  'Optional full review': 'اختیاری تفصیلی جائزہ',
  'Covered by the workspace. No personal key required.': 'ادارہ اس جائزے کی سہولت دیتا ہے۔ ذاتی کلید درکار نہیں۔',
  'Tick each step as you finish. Progress is saved for this review only.': 'ہر کام مکمل ہونے پر نشان لگائیں۔ پیش رفت صرف اسی جائزے کے لیے محفوظ ہوگی۔',
  'Search models': 'ماڈل تلاش کریں',
  'Model': 'ماڈل',
  'Select a text model': 'ٹیکسٹ ماڈل منتخب کریں',
  'Load models': 'ماڈلز لوڈ کریں',
  'No matching models': 'کوئی ماڈل نہیں ملا',
  'Other · Enter a model ID': 'دیگر · ماڈل آئی ڈی درج کریں',
  'Custom model ID': 'ماڈل کی آئی ڈی',
  Reset: 'دوبارہ شروع کریں',
  'Sample data': 'نمونہ ڈیٹا',
  'Explore open roles and upload your PDF or DOCX resume.':
    'ملازمتیں دیکھیں اور پی ڈی ایف یا ورڈ میں اپنا سی وی اپ لوڈ کریں۔',
  'Get a private resume review': 'اپنے سی وی کا نجی جائزہ لیں',
  'Check your score, find gaps and practice interview questions before you apply.':
    'درخواست دینے سے پہلے اپنے نمبر اور کمزوریاں دیکھیں اور انٹرویو کی مشق کریں۔',
  'Review my resume': 'میرے سی وی کا جائزہ لیں',
  'Get a private review and prepare for interviews before you apply.':
    'درخواست دینے سے پہلے سی وی کا نجی جائزہ لیں اور انٹرویو کی تیاری کریں۔',
  'Review against': 'جائزے کا معیار',
  'General resume quality': 'سی وی کا عمومی معیار',
  'A role I specify': 'اپنا عہدہ منتخب کریں',
  'Drop a PDF or DOCX here · Maximum 5 MB': 'پی ڈی ایف یا ورڈ فائل یہاں ڈالیں، زیادہ سے زیادہ ۵ ایم بی',
  'What you’ll get': 'آپ کو کیا ملے گا؟',
  'A rating out of 100': '۱۰۰ میں سے آپ کے نمبر',
  'Specific edits': 'بہتری کی تجاویز',
  'An interview practice guide': 'انٹرویو کی مشق کے لیے رہنمائی',
  'See how your writing and examples contribute to your score. Choose a target to check job requirements.':
    'دیکھیں کہ آپ کی تحریر اور مثالوں سے نمبر کیسے بنتے ہیں۔ مطلوبہ ملازمت کے تقاضے بھی جانچیں۔',
  'Find missing details, weak bullets and examples worth highlighting.':
    'نامکمل تفصیلات، کمزور نکات اور نمایاں کرنے کے قابل مثالیں دیکھیں۔',
  'Rehearse questions, check suggested answer structures and download your guide.':
    'سوالات کی مشق کریں، جواب دینے کا طریقہ دیکھیں اور رہنما ڈاؤن لوڈ کریں۔',
  'Use fictional data. This demo keeps results only on this page.':
    'فرضی معلومات استعمال کریں۔ ڈیمو کے نتائج صرف اسی صفحے پر رہتے ہیں۔',
  'Review your progress and prepare for each role.': 'اپنی پیش رفت دیکھیں اور ہر ملازمت کی تیاری کریں۔',
  'Your applications will appear here': 'آپ کی درخواستیں یہاں نظر آئیں گی۔',
  'Upload a resume for a role to get a rating and interview practice.':
    'سی وی اپ لوڈ کرکے نمبر دیکھیں اور انٹرویو کی مشق کریں۔',
  'Search jobs': 'ملازمتیں تلاش کریں',
  'All locations': 'تمام مقامات',
  'All work arrangements': 'تمام طریقہ ہائے کار',
  'All employment types': 'ملازمت کی تمام اقسام',
  'Entry level': 'ابتدائی سطح',
  'All pages': 'تمام صفحات',
  'Application details': 'درخواست کی تفصیلات',
  'Submitted resume': 'جمع کردہ سی وی',
  'View application': 'درخواست دیکھیں',
  'View resume review': 'جائزہ دیکھیں',
  'Download resume': 'سی وی ڈاؤن لوڈ کریں',
  'See scoring breakdown': 'نمبروں کی تفصیل دیکھیں',
  'Edit in resume builder': 'سی وی میں ترمیم کریں',
  'Build a skills plan': 'مہارتوں کا منصوبہ بنائیں',
  'Create a single-column resume and a matching cover letter.':
    'ایک کالم کا سی وی اور درخواست کا خط تیار کریں۔',
  'Work and projects · one example per line': 'کام اور منصوبے، ہر سطر میں ایک مثال',
  'Use draft': 'مسودہ استعمال کریں',
  'Resume PDF': 'سی وی کی پی ڈی ایف',
  'Cover letter PDF': 'درخواست کی پی ڈی ایف',
  'Your skills, separated by commas': 'اپنی مہارتیں کومے سے الگ کریں',
  'Skills to develop': 'سیکھنے والی مہارتیں',
  'Download plan': 'منصوبہ ڈاؤن لوڈ کریں',
  'Manage your profile, privacy and plan.': 'اپنی پروفائل، رازداری اور رکنیت کا انتظام کریں۔',
  'Practice in private. Your answers are never shown to a recruiter.':
    'نجی طور پر مشق کریں۔ آپ کے جوابات ریکروٹر کو نہیں دکھائے جاتے۔',
  'Role & files': 'عہدہ اور فائلیں',
  'Job posting': 'ملازمت کا اشتہار',
  'Analyze files': 'فائلوں کا جائزہ لیں',
  'Side-by-side review': 'تقابلی جائزہ',
  'Open review': 'جائزہ کھولیں',
  'Evidence found': 'موجود شواہد',
  'To verify': 'تصدیق درکار',
  'Reviewer access': 'جائزہ لینے کی اجازت',
  'Shared with me': 'میرے ساتھ اشتراک',
  'Save limits': 'حدود محفوظ کریں',
  'Job listings': 'ملازمتوں کی فہرست',
  'Service usage': 'سروس کا استعمال',
  'Service readiness': 'سروس کی تیاری',
  'Full API review': 'مکمل API جائزہ',
  'Report language': 'رپورٹ کی زبان',
  'Open report': 'رپورٹ کھولیں',
  'Ask coach': 'رہنمائی لیں',
  'Compare monthly allowances': 'ماہانہ حدود کا موازنہ',
  'Hiring pipeline': 'بھرتی کے مراحل',
  'Listen to question': 'سوال سنیں',
  'Write with API': 'API سے لکھیں',
  'Resume DOCX': 'ریزیومے DOCX',
  'Cover letter DOCX': 'درخواست کا خط DOCX',
  'Today’s API usage': 'آج کا API استعمال',
  'AI budget': 'اے آئی کا بجٹ',
  'Open tickets': 'کھلی شکایات',
  'Find your next role.': 'اپنی اگلی ملازمت تلاش کریں۔',
  'Hire your next teammate.': 'اپنی ٹیم کے لیے بہترین ساتھی منتخب کریں۔',
  'Students and applicants': 'طلبہ اور امیدوار',
  Recruiters: 'بھرتی کرنے والے',
  'Explore jobs, get resume feedback and practice for interviews.':
    'ملازمت تلاش کریں، سی وی پر رائے لیں اور انٹرویو کی مشق کریں۔',
  'Post jobs, review applications and manage your shortlist.':
    'ملازمت کا اشتہار دیں، درخواستیں دیکھیں اور امیدوار منتخب کریں۔',
  'Sign in to SmartHire': 'اسمارٹ ہائر میں سائن ان کریں',
  'Your account opens your workspace automatically.': 'سائن ان کرنے پر آپ کا اپنا ڈیش بورڈ کھلے گا۔',
  'Email address': 'ای میل',
  Password: 'پاس ورڈ',
  'Sign in': 'سائن ان',
  'New to SmartHire?': 'پہلی بار یہاں آئے ہیں؟',
  'Create an account': 'اکاؤنٹ بنائیں',
  'Explore with sample data': 'مثالی ڈیٹا کے ساتھ آزمائیں',
  'Applicant demo': 'امیدوار کا ڈیمو',
  'Recruiter demo': 'ریکروٹر کا ڈیمو',
  'Full review': 'مکمل جائزہ',
  'ATS check': 'اے ٹی ایس چیک',
  'Rewrite bullets': 'نکات بہتر کریں',
  'Self-introduction': 'اپنا تعارف',
  'Answer language': 'جواب کی زبان',
  'Review with': 'جائزہ لینے کا طریقہ',
  'Practice these questions': 'ان سوالات کی مشق کریں',
  'Download feedback': 'فیڈبیک ڈاؤن لوڈ کریں',
  'ATS readability': 'اے ٹی ایس کے لیے متن کی جانچ',
  'In work examples': 'کام کی مثالوں میں موجود',
  'Listed without examples': 'مثال کے بغیر درج',
  'Not found in the text': 'متن میں نہیں ملا',
  'Administrator demo': 'منتظم کا ڈیمو',
  'Download application source': 'ایپ کا سورس کوڈ ڈاؤن لوڈ کریں',
  'Privacy & terms': 'رازداری اور شرائط',
  'Create your account': 'اپنا اکاؤنٹ بنائیں',
  'Account type': 'اکاؤنٹ کی قسم',
  Recruiter: 'ریکروٹر',
  Applicant: 'امیدوار',
  'Full name': 'پورا نام',
  'Use at least 12 characters.': 'کم از کم ۱۲ حروف لکھیں۔',
  'Create account': 'اکاؤنٹ بنائیں',
  'Already registered?': 'پہلے سے اکاؤنٹ ہے؟',
  'Recruiter invitation code': 'ریکروٹر کا دعوتی کوڈ',
  'Sign out': 'سائن آؤٹ',
  'Exit demo': 'ڈیمو بند کریں',
  'Sample workspace': 'نمونہ',
  'Quick search': 'فوری تلاش',
  'Applicant workspace': 'امیدوار کا ڈیش بورڈ',
  'Recruiter workspace': 'ریکروٹر کا ڈیش بورڈ',
  'Administrator workspace': 'منتظم کا ڈیش بورڈ',
  'My resume': 'میرا سی وی',
  'Browse jobs': 'ملازمتیں تلاش کریں',
  'My applications': 'میری درخواستیں',
  'Resume builder': 'سی وی بنائیں',
  'Career plan': 'کیریئر کا منصوبہ',
  'Mock interview': 'انٹرویو کی مشق',
  'Saved jobs': 'محفوظ ملازمتیں',
  Settings: 'ترتیبات',
  Overview: 'جائزہ',
  'Job postings': 'اشتہارات',
  Candidates: 'امیدوار',
  Interviews: 'انٹرویوز',
  'Compare resumes': 'سی وی کا موازنہ',
  'Hiring team': 'بھرتی کی ٹیم',
  Administration: 'انتظامیہ',
  Accounts: 'اکاؤنٹس',
  'Job moderation': 'اشتہارات کی جانچ',
  Complaints: 'شکایات',
  'Activity log': 'سرگرمیوں کا ریکارڈ',
  'Hiring overview': 'بھرتی کا جائزہ',
  'Post a job': 'اشتہار دیں',
  'Job title': 'عہدہ',
  Team: 'ٹیم',
  'Required skills': 'مطلوبہ مہارتیں',
  'Job description': 'ملازمت کی تفصیل',
  'Draft description & skills': 'تفصیل اور مہارتوں کا مسودہ بنائیں',
  'Post job': 'اشتہار شائع کریں',
  Open: 'دستیاب',
  Closed: 'بند',
  'Upload resume': 'سی وی اپ لوڈ کریں',
  Resume: 'سی وی',
  'Apply now': 'درخواست دیں',
  'Submit application': 'درخواست جمع کریں',
  Save: 'محفوظ کریں',
  Saved: 'محفوظ',
  Report: 'رپورٹ کریں',
  'Use sample resume': 'نمونہ استعمال کریں',
  'Save and review': 'محفوظ اور جائزہ لیں',
  'Save only': 'صرف محفوظ کریں',
  'Review resume': 'سی وی کا جائزہ لیں',
  'Resume rating': 'سی وی کے نمبر',
  'Role match': 'ملازمت سے مطابقت',
  'Start interview practice': 'انٹرویو کی مشق شروع کریں',
  'Interview prep': 'انٹرویو کی تیاری',
  'Resume review': 'سی وی کا جائزہ',
  'How to improve your resume': 'اپنا سی وی کیسے بہتر بنائیں',
  'Review another resume': 'دوسرا سی وی دیکھیں',
  'Download guide': 'رہنما ڈاؤن لوڈ کریں',
  'Answer guidance': 'جواب کے لیے رہنمائی',
  'Mark as practiced': 'مشق مکمل ہوئی',
  'Start mock interview': 'انٹرویو شروع کریں',
  'Choose a role': 'عہدہ منتخب کریں',
  'Interview for': 'ملازمت',
  'Custom role': 'اپنا عہدہ',
  'Focus skill': 'خاص مہارت',
  'Your answer': 'آپ کا جواب',
  'Review answer': 'جواب کا جائزہ',
  'Next question': 'اگلا سوال',
  'View report': 'رپورٹ دیکھیں',
  'Download report': 'رپورٹ ڈاؤن لوڈ کریں',
  'End session': 'مشق ختم کریں',
  'Practice tips': 'مشق کے لیے تجاویز',
  'How it works': 'طریقہ کار',
  'Your experience': 'آپ کا تجربہ',
  'Load example': 'نمونہ دیکھیں',
  'Email or phone': 'ای میل یا فون',
  'Target role': 'مطلوبہ عہدہ',
  Company: 'کمپنی',
  Skills: 'مہارتیں',
  'Professional summary': 'پیشہ ورانہ تعارف',
  Education: 'تعلیم',
  'Why this company?': 'یہ کمپنی کیوں؟',
  'Create drafts': 'مسودے بنائیں',
  'Document preview': 'دستاویز کا پیش منظر',
  'Cover letter': 'درخواست کا خط',
  'Suggested rewrites': 'بہتر الفاظ کی تجاویز',
  'Job recommendations': 'موزوں ملازمتیں',
  'Find matching jobs': 'متعلقہ ملازمتیں تلاش کریں',
  'Check resume': 'سی وی چیک کریں',
  'Preview extracted text': 'متن دیکھیں',
  'Build plan': 'منصوبہ بنائیں',
  '90-day roadmap': '۹۰ دن کا منصوبہ',
  'Schedule & notes': 'وقت اور نوٹس',
  'Interview guide': 'انٹرویو کی رہنمائی',
  'Interview preparation': 'انٹرویو کی تیاری',
  'Resume coach': 'ریزیومے کی رہنمائی',
  'Open in Resume coach': 'ریزیومے کی رہنمائی کھولیں',
  'Ask questions about this submission privately.': 'اس درخواست کے بارے میں نجی طور پر سوال پوچھیں۔',
  'Ask about your resume (optional)': 'اپنے ریزیومے کے بارے میں پوچھیں (اختیاری)',
  'SmartHire answers from your review automatically. Leave out contact details.': 'SmartHire آپ کے جائزے کی بنیاد پر خود جواب دے گا۔ رابطے کی تفصیلات شامل نہ کریں۔',
  'Ask SmartHire': 'SmartHire سے پوچھیں',
  'Improve my resume': 'ریزیومے کو بہتر بنائیں',
  'Find skill gaps': 'مہارتوں کا جائزہ لیں',
  'Practice interview': 'انٹرویو کی مشق کریں',
  'Copy prompt': 'پیغام کاپی کریں',
  'View prompt': 'پیغام دیکھیں',
  'Cancel question': 'سوال منسوخ کریں',
  'New question': 'نیا سوال',
  'Check now': 'ابھی چیک کریں',
  'Guide ready': 'رہنمائی تیار ہے',
  'Save evaluation': 'جائزہ محفوظ کریں',
  'Private note': 'نجی نوٹ',
  'Save note': 'نوٹ محفوظ کریں',
  'Interview scheduling': 'انٹرویو کا وقت',
  'Schedule interview': 'انٹرویو طے کریں',
  'Evaluation history': 'پچھلے جائزے',
  'In review': 'زیر جائزہ',
  Shortlisted: 'منتخب',
  'On hold': 'زیر التوا',
  Rejected: 'مسترد',
  'Application timeline': 'درخواست کی تاریخ',
  'My profile': 'میری پروفائل',
  'Company profile': 'کمپنی کا تعارف',
  'Profile completion': 'پروفائل کی تکمیل',
  'Save profile': 'پروفائل محفوظ کریں',
  'Account security': 'اکاؤنٹ کی حفاظت',
  Location: 'مقام',
  'Help & complaints': 'مدد اور شکایات',
  'Send request': 'درخواست بھیجیں',
  'Delete account': 'اکاؤنٹ حذف کریں',
  Cancel: 'منسوخ',
  Done: 'مکمل',
  'Changes kept in this tab. Create drafts to refresh the preview.': 'تبدیلیاں اسی ٹیب میں محفوظ ہیں۔ نیا پیش منظر دیکھنے کے لیے ڈرافٹ بنائیں۔',
  'Drafts stay in this tab until you reload or sign out.': 'صفحہ ریفریش کرنے یا سائن آؤٹ کرنے تک ڈرافٹ اس ٹیب میں محفوظ رہے گا۔',
  'AI workspace':'اے آئی جوابات', 'SmartHire checklist':'اسمارٹ ہائر چیک لسٹ',
  'Example phrasing':'نمونہ جملہ', 'Ask about your resume':'سی وی کے بارے میں پوچھیں',
  'Test your connection':'کنکشن کی جانچ', 'Test API':'اے پی آئی آزمائیں',
  'Add API key':'اے پی آئی کلید شامل کریں', 'Manage API key':'کلید کی سیٹنگز',
  'Get answers here with your own API key':'اپنی اے پی آئی کلید سے یہاں جواب پائیں',
  'Next interview':'اگلا انٹرویو', 'View interview':'انٹرویو دیکھیں',
  'See scoring breakdown':'اسکور کی تفصیل', 'Check now':'ابھی چیک کریں',
  'Jobs':'نوکریاں', 'Resume':'سی وی', 'Applications':'درخواستیں', 'Practice':'مشق',
  'All jobs':'تمام نوکریاں', 'More filters':'مزید فلٹر', 'Replace file':'فائل بدلیں',
  'File options':'فائل کے اختیارات', 'Writing quality':'تحریر کا معیار', 'Skills found':'موجود ہنر',
  'ATS checks':'اے ٹی ایس جانچ', 'Private review':'نجی جائزہ', 'Review':'جائزہ',
  'Edit my resume':'سی وی میں ترمیم کریں', 'Change target':'ہدف بدلیں', 'Ask coach':'سوال پوچھیں',
  'Other review options':'جائزے کے دیگر طریقے', 'Quick guide · private':'نجی رہنمائی',
  'Get answer here':'یہیں جواب حاصل کریں', 'Remove':'ہٹائیں','Download':'ڈاؤن لوڈ',
  'First improvement':'پہلی تجویز', 'More suggestions':'مزید تجاویز', 'Interview':'انٹرویو',
  'Test passed':'ٹیسٹ کامیاب', 'Test failed':'ٹیسٹ ناکام', 'Saved · untested':'محفوظ، ٹیسٹ باقی',
  'Find a role that fits your skills and save it for later.':'اپنی مہارت کے مطابق نوکری تلاش اور محفوظ کریں۔',
  Notifications: 'اطلاعات',
};
let urdu = false;
try {
  urdu = localStorage.getItem('sh-locale') === 'ur';
  document.documentElement.dataset.theme = localStorage.getItem('sh-theme') || 'day';
} catch {}
const originals = new WeakMap();
function localize(root) {
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walk.nextNode())) {
    if (
      node.parentElement.closest(
        'pre,textarea,script,style,code,[translate=no],.fb-text,.sh-paper,.job-description,.person,.tag,.sh-record pre,[data-rc-prompt],.rc-panel [dir=auto]',
      )
    )
      continue;
    const current = node.nodeValue.trim();
    if (urdu && Object.hasOwn(translations, current)) {
      originals.set(node, node.nodeValue);
      node.nodeValue = node.nodeValue.replace(current, translations[current]);
    } else if (!urdu && originals.has(node)) {
      node.nodeValue = originals.get(node);
      originals.delete(node);
    }
  }
}
function applyLocale() {
  document.documentElement.lang = urdu ? 'ur' : 'en';
  document.documentElement.dir = urdu ? 'rtl' : 'ltr';
  localize(document.body);
  if ($sh('.sh-find input'))
    $sh('.sh-find input').placeholder = urdu ? 'ملازمتیں تلاش کریں' : 'Search by title, skill or company';
  document.querySelectorAll('[data-tool=language]').forEach((b) => (b.textContent = urdu ? 'EN' : 'اردو'));
}
applyLocale();
new MutationObserver((records) => {
  if (urdu)
    for (const record of records) for (const node of record.addedNodes) if (node.nodeType === 1) localize(node);
}).observe(document.body, { childList: true, subtree: true });
toolHandlers.language = () => {
  urdu = !urdu;
  applyLocale();
  try {
    localStorage.setItem('sh-locale', urdu ? 'ur' : 'en');
  } catch {}
};
toolHandlers.theme = () => {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === 'night' ? 'day' : 'night';
  document
    .querySelectorAll('[data-tool=theme]')
    .forEach((b) => (b.innerHTML = icon(root.dataset.theme === 'night' ? 'sun' : 'moon-stars')));
  drawChart();
  try {
    localStorage.setItem('sh-theme', root.dataset.theme);
  } catch {}
};

toolHandlers.navigation = () =>
  box(
    'All pages',
    '',
    `<nav class="sh-all-pages">${currentNav()
      .map(
        ([key, label, glyph]) =>
          `<a class="nav-link ${currentPage()[0] === key ? 'active' : ''}" href="#${key}">${icon(glyph)}${label}</a>`,
      )
      .join('')}</nav>`,
  );
document.addEventListener('click', (event) => {
  if (event.target.closest('.sh-all-pages a')) dialog.close();
});
toolHandlers['result-section'] = (name) => {
  if (!currentPrivateCandidate()) return;
  privatePractice = name === 'interview';
  privateResult.section = name;
  render();
  $sh('.result-tabs [aria-pressed=true]')?.focus({preventScroll:true});
};
toolHandlers['from-review'] = () => {
  const c = currentPrivateCandidate(),
    p = c.profile;
  if(c.studio)return importStudio(c);
  const load = () => {
    writerDraft = null;
    writer = {
      fields: {
        name: p.name || sessionInfo.user?.name,
        contact: [...(p.emails || []), ...(p.phones || [])].join(' · ') || sessionInfo.user?.email,
        skills: [...new Set([...(p.skills || []), ...c.skills])].join(', ').slice(0, 1000),
        target: c.jobTitle === 'General resume review' ? '' : c.jobTitle,
        work: [...(p.experience || []), ...(p.projects || [])].join('\n').slice(0, 4500),
        education: (p.education || []).join(', ').slice(0, 1000),
      },
    };
    go('builder');
    notify('Check the extracted details before creating your drafts.');
  };
  if (writer || writerDraft) {
    box(
      'Replace current draft?',
      'The builder already has a draft. Your uploaded file stays unchanged.',
      '',
      button('Keep draft', 'close') + tool('Import resume', 'import-draft', '', 'btn primary'),
    );
    toolHandlers['import-draft'] = () => {
      dialog.close();
      load();
    };
  } else load();
};
toolHandlers['from-gaps'] = () => {
  const c = currentPrivateCandidate();
  planned = {
    target: c.jobTitle === 'General resume review' ? '' : c.jobTitle,
    skills: (c.missing?.length ? c.missing : c.skills).join(', '),
  };
  go('career');
  window.addEventListener(
    'hashchange',
    () => {
      const form = $sh('[data-sh=roadmap]');
      if (!form) return;
      if (planned.skills && planned.target) form.requestSubmit();
      form.scrollIntoView({ block: 'center' });
    },
    { once: true },
  );
};
const jobQuery = { term: '', mode: '', type: '' };
function openingFilters() {
  return `<div class="sh-find"><label>${icon('search')}<input type="search" aria-label="Search jobs" placeholder="${urdu ? 'ملازمتیں تلاش کریں' : 'Search by title, skill or company'}" value="${e(jobQuery.term)}" name="term"></label>
    <select name="mode" aria-label="Work arrangement">${option('', 'All work arrangements', jobQuery.mode)}${['Remote', 'Hybrid', 'On-site'].map((i) => option(i, i, jobQuery.mode)).join('')}</select>
    <select name="type" aria-label="Employment type">${option('', 'All employment types', jobQuery.type)}${['Full-time', 'Part-time', 'Contract', 'Internship'].map((i) => option(i, i, jobQuery.type)).join('')}</select>
    ${tool('Reset', 'reset-query', '', 'text-button')}</div><div class="sh-none" hidden>${empty('No matching jobs', 'Try a different keyword or clear filters.')}</div>`;
}
function filterOpenings() {
  let count = 0;
  for (const el of document.querySelectorAll('.jobs-grid [data-opening]')) {
    const j = getJob(el.dataset.opening);
    const company = state.hub.companies[j.id];
    const haystack = [j.title, j.team, j.description, ...j.skills, company?.company, company?.location]
      .join(' ')
      .toLowerCase();
    el.hidden = !(
      haystack.includes(jobQuery.term.trim().toLowerCase()) &&
      (!jobQuery.type || jobQuery.type === j.type) &&
      (!jobQuery.mode || jobQuery.mode === j.mode)
    );
    if (!el.hidden) count++;
  }
  if ($sh('.sh-none')) $sh('.sh-none').hidden = !!count;
}
document.addEventListener('input', (ev) => {
  if (ev.target.closest('.sh-find')) {
    jobQuery[ev.target.name] = ev.target.value;
    filterOpenings();
  }
});
toolHandlers['reset-query'] = () => {
  Object.assign(jobQuery, { term: '', mode: '', type: '' });
  render();
};
