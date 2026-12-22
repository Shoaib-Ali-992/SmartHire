function reviewQuestionField(){return demo?'':automaticChoice();}
function reviewChatPanel(kind, id) {
  if (demo) return '';
  return `<section class="panel rc-panel" data-report="/ai-report/${kind}/${e(id)}" data-kind="${kind}" hidden
    aria-label="Resume coaching"><div data-rc-body></div><div data-rc-error role="status"></div></section>`;
}

function reviewAnswer(item, first, applicant, config) {
  const fields = feedbackView.fields(item.fields);
  const practice = feedbackView.questions(fields.resume_summary, fields.interview_questions);
  const names = {
    resume_summary: 'Summary', experience_summary: 'Experience', relevant_skills: 'Skills in evidence',
    skills_to_verify: 'Skills to verify', improvement_suggestions: 'Suggested changes',
    interview_questions: 'Interview questions', guidance: 'Guidance', draft: 'Draft',
    notes: 'Notes', interview_feedback: 'Interview feedback',
  };
  const content = item.fields.hiring ? hiringReport(item.fields.hiring) : Object.entries(names).map(([key, label]) => {
    const value = fields[key];
    if (!value || (Array.isArray(value) && !value.length)) return '';
    return `<div class="rc-section" ${key === 'interview_questions' ? 'data-interview' : ''}>${key === 'resume_summary' ? '' : `<h3>${label}</h3>`}
      ${Array.isArray(value) ? feedbackView.formattedList(value,key==='interview_questions') :
        feedbackView.render(value)}</div>`;
  }).join('');
  return `<details class="rc-answer" data-reply="${e(item.id)}" ${first ? 'open' : ''}>
    <summary><strong dir="auto">${feedbackView.inline(fields.question || item.category)}</strong>
      <small>${(item.mode==='workspace'?'Workspace · ':'') + e(config?.options[item.provider] || item.provider) + ' · ' + e(fields.model)} · ${dateLabel(item.generated, true)} · ${e(item.review_status)}</small></summary>
    ${content}
    <div class="sh-actions coach-actions">
      ${applicant && practice.length ? tool('Practice these questions','coach-practice','mic','btn primary',JSON.stringify(practice)) : ''}
      ${feedbackActions()}
    </div>
  </details>`;
}

// Poll only the visible record. Results from an old tab, account, dialog or request cannot replace a new one.
async function syncReviewChat(force = false) {
  if (document.hidden || demo || leaving || !sessionInfo.user) return;
  const node = document.querySelector('dialog[open] [data-report], main [data-report]');
  if (!node || (!force && (node.busy || Date.now() < node.nextSync))) return;
  const request = node.busy = {};
  const body = node.querySelector('[data-rc-body]');
  const error = node.querySelector('[data-rc-error]');
  try {
    const data = await api(node.dataset.report);
    if (!node.isConnected || request !== node.busy || leaving) return;
    error.replaceChildren();
    node.nextSync = Date.now()+28000;
    const key=JSON.stringify([data.personal?.active,data.workspace,data.hidden,data.version,data.results?.map(r=>[r.id,r.review_status])]);
    if (key === node.reportKey) return;
    node.hidden = !!data.hidden;
    if (data.personal) showKeyStatus(data.personal);
    node.dataset.version = data.version ?? '';
    const old = node.currentReply;
    node.currentReply = data.results?.[0]?.id;
    body.innerHTML = node.hidden ? '' : reviewChatBody(data, node);
    restoreQuestions(body);
    if (node.reportKey && node.currentReply && old !== node.currentReply) notify('New feedback saved.');
    node.reportKey = key;
  } catch (err) {
    if (!node.isConnected || request !== node.busy || leaving) return;
    node.nextSync = Date.now() + 24000;
    if ([401,403,404].includes(err.code)) {
      body.replaceChildren();
      node.reportKey = '';
    }
    node.hidden = false;
    error.innerHTML = `<p>${e(err.message)} ${tool('Retry','rc-refresh','','text-button')}</p>`;
  } finally {
    if (request === node.busy) node.busy = null;
  }
}

toolHandlers['coach-copy'] = async (id) => {
  const application = getCandidate(id);
  if (!application?.mine || !application.canDownload) return;
  const previous = state.savedResume;
  const message = previous
    ? 'Replace your saved resume, private review and drafts with a copy of this submission?'
    : sessionInfo.apiOnly ? 'Save a private copy of this submission? Choose an API review after copying.' : 'Save a private copy of this submission and review it against the original job requirements?';
  if (!confirm(message + ' Your submitted application will stay unchanged.' +
    (sessionInfo.aiEnabled ? ' Selected excerpts may go to the configured AI provider.' : ''))) return;
  const data = new FormData();
  data.set('application', id);
  data.set('version', application.resumeVersion);
  if (previous) data.set('previous', previous.revision);
  await api('/me/resume', {method: 'POST', body: data});
  await refreshWorkspace();
  if (leaving) return;
  privatePractice = false;
  go('resume');
};

toolHandlers['rc-fill'] = (key, btn) => {
  const input = btn.form.elements.question;
  input.value = coachTasks[key][1];
  input.dispatchEvent(new Event('input',{bubbles:true}));
  input.focus();
};
toolHandlers['rc-refresh']=()=>syncReviewChat(true);

function hiringReport(report){
  const t=accountText, status={
    demonstrated:t('Work example','عملی مثال'),
    mentioned:t('Mention only','صرف ذکر'),
    unverified:t('Needs clarification','مزید وضاحت درکار')
  };
  const fieldRow=(name,text)=>`<div><strong>${name}</strong><p dir="auto">${e(text)}</p></div>`;
  return `<div class="brief">
    <p dir="auto">${e(report.summary)}</p>
    ${report.truncated?'<p role="note">Only the first 26,000 filtered characters were analyzed. Check the complete file.</p>':''}
    <small>${t('Review the original file. Missing evidence is a question to ask, not proof of a missing skill.','اصل فائل بھی دیکھیں۔ ثبوت کا نہ ملنا مہارت کی کمی کا ثبوت نہیں۔')}</small>
    <div class="brief-counts">${Object.entries(status).map(([k,label])=>`<span>${label} · <b>${report.criteria.filter(c=>c.status===k).length}</b></span>`).join('')}</div>
    ${report.criteria.map((c,i)=>`<details class="brief-item" ${i===0?'open':''}>
      <summary><bdi>${e(c.requirement)}</bdi><span>${status[c.status]}</span></summary>
      ${c.quote?`<blockquote dir="auto" translate="no">${e(c.quote)}</blockquote>`:''}
      <p dir="auto">${e(c.reason)}</p>
      ${fieldRow(t('Ask','سوال'),c.question)}
      ${fieldRow(t('Follow-up','ضمنی سوال'),c.follow_up)}
      ${fieldRow(t('Listen for','جواب میں کیا دیکھیں'),c.listen_for)}
    </details>`).join('')}
    <section class="brief-exercise"><h3>${t('Practical exercise','عملی مشق')}</h3>
      <p dir="auto">${e(report.exercise.task)}</p><p dir="auto">${e(report.exercise.constraints)}</p>
      <strong>${t('Evaluation criteria','جانچ کا معیار')}</strong>${studioList(report.exercise.checks)}
    </section>
  </div>`;
}
function hiringForm(data){
  const choices=[data.personal?.active,data.workspace].filter(Boolean);
  if(!choices.length)return data.personal?'':'<p>Ask your administrator to enable an API provider.</p>';
  return shForm('hiring',
    selectBox('API provider','revision',choices.map(row=>[row.revision,
      (row===data.workspace?'Workspace':'Personal')+' · '+(data.personal?.options?.[row.provider]||row.provider)+' · '+row.model]),choices[0].revision)+
    selectBox('Report language','language',['English','Urdu','Hindi','Arabic','Spanish','French'].map(x=>[x,x]),urdu?'Urdu':'English')+
    `<label class="pa-consent"><input type="checkbox" name="consent" required>
    <span>${accountText('I have permission to send the submitted resume text and job details to this provider. Filtering may miss personal details. Provider charges may apply.','مجھے جمع شدہ ریزیومے کا متن اور ملازمت کی تفصیل منتخب سروس کو بھیجنے کی اجازت ہے۔ کچھ ذاتی معلومات باقی رہ سکتی ہیں۔ چارجز لگ سکتے ہیں۔')}</span></label>`,
    accountText('Review application','درخواست کا جائزہ لیں'));
}
function reviewChatBody(data,node){
  const applicant=node.dataset.kind==='resume';
  const active=data.personal?.active;
  const answers=data.results.map((r,i)=>reviewAnswer(r,i===0,applicant,data.personal)).join('');
  const draft=`<form class="rc-ask" data-sh="rc-ask">${coachChoices()}${field("Draft your question","question","","area",'maxlength="740" rows="3" dir="auto"')}<small>Add an API key to send. Your draft stays in this tab.</small></form>`;
  const controls=applicant?(active?directForm(data,true):draft):hiringForm(data);
  return `<div class="rc-head"><div><h2>${applicant?accountText('Resume coach','ریزیومے کوچ'):accountText('Application evidence','درخواست کے شواہد')}</h2>
    <p>${applicant?'Ask a follow-up about your resume or rehearse a response.':'Check job requirements against the submitted file and prepare a structured interview. You make the decision.'}</p></div></div>
    ${providerLink(data.personal)}
    ${answers&&!applicant?`<details class="brief-options"><summary>Review options</summary>${controls}</details>`:controls}
    ${!applicant&&active?`<details class="brief-options"><summary>Prepare questions from the job description only</summary>${directForm(data,false)}</details>`:''}
    ${answers}
    <div class="rc-footer">${tool('Refresh','rc-refresh','arrow-repeat','text-button')}<a class="text-button" href="#ai-work" data-rc-work>AI workspace ${icon('arrow-up-right')}</a></div>`;
}
formHandlers.hiring=async(fields,id,form)=>{
  const node=form.closest('[data-report]');
  form.querySelector('[type=submit]').textContent=accountText('Checking evidence…','شواہد کی جانچ جاری ہے…');
  const result=await post('/hiring-review/'+node.dataset.report.split('/').pop(),{
    version:node.dataset.version,revision:fields.revision,language:fields.language,consent:fields.consent==='on'
  });
  if(!node.isConnected)return;
  await syncReviewChat(true);
  const saved=node.querySelector('[data-reply="'+result.result_id+'"]');
  if(saved){saved.open=true;saved.scrollIntoView({block:'nearest'});}
  await refreshWorkspace();
  if(result.cached)notify('Showing the saved review. No new API call.');
};

