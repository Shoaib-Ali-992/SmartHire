// ChatGPT is the MCP client. SmartHire never sends background requests to a chat account.
function reviewQuestionField() {
  if (demo) return '';
  const chat = sessionInfo.chatReview && sessionInfo.chatFirst;
  return `${automaticChoice()}<div class="rc-upload">
    ${sessionInfo.personalAI ? `<details><summary>Optional · Prepare a separate question</summary>` : ''}
    <label class="field">${chat ? 'Question for ChatGPT (optional)' : 'Question for the quick guide (optional)'}
      <textarea name="question" dir="auto" rows="2" maxlength="740" placeholder="What should I improve before applying?"></textarea>
    </label>
    ${chat ? coachChoices() + languageField() + `<small>Leave blank for a private checklist only. Adding a question makes it, the target and your redacted resume available to your linked ChatGPT session. You send the prompt after review.</small>` :
    '<small>Leave out contact details. You can also prepare a ChatGPT review after upload.</small>'}
  ${sessionInfo.personalAI ? '</details>' : ''}</div>`;
}
function coachForm(data, answer) {
  const canLink = !['disabled','read-only'].includes(data.access);
  const chat = data.preferred === 'chatgpt' && canLink;
  const route = canLink ? 'linked' : 'manual';
  const choices = [[route, canLink ? 'ChatGPT · save to SmartHire' : 'ChatGPT · copy prompt'], ['guide','Quick guide · private']];
  if (canLink) choices.push(['manual','ChatGPT · copy without linking']);
  const initial = data.personal ? 'guide' : chat ? 'linked' : !canLink ? 'manual' : 'guide';
  const labels = {
    linked:'Make this question, target and redacted resume available to your linked ChatGPT session. You send the prompt next.',
    guide:'Get a private checklist based on your review. No external request.',
    manual:'Preview a prompt and attach your resume yourself in ChatGPT. Replies stay in that chat.',
  };
  return `<form data-sh="rc-ask" class="rc-ask">
    ${coachChoices()}
    <label class="field">${answer ? 'Ask another question' : 'What should we work on?'}
      <textarea name="question" dir="auto" required maxlength="740" rows="3" placeholder="Choose a topic or write a question">${answer ? '' : e(coachTasks[privatePractice ? 'practice' : 'full'][1])}</textarea>
    </label>
    <div class="coach-selects">${selectBox('Review with','provider',choices,initial)}${languageField()}</div>
    <p class="form-error" role="alert" hidden></p>
    <div class="rc-submit">${Object.entries(labels).map(([key, note])=>`<small data-for-route="${key}" ${key===initial?'':'hidden'}>${e(note)}</small>`).join('')}
      <button class="btn primary" type="submit">${initial === 'guide' ? 'Get quick guide' : 'Prepare ChatGPT review'}</button></div>
  </form>`;
}
document.addEventListener('change', ({target}) => {
  if (target.name !== 'provider' || target.form?.dataset.sh !== 'rc-ask') return;
  const form = target.form;
  form.querySelectorAll('[data-for-route]').forEach(el=> el.hidden = el.dataset.forRoute !== target.value);
  form.querySelector('[type=submit]').textContent = target.value === 'guide' ? 'Get quick guide' : 'Prepare ChatGPT review';
  form.elements.replyLanguage.closest('label').hidden = target.value === 'guide';
});

function reviewChatPanel(kind, id) {
  if (demo) return '';
  return `<section class="panel rc-panel" data-report="/ai-report/${kind}/${e(id)}" data-kind="${kind}" hidden
    aria-label="Resume coaching"><div data-rc-body></div><div data-rc-error role="status"></div></section>`;
}

function handoffPrompt(data, applicant, applicationId) {
  const start = 'Use my connected SmartHire app in ChatGPT. ' + coachGrounding;
  if (applicant) {
    const id = data.question.id;
    return `${start}
Call get_applicant_resume. Stop unless review_request.id is ${id} and resume_version is ${data.version}. Read get_resume_text with next_offset as offset until complete. Stop if the version changes.
Use the coaching topic and language requested in review_request.question. Otherwise match its language. Compare actual examples with the role, skills, requirements and screening_checks. If no role was given, avoid assuming requirements.
Answer the requested task first. For ATS checks distinguish specific project evidence, mentions and unverified terms. Quote a short excerpt for each key change. Give a realistic before/after edit and explain why. Flag layout as unverified if you only have text.
For interview prep give six distinct role-specific questions, a follow-up and a short model answer for each. Use STAR for behavioral answers. Tie each to the applicant's own evidence or clearly label an example hypothetical. Include trade-offs and ways to check results.
Save privately via save_resume_feedback with request_id "${id}", the returned resume_version and no job_id. Use resume_summary (direct answer, max 2000 characters), improvement_suggestions (1–5 entries, max 750 each), relevant_skills and skills_to_verify when supported. Put only questions in interview_questions (max 600 each), with numbered answer examples and follow-ups in guidance (max 5000). Omit empty optional fields. If request_id is unsupported, begin guidance with "SH-REQUEST ${id}" on its own line. Confirm only if saved.`;
  }
  const task = data.task;
  const queued = task?.status === 'Pending';
  return `${start} ${urdu ? 'Write the guide in Urdu.' : ''} ${queued ?
    `Claim only task ${task.id} with claim_ai_task. Keep the lock_token private. If a result exists, mark_task_completed and stop. ` : ''}
Read get_candidate_resume for application ${applicationId} with pagination. Stop if resume_version differs from ${data.version}. Compare the submitted requirements with verifiable work examples. Separate skills shown in context from those to clarify. Describe the evidence and its limits. Do not rank, score or recommend a decision. Provide ten structured job-related interview questions including a follow-up and evidence to listen for in each item. Cover technical judgment, practical tasks and behavioral examples. Use consistent criteria and avoid personal topics. ${queued ?
    'Use save_task_result with the claim and resume_version. Then mark_task_completed after a successful save.' :
    'Save with save_resume_analysis using this application_id and resume_version.'} Supply resume_summary, experience_summary, relevant_skills, skills_to_verify, improvement_suggestions and interview_questions.`;
}

function handoffControls(data, applicant, id) {
  const prompt = handoffPrompt(data, applicant, id);
  return `<div class="rc-handoff">
    <p>${data.access === 'linked' ? '' : data.access === 'read-only' ?
      '<strong>Read-only access.</strong> Reconnect with permission to save drafts first. ' :
      'Use your own ChatGPT account with access to the SmartHire app. '}
      In ChatGPT, select <strong>SmartHire</strong> (or SMART HIRA) from the apps menu, paste the prompt and send it.
      Approve the save to see your answer here.</p>
    <div class="sh-actions">
      <a href="https://chatgpt.com/" class="btn primary" target="_blank" rel="noopener noreferrer" data-rc-open>${icon('box-arrow-up-right')} Copy prompt &amp; open ChatGPT</a>
      ${tool('Copy prompt', 'rc-copy', 'copy', 'text-button')}
    </div>
    <details class="rc-instructions"><summary>View prompt</summary><p data-rc-prompt>${e(prompt)}</p></details>
  </div>`;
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
  const content = Object.entries(names).map(([key, label]) => {
    const value = fields[key];
    if (!value || (Array.isArray(value) && !value.length)) return '';
    return `<div class="rc-section" ${key === 'interview_questions' ? 'data-interview' : ''}>${key === 'resume_summary' ? '' : `<h3>${label}</h3>`}
      ${Array.isArray(value) ? feedbackView.formattedList(value,key==='interview_questions') :
        feedbackView.render(value)}</div>`;
  }).join('');
  return `<details class="rc-answer" data-reply="${e(item.id)}" ${first ? 'open' : ''}>
    <summary><strong dir="auto">${feedbackView.inline(fields.question || item.category)}</strong>
      <small>${['personal','workspace'].includes(item.mode) ? (item.mode==='workspace'?'Workspace · ':'') + e(config?.options[item.provider] || item.provider) + ' · ' + e(fields.model) : 'ChatGPT'} · ${dateLabel(item.generated, true)} · ${e(item.review_status)}</small></summary>
    ${content}
    <div class="sh-actions coach-actions">
      ${applicant && practice.length ? tool('Practice these questions','coach-practice','mic','btn primary',JSON.stringify(practice)) : ''}
      ${feedbackActions()}
    </div>
  </details>`;
}

function reviewChatBody(data, node) {
  const applicant = node.dataset.kind === 'resume';
  const {question, task, access, results} = data;
  const id = node.dataset.report.split('/').pop();
  const answer = results.length > 0;
  let status = answer ? 'Saved' : 'On request';
  let controls = '';
  if (!applicant && access === 'disabled') {
    status = 'Disabled';
    controls = '<p>ChatGPT is disabled. Previously saved answers remain available.</p>';
  } else if (applicant && !question) {
    status = answer ? 'Saved' : access === 'linked' ? 'Linked' : 'On request';
    controls = coachForm(data, answer);
  } else if (applicant) {
    const local = question.local_answer;
    const share = question.share && access !== 'disabled';
    status = share ? 'Awaiting ChatGPT' : local ? 'Guide ready' : question.share ? 'Unavailable' : 'Preparing guide';
    controls = `<div class="rc-question"><strong dir="auto">${e(question.question)}</strong>
      ${tool(share || !local ? 'Cancel question' : 'New question', 'rc-cancel', '', 'text-button', question.id)}</div>
      ${share ? `<div class="rc-share"><h3>Send your request in ChatGPT</h3>${handoffControls(data, true, id)}</div>` :
        local ? `<div class="rc-section rc-local"><h3>${e(local.source)}</h3>${feedbackView.render(local.text)}</div>` :
        `<p role="status">${question.share ? 'The connector is disabled. Cancel this request to start a new review.' : 'Preparing your private guide…'}</p>`}
      ${!share && access !== 'disabled' ? `<div class="rc-submit"><small>Share this question, target and redacted resume with your linked ChatGPT app.</small>
        ${tool('Prepare ChatGPT review', 'rc-share', 'chat-square-text', 'btn secondary', question.id)}</div>` : ''}`;
  } else if (task?.status === 'Claimed') {
    status = 'In review';
    controls = '<p>A connected session has claimed this review. Saved drafts appear here automatically.</p>';
  } else {
    controls = `<details class="rc-instructions"><summary>Prepare interview questions and review evidence</summary>
      ${handoffControls(data, false, id)}</details>`;
  }
  if (applicant && sessionInfo.apiOnly && !question) {
    status = answer ? 'Saved' : 'AI coach';
    controls = data.personal?.active ? directForm(data,true) : '<a class="btn secondary" href="#api-key">Connect API key for follow-up questions</a>';
  } else if (data.personal?.active && !question) {
    status = answer ? 'Saved' : 'Personal API';
    controls = directForm(data, applicant) + `<details class="rc-instructions"><summary>Other review options</summary>${controls}</details>`;
  }
  return `<div class="rc-heading">
      ${square('chat-square-text','purple')}
      <div><h2>${applicant ? 'Resume coach' : 'Ask about this role'}</h2>
        <p>${applicant ? 'Get feedback on your resume, ATS checks and interview answers' : 'Review the draft before using it in an interview'}</p></div>
      <span class="ai-pill ${status === 'Saved' ? 'verified' : ''}" role="status">${status}</span>
    </div>
    ${providerLink(data.personal)}
    ${question ? controls : ''}
    ${results.map((r,i) => reviewAnswer(r, i === 0 && !question, applicant, data.personal)).join('')}
    ${question ? '' : controls}
    <div class="rc-footer"><span>${icon('arrow-repeat')} ${data.personal?.active ? 'Answers saved here' : access === 'disabled' ? 'Private review' : 'Saved replies appear here automatically'}</span>
      <div class="sh-actions">${tool('Check now','rc-refresh','','text-button')}<a class="text-button" href="#ai-work" data-rc-work>AI workspace ${icon('arrow-up-right')}</a></div>
    </div>`;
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
    node.nextSync = Date.now() + (data.question && !data.question.share && !data.question.local_answer ? 2400 :
      data.question?.share || data.task?.status === 'Claimed' ? 4900 : 28000);
    const key = JSON.stringify([data.personal, data.access, data.preferred, data.hidden, data.version, data.question?.id, data.question?.share, !!data.question?.local_answer, data.task?.status,
      data.results?.map(r => [r.id,r.review_status])]);
    if (key === node.reportKey) return;
    node.hidden = data.hidden || (node.dataset.kind === 'application' && !data.personal && data.access === 'disabled' && !data.results.length);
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

formHandlers['rc-ask'] = async ({provider}, _, form) => {
  if (provider === 'manual') return standaloneReview(form);
  const question = provider === 'linked' ? coachQuestion(form) : form.elements.question.value.trim();
  const node = form.closest('[data-report]');
  const clear = submittedQuestion(form);
  await post(node.dataset.report, {action: 'ask', question, share: provider === 'linked'});
  clear();
  if (node.isConnected) await syncReviewChat(true);
};
toolHandlers['rc-fill'] = (key, btn) => {
  const input = btn.form.elements.question;
  input.value = coachTasks[key][1];
  input.dispatchEvent(new Event('input',{bubbles:true}));
  input.focus();
};
toolHandlers['rc-share'] = async (id, btn) => {
  await post(btn.closest('[data-report]').dataset.report, {action: 'share', id});
  await syncReviewChat(true);
};
toolHandlers['rc-cancel'] = async (id, btn) => {
  if (btn.closest('[data-report]').querySelector('.rc-share') &&
      !confirm('Close this question? SmartHire will decline a linked reply for it. This cannot remove text already shared in ChatGPT.')) return;
  await post(btn.closest('[data-report]').dataset.report, {action: 'cancel', id});
  await syncReviewChat(true);
};
toolHandlers['rc-refresh'] = () => syncReviewChat(true);

async function copyReviewPrompt(btn) {
  const prompt = btn.closest('.rc-handoff').querySelector('[data-rc-prompt]');
  try {
    await navigator.clipboard.writeText(prompt.value ?? prompt.textContent);
    notify('Prompt copied. Paste it into ChatGPT and send.');
  } catch {
    if (prompt.tagName === 'TEXTAREA') {
      prompt.focus();
      prompt.select();
      notify('Copy the selected text, then paste it into ChatGPT.');
      return;
    }
    prompt.closest('details').open = true;
    const range = document.createRange();
    range.selectNodeContents(prompt);
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    notify('Copy the selected prompt, then paste it into ChatGPT.');
  }
}
toolHandlers['rc-copy'] = (_, btn) => copyReviewPrompt(btn);
document.addEventListener('click', event => {
  const open = event.target.closest('[data-rc-open]');
  if (open) copyReviewPrompt(open);
  if (event.target.closest('[data-rc-work]') && dialog.open) dialog.close();
});
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) syncReviewChat(true);
});
window.addEventListener('focus', () => syncReviewChat());

