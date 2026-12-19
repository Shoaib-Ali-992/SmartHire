// The key goes from this password field to a same-origin POST. No browser storage.
function personalSettings(config) {
  if (!config) return '';
  const {active, options} = config;
  const list = 'models-' + Math.random().toString(36).slice(2);
  return `<div class="pa-settings">
    ${active ? `<div class="pa-active"><strong>${e(options[active.provider])} · ${e(active.model)}</strong>
      ${tool('Remove key','pa-remove','','text-button',active.revision)}</div>` : ''}
    <details><summary>${active ? 'Change provider, model or key' : 'Use my API key · Get answers here'}</summary>
      <form data-sh="pa-connect" autocomplete="off" class="pa-form">
        <p>Choose a provider you trust. Use a restricted API key with a spending limit where available. A chat subscription or password cannot be used here.</p>
        <div class="coach-selects">
          ${selectBox('Provider','service',Object.entries(options),active?.provider || 'openai')}
          ${field('API key','credential','','password','autocomplete="new-password" minlength="12" maxlength="1024" required spellcheck="false" placeholder="Paste your provider key"')}
        </div>
        <div class="pa-model">
          ${field('Text model ID','model',active?.model || '','text',`list="${list}" maxlength="160" required autocomplete="off" spellcheck="false" placeholder="Load models or enter the exact ID"`)}
          ${tool('Load models','pa-models','arrow-repeat')}
        </div>
        <datalist id="${list}"></datalist>
        <small data-pa-info role="status">Load models sends the key to the selected provider without your document. You can also enter a model ID manually.</small>
        <p class="form-error" role="alert" hidden></p>
        <div class="rc-submit"><small>SmartHire encrypts one key per sign-in. Remove it here or sign out to delete it. Saving a key does not run a review.</small>
          <button type="submit" class="btn primary">Use for this session</button></div>
      </form>
    </details>
  </div>`;
}
function clearModels(form) {
  form.querySelector('datalist').replaceChildren();
  form.querySelector('[data-pa-info]').textContent = 'Load models or enter a text model ID from this provider.';
  formError(form, '');
}
document.addEventListener('change', ({target}) => {
  if (target.name !== 'service' || target.form?.dataset.sh !== 'pa-connect') return;
  target.form.elements.credential.value = '';
  target.form.elements.model.value = '';
  clearModels(target.form);
});
document.addEventListener('input', ({target}) => {
  if (target.name === 'credential' && target.form?.dataset.sh === 'pa-connect') clearModels(target.form);
});
toolHandlers['pa-models'] = async (_,btn) => {
  const form = btn.form;
  const {credential, service, model} = form.elements;
  if (!credential.reportValidity()) return;
  const key = credential.value.trim(), provider = service.value;
  const info = form.querySelector('[data-pa-info]');
  info.textContent = 'Looking up models…';
  try {
    const data = await post('/personal-ai', {action:'models', key, provider});
    if (!form.isConnected || service.value !== provider || credential.value.trim() !== key) return;
    form.querySelector('datalist').replaceChildren(...data.models.map(id => new Option(id,id)));
    info.textContent = data.models.length ? 'Choose a text model from the list or type its ID. Some models may not support text.' : 'No list available. Enter a text model ID manually.';
    model.focus();
    model.showPicker?.();
  } catch (err) {
    if (err.name !== 'NotAllowedError') info.textContent = err.message + ' You can enter a model ID manually.';
  }
};
async function refreshPersonal(el, message) {
  const node = el.closest('[data-report]');
  if (node) {
    node.reportKey = '';
    await syncReviewChat(true);
  } else if (el.isConnected) await loadAiPanel();
  notify(message);
}
formHandlers['pa-connect'] = async ({service,credential,model}, _, form) => {
  const key = credential.trim();
  form.elements.credential.value = '';
  await post('/personal-ai',{action:'connect',provider:service,key,model});
  await refreshPersonal(form, 'Key saved for this sign-in. Send a question to use it.');
};
toolHandlers['pa-remove'] = async (revision,btn) => {
  await post('/personal-ai',{action:'remove',revision});
  await refreshPersonal(btn,'Session key removed. Saved answers stay in your workspace.');
};
function directForm(data, applicant) {
  const {options, active} = data.personal;
  const provider = options[active.provider];
  const task = applicant ? coachTasks[privatePractice ? 'practice' : 'full'][1] :
    'Prepare six interview questions for this role. Include follow-ups, sample answers and what to listen for.';
  const follow = data.results[0]?.mode === 'personal' && data.results[0].provider === active.provider;
  return `<form data-sh="pa-ask" class="pa-form" data-revision="${e(active.revision)}" data-version="${e(data.version)}">
    ${applicant ? coachChoices() : ''}
    ${field(applicant ? 'Ask about your resume' : 'Job interview guide','question',follow ? '' : task,'area',
      'required maxlength="740" dir="auto" rows="3" placeholder="Choose a topic or ask a question"')}
    ${languageField()}
    <label class="pa-consent"><input type="checkbox" required name="consent">
      <span>Send ${applicant ? 'my question, filtered resume text, target, checks and last reply if from this provider' :
      'the job requirements and my question'} to ${e(provider)} using my key. Provider charges may apply.
      ${applicant ? 'Contact filtering can miss details.' : 'Keep applicant details out of the question.'}
      ${active.provider === 'openrouter' ? 'OpenRouter may forward this to a downstream provider.' : ''}</span></label>
    <p class="form-error" role="alert" hidden></p>
    <button type="submit" class="btn primary">Get answer here</button>
  </form>`;
}
formHandlers['pa-ask'] = async (_,id,form) => {
  const node = form.closest('[data-report]');
  const {revision,version} = form.dataset;
  const question = coachQuestion(form);
  if (!question) throw Error('Enter a question.');
  const path = node.dataset.report.replace('/ai-report/', '/personal-ai/');
  await post(path,{question,revision,version,consent:form.elements.consent.checked});
  if (node.isConnected) await syncReviewChat(true);
};

function personalAction(topic) {
  return !demo && sessionInfo.personalAI ?
    tool(topic === 'mock' ? 'Generate with my API key' : 'Review with my API key','pa-practice','stars','btn secondary',topic) : '';
}
toolHandlers['pa-practice'] = async (topic, btn) => {
  let title, prompt;
  if (topic === 'mock') {
    const data = Object.fromEntries(new FormData($sh('[data-sh=start-mock]')));
    const job = getJob(data.job);
    title = job?.title || data.title.trim();
    if (!title) throw Error('Choose a role above or enter a custom job title.');
    prompt = [coachTasks.practice[1], 'Start each main question with Q> on a separate line.',
      JSON.stringify({title, focus:data.skill, skills:job?.skills})].join('\n');
  } else if (topic === 'ats') {
    const {preview, ...checks} = btn.closest('#ats-output').assessment;
    prompt = 'Explain these ATS checks. Suggest fixes based only on the checklist and keywords.\n' + JSON.stringify(checks);
  } else {
    const round = practiceSession?.rounds.at(-1);
    if (!round) return;
    prompt = 'Coach my interview answer. Identify one strength and a missing detail. Use my own facts for a better answer and ask one follow-up.\n' +
      JSON.stringify({role:practiceSession.title, question:round.question, answer:round.answer});
  }
  const {active,options} = await api('/personal-ai');
  if (!btn.isConnected) return;
  if (!active) return box('Use your API key','Add a key in AI workspace, then return here.',
    '<a class="btn primary" href="#ai-work" data-rc-work>AI workspace</a>');
  box('Review with ' + options[active.provider], active.model,
    shForm('pa-preview', field('Edit before sending','question',prompt,'area','required dir="auto" rows="7" maxlength="6900"') +
    languageField() + '<label class="pa-consent"><input name="consent" type="checkbox" required>Send this text using my key. Provider charges may apply. SmartHire will display this answer without saving it.</label>', 'Get answer here', active.revision));
  dialog.querySelector('[data-sh=pa-preview]').practiceTitle = title;
};
formHandlers['pa-preview'] = async (data,revision,form) => {
  const question = [data.question,answerLanguage(data.replyLanguage)].filter(Boolean).join('\n');
  const result = await post('/personal-ai/practice',{revision,question,consent:form.elements.consent.checked});
  if (!form.isConnected || !dialog.open) return;
  const practice = form.practiceTitle && result.questions.length;
  box('AI feedback','Check the details before using this answer.',
    '<div class="ai-text" dir="auto">' + e(result.answer) + '</div>' +
    (practice ? tool('Practice these questions','pa-start','mic','btn primary') : ''));
  if (practice) dialog.querySelector('[data-tool=pa-start]').practice = {title:form.practiceTitle,questions:result.questions};
};
toolHandlers['pa-start'] = (_,btn) => {
  dialog.close();
  startPractice(btn.practice.title,btn.practice.questions,false,true);
};
