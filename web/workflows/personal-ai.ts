// State labels only. A different session credential always needs a fresh test.
let activeKey, keyRevision, keyTest = '', keyLookup;
function showKeyStatus(config) {
  if (config) {
    activeKey = config.active;
    keyLookup = null;
    const revision = config.active?.revision || null;
    if (revision !== keyRevision) keyTest = '';
    keyRevision = revision;
  } else if (keyRevision === undefined && !keyLookup && currentPage()[0] !== 'api-key' && sessionInfo.personalAI) {
    const lookup = keyLookup = {};
    api('/personal-ai').then(info => {
      if (lookup === keyLookup && !leaving) showKeyStatus(info);
    }).catch(() => { if (keyLookup === lookup) keyLookup = null; });
  }
  const batch=document.querySelector('[data-batch-provider]');
  if(batch && keyRevision!==undefined && batch.dataset.revision!==(keyRevision||'')){
    batch.dataset.revision=keyRevision||'';
    batch.innerHTML=providerLink({active:activeKey,options:{}});
    batch.closest('form').elements.consent.checked=false;
  }
  setAutomatic(activeKey);
  const label = keyRevision ? (keyTest || 'Saved · untested') : '';
  document.querySelectorAll('[data-key-state]').forEach(node => {
    node.replaceChildren();
    node.dataset.state = !keyRevision ? '' : keyTest === 'Test passed' ? 'pass' : keyTest ? 'fail' : 'saved';
    if (label) {
      const span = document.createElement('span');
      span.textContent = label;
      node.append(span);
    }
  });
}
function providerLink(config) {
  if (!config) return '';
  const active = config.active;
  return `<div class="provider-link"><div>${icon('key')} <strong>${active ?
    `${e(config.options[active.provider]||active.provider)} · <bdi>${e(active.model)}</bdi>` : 'Get answers here with your own API key'}</strong></div>
    <a href="#api-key" class="btn secondary" data-rc-work>${active ? 'Manage API key' : 'Add API key'} ${icon('arrow-right')}</a></div>`;
}
// The key goes from this password field to a same-origin POST. No browser storage.
suitePages['api-key'] = () => intro('API Key',
  'Connect your own AI provider for this sign-in. Your key is never shared with other accounts.', aiRefresh()) +
  '<div class="pa-page">' + aiShell() + '</div>';

function apiTest(config) {
  const {active,options,testQuestion} = config;
  return `<div class="pa-test">
    <h3>Test your connection <span data-key-state></span></h3>
    <p>${e(testQuestion)}</p>
    <small>Test API sends this sample question to ${e(options[active.provider])} using your saved key. No resume is sent. Provider charges may apply.</small>
    ${tool('Test API','pa-test','play-circle','btn primary',active.revision)}
    <div data-pa-result role="status" hidden></div>
    ${role === 'admin' ? '<small>This test is private. It does not change server credentials or other users’ settings.</small>' :
      role === 'applicant' ? '<a class="text-button" href="#resume">Open my resume →</a>' : '<a class="text-button" href="#candidates">Open candidates →</a>'}
  </div>`;
}
toolHandlers['pa-test'] = async (revision, btn) => {
  const result = btn.closest('.pa-test').querySelector('[data-pa-result]');
  result.hidden = false;
  result.textContent = 'Waiting for a response from your provider…';
  try {
    const response = await post('/personal-ai/test', {revision, consent:true});
    if (keyRevision === revision) { keyTest = "Test passed"; showKeyStatus(); }
    result.innerHTML = `<strong>API test passed · ${e(response.model)}</strong>${feedbackView.render(response.answer)}`;
  } catch (error) {
    if (keyRevision === revision) { keyTest = "Test failed"; showKeyStatus(); }
    result.innerHTML = `<strong>API test failed</strong><p class="form-error">${e(error.message)}</p>`;
  }
};
function personalSettings(config, expanded = false) {
  if (!config) return '';
  const {active, options} = config;

  return `<div class="pa-settings">
    ${active ? `<div class="pa-active"><strong>${e(options[active.provider])} · ${e(active.model)}</strong>
      ${tool('Remove key','pa-remove','','text-button',active.revision)}</div>` : ''}
    ${active && expanded ? apiAllowance(config.usage)+rewardBoost(config)+apiTest(config) : ''}
    <details ${expanded && !active ? 'open' : ''}><summary>${active ? 'Change provider, model or key' : 'Use my API key · Get answers here'}</summary>
      <form data-sh="pa-connect" autocomplete="off" class="pa-form">
        <p>Choose a provider you trust. Use a restricted API key with a spending limit where available. A chat subscription or password cannot be used here.</p>
        <div class="coach-selects">
          ${selectBox('Provider','service',Object.entries(options),active?.provider || 'gemini')}
          ${field('API key','credential','','password','autocomplete="new-password" minlength="12" maxlength="1024" required spellcheck="false" placeholder="Paste your provider key"')}
        </div>
        ${modelPicker(active)}
        <details class="budget-options"><summary>Usage limits & cost estimates</summary>
        ${field('Maximum calls per day (UTC)','dayLimit',config.usage?.base || 20,'number','min="1" max="200" required')}
        <div class="coach-selects">${field('Input USD / 1M tokens','inputPrice','','number','step="any" min="0" max="10000"')}
        ${field('Output USD / 1M tokens','outputPrice','','number','step="any" min="0" max="10000"')}</div>
        <small>Optional prices from your model provider. Usage counts attempts across your account. Set a billing cap with the provider too.</small></details>
        <p class="form-error" role="alert" hidden></p>
        <div class="rc-submit"><small>SmartHire encrypts one key per sign-in. Remove it here or sign out to delete it. Saving a key does not run a review.</small>
          <button type="submit" class="btn primary">Use for this session</button></div>
      </form>
    </details>
  </div>`;
}
// The offline catalog never transmits a credential. Only an explicit lookup uses the key.
const modelManual = '__custom__';
const pickerLists = new WeakMap();
function modelOptions(ids, selected, filter='') {
  const matches=ids.filter(id=>id.toLowerCase().includes(filter.toLowerCase()));
  if(!filter && selected && selected!==modelManual && !matches.includes(selected)) matches.unshift(selected);
  return option('', matches.length ? 'Select a text model' : 'No matching models', selected) +
    matches.map(id=>option(id,id,selected)).join('') +
    option(modelManual,'Other · Enter a model ID',selected);
}
function modelCaption(ids, live) {
  if(!sessionInfo.personalAI) return 'Catalog suggestions. Check model availability with your provider.';
  return live ? `${ids.length} models listed by your provider. Generation access can vary by account.` :
    `${ids.length} catalog suggestions. Load models uses your key to check the selected provider’s current list. No resume is sent.`;
}
function modelPicker(active) {
  const ids = modelCatalog[active?.provider || 'gemini'];
  return `<div class="pa-picker">
    <label class="field" data-model-filter ${ids.length<12?'hidden':''}>Search models
      <input type="search" name="modelFilter" dir="ltr" autocomplete="off" placeholder="Filter by model name">
    </label>
    <div class="pa-model">
      <label class="field">Model
        <select name="model" required dir="ltr">${modelOptions(ids,active?.model||'')}</select>
      </label>
      ${sessionInfo.personalAI ? tool('Load models','pa-models','arrow-repeat') : ''}
    </div>
    <label class="field" data-custom-model hidden>Custom model ID
      <input name="customModel" maxlength="160" dir="ltr" autocomplete="off" spellcheck="false" disabled>
    </label>
    <small data-pa-info role="status">${modelCaption(ids,false)}</small>
  </div>`;
}
function manualMode(form) {
  const custom = form.elements.model.value === modelManual;
  form.querySelector('[data-custom-model]').hidden = !custom;
  form.elements.customModel.disabled = !custom;
  form.elements.customModel.required = custom;
  if(!custom) form.elements.customModel.value = '';
}
function showModelList(form, live, reset=false) {
  const {model,modelFilter,service} = form.elements;
  const ids=live || modelCatalog[service.value];
  const selected = !reset && (model.value===modelManual || ids.includes(model.value)) ? model.value : '';
  pickerLists.set(form,ids);
  modelFilter.value='';
  form.querySelector('[data-model-filter]').hidden=ids.length<12;
  model.innerHTML=modelOptions(ids,selected);
  manualMode(form);
  form.querySelector('[data-pa-info]').textContent=modelCaption(ids,!!live);
  formError(form,'');
}
document.addEventListener('change', ({target}) => {
  const form=target.form;
  if (!['pa-connect','workspace-enable'].includes(form?.dataset.sh)) return;
  if (target.name === 'model') {
    manualMode(form);
    if(target.value===modelManual) form.elements.customModel.focus();
  }
  if (target.name !== 'service') return;
  delete form.dataset.lookup;
  delete form.dataset.listSource;
  form.elements.credential.value = '';
  form.elements.inputPrice.value = form.elements.outputPrice.value = '';
  showModelList(form,null,true);
});
document.addEventListener('input', ({target}) => {
  const form=target.form;
  if(!['pa-connect','workspace-enable'].includes(form?.dataset.sh)) return;
  if(target.name==='credential') {
    if(form.dataset.lookup || form.dataset.listSource==='live') {
      delete form.dataset.lookup;
      delete form.dataset.listSource;
      showModelList(form,null);
    }
    return;
  }
  if(target.name==='modelFilter') {
    const {service,model}=form.elements;
    model.innerHTML=modelOptions(pickerLists.get(form) || modelCatalog[service.value],model.value,target.value.trim());
    manualMode(form);
  }
});
let lookupSequence=0;
toolHandlers['pa-models'] = async (_,btn) => {
  const form=btn.form;
  const {credential,service,model}=form.elements;
  if(!credential.reportValidity())return;
  const provider=service.value, key=credential.value.trim();
  const run=form.dataset.lookup=String(++lookupSequence);
  const current=()=>form.isConnected && form.dataset.lookup===run &&
    service.value===provider && credential.value.trim()===key;
  const info=form.querySelector('[data-pa-info]');
  info.textContent='Loading models from your provider…';
  try {
    const {models}=await post('/personal-ai',{action:'models',key,provider});
    if(!current())return;
    if(!models.length)throw Error('No text models were returned.');
    form.dataset.listSource='live';
    showModelList(form,models);
    model.focus();
  } catch(err) {
    if(current()) {
      showModelList(form,null);
      info.textContent=err.message+' Showing catalog suggestions. You can retry or select Other.';
    }
  }
};

async function refreshPersonal(el, message) {
  keyRevision = undefined;
  keyTest = "";
  keyLookup = null;
  const node = el.closest('[data-report]');
  if (node) {
    node.reportKey = '';
    await syncReviewChat(true);
  } else if (el.isConnected) await loadAiPanel();
  notify(message);
}
formHandlers['pa-connect'] = async ({service,credential,model,customModel,dayLimit,inputPrice,outputPrice}, _, form) => {
  if(model===modelManual) model=customModel.trim();
  if(!model) throw Error('Select a text model or enter a model ID.');
  delete form.dataset.lookup;
  const key = credential.trim();
  form.elements.credential.value = '';
  await post('/personal-ai',{action:'connect',provider:service,key,model,dayLimit,inputPrice,outputPrice});
  await refreshPersonal(form, 'Key saved for this sign-in. Test it on the API Key page.');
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
  const clear = submittedQuestion(form);
  const saved=await post(path,{question,revision,version,reuse:true,consent:form.elements.consent.checked});
  if(saved.cached) notify('Showing your saved answer. No new API call.');
  clear();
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
  if (!active) return box('Use your API key','Add a key on the API Key page, then return here.',
    '<a class="btn primary" href="#api-key" data-rc-work>API Key</a>');
  box('Review with ' + options[active.provider], active.model,
    shForm('pa-preview', field('Edit before sending','question',prompt,'area','required dir="auto" rows="7" maxlength="6900"') +
    languageField() + '<label class="pa-consent"><input name="consent" type="checkbox" required>Send this text using my key. Provider charges may apply. SmartHire will display this answer without saving it.</label>', 'Get answer here', active.revision));
  dialog.querySelector('[data-sh=pa-preview]').practiceTitle = title;
};
formHandlers['pa-preview'] = async (data,revision,form) => {
  const question = [data.question,answerLanguage(data.replyLanguage)].filter(Boolean).join('\n');
  const result = await post('/personal-ai/practice',{revision,question,consent:form.elements.consent.checked});
  if (!form.isConnected || !dialog.open) return;
  const questions = feedbackView.questions(result.answer, result.questions);
  const practice = form.practiceTitle && questions.length;
  box('AI feedback','Check the details before using this answer.',
    '<div class="ai-text" dir="auto">' + feedbackView.render(result.answer) + '</div>' + actionRow(feedbackActions()) +
    (practice ? tool('Practice these questions','pa-start','mic','btn primary') : ''));
  if (practice) dialog.querySelector('[data-tool=pa-start]').practice = {title:form.practiceTitle,questions};
};
toolHandlers['pa-start'] = (_,btn) => {
  dialog.close();
  startPractice(btn.practice.title,btn.practice.questions,false,true);
};
