const reviewSections = [
  ['review', 'Resume review', 'file-earmark-check'],
  ['practice', 'Interview prep', 'chat-square-text'],
  ['details', 'Application details', 'clock-history'],
];
let reviewDetails = null;

function reviewRoute(hash = location.hash) {
  const parts = /^#application\/([a-z0-9-]+)(?:\/(review|practice|details))?$/i.exec(hash);
  return parts ? { id: parts[1], section: parts[2] || 'review' } : null;
}

function reviewLink(id, section = 'review') {
  return '#application/' + encodeURIComponent(id) + (section === 'review' ? '' : '/' + section);
}

function openApplication(id) {
  if (dialog.open) dialog.close();
  go(reviewLink(id).slice(1));
}

function applicantCards() {
  const applied = state.candidates.filter(candidate => candidate.mine).sort(sortNewest);
  return `
    ${pageHeading('My applications', 'Review your progress and prepare for each role.',
      '<a class="btn primary" href="#browse">Browse jobs ' + icon('arrow-right') + '</a>')}
    ${applied.length ? `<div class="application-list">${applied.map(candidate => {
      const job = getJob(candidate.jobId);
      const title = candidate.jobTitle || job?.title || 'Application';
      return `<article class="application-card panel">
        <div class="application-card-role">${square(job?.icon || 'briefcase', job?.tone || 'purple')}
          <div><h2><a href="${reviewLink(candidate.id)}">${escapeHtml(title)}</a></h2>
          <p>${job?.team ? escapeHtml(job.team) + ' · ' : ''}Applied ${dateLabel(candidate.applied)}</p></div>
        </div>
        <div class="application-card-status">${meetingCard(candidate.id,true)}${statusBadge(candidate.status)}
          <span>${candidate.score == null ? processingBadge(candidate) : scoreBadge(candidate.score) + ' role match'}</span>
        </div>
        <a class="btn secondary" href="${reviewLink(candidate.id)}">${candidate.score == null ? 'View application' : 'View resume review'} ${icon('arrow-right')}</a>
      </article>`;
    }).join('')}</div>` :
      `<section class="panel applicant-empty">
        ${square('file-earmark-plus', 'purple')}
        <h2>Your applications will appear here</h2>
        <p>Upload a resume for a role to get a rating and interview practice.</p>
        <a class="btn primary" href="#browse">Find a role ${icon('arrow-right')}</a>
      </section>`}`;
}

function loadReviewDetails(candidate, title) {
  const revision = [candidate.id, candidate.processing, candidate.status, candidate.updated].join(':');
  if (reviewDetails?.revision === revision) return reviewDetails;
  const request = { id: candidate.id, revision, detail: null, error: '' };
  reviewDetails = request;
  const response = demo ? api('/demo/coaching', {
    method: 'POST', body: {
      title, matched: candidate.skills, missing: candidate.missing, profile: candidate.profile,
      evidence: candidate.evidence, questions: candidate.questions,
    },
  }) : api('/applications/' + candidate.id);
  response.then(detail => {
    request.detail = detail;
  }).catch(error => {
    request.error = error.message;
  }).finally(() => {
    if (reviewDetails === request && role === 'applicant' && reviewRoute()?.id === candidate.id && !dialog.open) render();
  });
  return request;
}

function applicantReviewPage() {
  const { id, section } = reviewRoute();
  const summary = getCandidate(id);
  const back = `<a href="#applications" class="review-back">${icon('arrow-left')} My applications</a>`;
  if (!summary?.mine) return back + `<section class="panel">${empty('Application unavailable', 'Choose an application from your list.', 'file-earmark-text')}</section>`;

  const job = getJob(summary.jobId);
  const title = summary.jobTitle || job?.title || 'Application';
  const info = [job?.team, job?.type, job?.mode].filter(Boolean);
  const ready = summary.score != null;
  const request = !demo || (ready && !summary.coaching) ? loadReviewDetails(summary, title) : null;
  const candidate = { ...summary, ...request?.detail };
  const coaching = candidate.coaching || legacyCoaching(candidate, title);
  const selected = ready || section === 'details' ? section : 'review';
  return `<div class="review-page">
    ${back}
    <header class="review-heading">
      <div class="review-role">
        ${square(job?.icon || 'briefcase', job?.tone || 'purple')}
        <div><h1>${escapeHtml(title)}</h1>
          <p>${info.length ? escapeHtml(info.join(' · ')) + ' · ' : ''}Applied ${dateLabel(candidate.applied)}</p>
        </div>
      </div>
      ${statusBadge(candidate.status)}
    </header>
    ${ready ? reviewSummary(candidate, coaching, id, selected) : reviewPending(candidate)}
    ${!demo && (ready || candidate.processing==='Ready') && candidate.canDownload ? `<div class="coach-tools"><span>${icon('shield-lock')} Ask questions about this submission privately.</span>
      ${tool('Open in Resume coach','coach-copy','chat-square-text','btn secondary',id)}</div>` : ''}
    ${candidate.source ? `<div class="coach-tools"><span>${icon('stars')} ${escapeHtml(candidate.source)} · Scores use the published rubric</span></div>` : ''}
    <nav class="review-nav" aria-label="Application sections">${reviewSections.filter(([name]) => ready || name !== 'practice')
      .map(([name, label, glyph]) => `
        <a href="${reviewLink(id, name)}" ${name === selected ? 'aria-current="page"' : ''}>${icon(glyph)}${label}</a>`).join('')}</nav>
    ${request?.error ? `<div class="panel review-message" role="alert">
      <p>${escapeHtml(request.error)}</p>${button('Retry', 'retry-review', 'arrow-clockwise')}</div>` :
      request && !request.detail ? '<div class="panel review-message" role="status">Loading application details…</div>' :
      selected === 'details' ? applicationFacts(candidate) :
      !ready ? '' :
      selected === 'practice' ? practicePanel(candidate, coaching, title) : feedbackPanel(candidate, coaching)}
  </div>`;
}

function reviewSummary(candidate, coaching, id, section) {
  const matched = candidate.skills.length;
  const total = matched + candidate.missing.length;
  const rating = coaching.rating?.score;
  return `<section class="review-summary">
    <div class="match-ring" style="--match:${Number(candidate.score)}%" aria-label="Role match ${candidate.score} percent">
      <div><strong>${candidate.score}%</strong><span>Role match</span></div>
    </div>
    <div class="review-summary-copy">
      <h2>${matched} of ${total} required skills found</h2>
      ${candidate.feedback ? `<p>${escapeHtml(candidate.feedback)}</p>` :
        '<p>Review the skills your resume shows and strengthen the examples that support them.</p>'}
      <a class="btn review-cta" href="${reviewLink(id, section === 'practice' ? 'review' : 'practice')}">
        ${section === 'practice' ? 'Review resume feedback' : 'Start interview practice'} ${icon('arrow-right')}</a>
    </div>
    ${rating != null ? `<div class="rating-card">
      <div>${icon('graph-up')} <h2>Resume rating</h2></div>
      <strong>${rating}<small> / 100</small></strong>
      <progress value="${rating}" max="100" aria-label="Resume rating"></progress>
      <a href="${reviewLink(id)}" data-action="rating-breakdown">See scoring breakdown ${icon('arrow-down-right')}</a>
    </div>` : ''}
  </section>`;
}

function reviewPending(candidate) {
  if(candidate.processing==='Ready')return '<section class="panel review-message"><div><h2>Resume received</h2><p>Your submitted file is ready for the recruiter. Private coaching stays in your account.</p></div></section>';
  const blocked = candidate.processing === 'Needs attention';
  return `<section class="panel review-message pending-review" ${blocked ? '' : 'role="status"'}>
    ${square(blocked ? 'exclamation-triangle' : 'file-earmark-text', blocked ? 'orange' : 'purple')}
    <div><h2>${blocked ? 'Your resume needs attention' : 'Your resume is being reviewed'}</h2>
      <p>${escapeHtml(candidate.issue || 'We are checking that your resume can be read.')}</p>
      ${blocked && !demo && ['In review', 'On hold'].includes(candidate.status) ?
        button('Replace resume', 'replace-resume', 'cloud-arrow-up', 'secondary', candidate.id) : ''}
    </div>
  </section>`;
}

function feedbackPanel(candidate, coaching, remaining = false) {
  const excerpts = new Map();
  for (const skill of candidate.skills) {
    const excerpt = candidate.evidence?.[skill] || '';
    if (!excerpts.has(excerpt)) excerpts.set(excerpt, []);
    excerpts.get(excerpt).push(skill);
  }
  return `<div class="review-grid">
    <div class="review-stack">
      ${remaining && coaching.edits.length < 2 ? '' : `<section class="panel review-panel">
        <div class="review-panel-title">${square('pencil-square', 'purple')}<h2>${remaining ? 'More suggestions' : 'How to improve your resume'}</h2></div>
        <div class="edits-list">${coaching.edits.slice(remaining ? 1 : 0).map(edit => `<article class="edit">
          <h3>${escapeHtml(edit.title)}</h3>
          <p>${escapeHtml(edit.action)}</p>
          ${edit.example ? `<div class="edit-example"><span>Example phrasing</span><p>${escapeHtml(edit.example)}</p></div>` : ''}
        </article>`).join('')}</div>
      </section>`}
      ${coaching.rating ? `<details class="panel review-panel rubric" id="rating-breakdown">
        <summary>How your resume is rated</summary>
        <div class="rubric-list">${coaching.rating.criteria.map(criterion => `<div class="rubric-item">
          <div><strong>${escapeHtml(criterion.label)}</strong><span>${criterion.earned}/${criterion.max}</span></div>
          <progress value="${criterion.earned}" max="${criterion.max}" aria-label="${escapeHtml(criterion.label)}"></progress>
          <p>${escapeHtml(criterion.note)}</p>
        </div>`).join('')}</div>
      </details>` : ''}
    </div>
    <div class="review-stack">
      ${candidate.insights?.highlights?.length ? `<section class="panel review-panel skill-evidence">
        <div class="review-panel-title">${square('stars','purple')}<h2>Examples to discuss</h2></div>
        <p>Local AI selected these lines from your resume. Be ready to explain your contribution and the outcome.</p>
        <ul>${candidate.insights.highlights.map(text => `<li><p>“${escapeHtml(text)}”</p></li>`).join('')}</ul>
      </section>` : ''}
      ${candidate.private && candidate.score == null ? `<section class="panel review-panel skill-evidence">
        <div class="review-panel-title">${square('check2-circle','mint')}<h2>What’s working</h2></div>
        <ul>${coaching.rating.criteria.filter(c => c.earned).map(c => `<li><p>${escapeHtml(c.note)}</p></li>`).join('') ||
          '<li><p>Try adding clearly labeled sections and examples of your work.</p></li>'}</ul>
      </section>` : `<section class="panel review-panel skill-evidence">
        <div class="review-panel-title">${square('check2-circle', 'mint')}<h2>What your resume shows</h2></div>
        ${candidate.skills.length ? `<ul>${Array.from(excerpts, ([excerpt, matched]) => `<li>${tags(matched)}
          ${excerpt ? `<p>${escapeHtml(excerpt)}</p>` : ''}</li>`).join('')}</ul>` :
          '<p>No required skills were detected. Add relevant examples you can describe in an interview.</p>'}
      </section>
      <section class="panel review-panel skill-evidence missing">
        <div class="review-panel-title">${square('search', 'orange')}<h2>Skills to strengthen or document</h2></div>
        ${candidate.missing.length ? tags(candidate.missing) : '<p>Your resume contains all listed required skills.</p>'}
      </section>`}
    </div>
  </div>`;
}

function practicePanel(candidate, coaching, title) {
  const complete = practiceProgress(candidate);
  const questions = coaching.practice;
  return `<div class="review-stack practice-workspace">
    <section class="panel review-panel practice-header">
      <div><h2>Practice for ${escapeHtml(title)}</h2>
        <p>Answer aloud, then open the guidance to compare what you covered.</p></div>
      ${tool('Start mock interview','practice-review','mic','btn primary')}
      ${button('Download guide', 'download-practice', 'download')}
      <div class="practice-progress"><progress max="${questions.length}" value="${complete.length}" aria-label="Practice progress"></progress>
        <strong>${complete.length} of ${questions.length} practiced</strong></div>
    </section>
    <div class="practice-grid">${questions.map((question, index) => `<article class="panel review-panel practice-card">
      <div class="practice-kind">${icon(['code-slash', 'diagram-3', 'people','stars','person','chat-square-text'][index] || 'chat-square-text')} ${escapeHtml(question.type)}</div>
      <h3>${escapeHtml(question.question)}</h3>
      <details class="answer-guide"><summary>Answer guidance</summary>
        <p>${escapeHtml(question.outline)}</p>
        ${question.follow_up ? `<h4>Follow-up to practice</h4><p>${escapeHtml(question.follow_up)}</p>` : ''}
      </details>
      <label class="practice-check"><input type="checkbox" value="${index}" data-practiced ${complete.includes(index) ? 'checked' : ''}> Mark as practiced</label>
    </article>`).join('')}</div>
  </div>`;
}

function applicationFacts(candidate) {
  return `<div class="review-grid">
    <section class="panel review-panel">
      <div class="review-panel-title">${square('file-earmark-text', 'purple')}<h2>Submitted resume</h2></div>
      <div class="detail-dates"><div><span>Applied</span>${dateLabel(candidate.applied, true)}</div>
        <div><span>Last updated</span>${dateLabel(candidate.updated || candidate.applied, true)}</div></div>
      ${candidate.filename ? `<p class="resume-filename">${icon('paperclip')} ${escapeHtml(candidate.filename)}</p>` : ''}
      ${resumeProfile(candidate.profile, candidate.source)}
      <div class="actions review-file-actions">
        ${candidate.canDownload ? `<a class="btn secondary" href="/api/applications/${candidate.id}/resume" download>${icon('download')} Download resume</a>` : ''}
        ${button('Withdraw application', 'confirm-withdraw', '', 'danger', candidate.id)}
      </div>
    </section>
    <section class="panel review-panel">
      <div class="review-panel-title">${square('clock-history', 'blue')}<h2>Application timeline</h2></div>
      ${meetingCard(candidate.id)}<ol class="timeline">${(candidate.timeline || [{ label: 'Application submitted', occurred: candidate.applied }])
        .map(event => `<li><span>${escapeHtml(event.label)}</span>${dateLabel(event.occurred, true)}</li>`).join('')}</ol>
    </section>
  </div>`;
}

function legacyCoaching(candidate, title) {
  const topic = candidate.skills[0] || candidate.missing[0] || 'a core skill';
  const questions = candidate.questions?.length ? candidate.questions : [
    `Tell me about a project involving ${topic}. What did you contribute?`,
    `How would you test an important part of your work for a ${title} role?`,
    'Describe how you resolved an ambiguous requirement with a team.',
  ];
  return {
    edits: [{ title: 'Show your evidence in context', action: candidate.feedback ||
      `Add an example of where you used ${topic}. Explain what you owned and the result you can verify.` }],
    practice: questions.map((question, index) => ({
      type: ['Technical', 'Role scenario', 'Behavioral'][index],
      question,
      outline: index === 2 ? 'Use Situation, Task, Action, and Result. Explain your own actions and what changed.' :
        'Explain the problem, what you tried, and how you tested or evaluated the result.',
    })),
  };
}

const practiceKey = candidate => 'smarthire-practice:' + candidate.id + ':' + (candidate.resumeUpdated || candidate.applied);
const temporaryPractice = new Map();

function practiceProgress(candidate) {
  const key = practiceKey(candidate);
  if (temporaryPractice.has(key)) return temporaryPractice.get(key);
  if (demo) return candidate.practiced || [];
  try {
    const values = JSON.parse(localStorage.getItem(key) || '[]');
    return Array.isArray(values) ? values.filter(value => Number.isInteger(value) && value >= 0 && value < 6) : [];
  } catch {
    return [];
  }
}

function markPracticed(input) {
  const candidate = currentPage()[0] === 'resume' ? currentPrivateCandidate() : getCandidate(reviewRoute()?.id);
  if (!candidate?.mine) return;
  const progress = [...document.querySelectorAll('[data-practiced]:checked')].map(control => Number(control.value));
  const key = practiceKey(candidate);
  temporaryPractice.set(key, progress);
  if (demo && candidate.private) { /* In-memory preview. */ } else if (demo) {
    candidate.practiced = progress;
    save();
  } else {
    try { localStorage.setItem(key, JSON.stringify(progress)); } catch { /* Keep progress for this session. */ }
  }
  const section = input.closest('.practice-workspace');
  section.querySelector('progress').value = progress.length;
  section.querySelector('.practice-progress strong').textContent = `${progress.length} of ${section.querySelectorAll('[data-practiced]').length} practiced`;
}

function downloadPracticeGuide() {
  const summary = currentPage()[0] === 'resume' ? currentPrivateCandidate() : getCandidate(reviewRoute()?.id);
  if (!summary?.mine) return;
  const detail = reviewDetails?.id === summary.id && (!demo || !summary.coaching) ? reviewDetails.detail : null;
  const candidate = { ...summary, ...detail };
  const title = candidate.jobTitle || getJob(candidate.jobId)?.title || 'Application';
  const coaching = candidate.coaching || legacyCoaching(candidate, title);
  const lines = coaching.practice.flatMap(question => [
    question.type, question.question, '', 'Answer guidance', question.outline,
    ...(question.follow_up ? ['', 'Follow-up', question.follow_up] : []), '',
  ]);
  saveReport(new Blob([['SmartHire interview practice', title, '', ...lines].join('\n')], { type: 'text/plain;charset=utf-8' }),
    'smarthire-interview-practice.txt');
}

function expandRating() {
  const breakdown = document.querySelector('#rating-breakdown');
  if (!breakdown) return;
  breakdown.open = true;
  breakdown.querySelector('summary').focus({ preventScroll: true });
  breakdown.scrollIntoView({ block: 'nearest' });
}

let privateResult = null;
let demoReview = null;
let privatePractice = false;

function targetPicker() {
  return `<label class="field">Review against
      <select name="scope">
        <option value="general">General resume quality</option>
        ${state.jobs.filter(job => job.open).map(job => option(job.id, job.title, '')).join('')}
        <option value="custom">A role I specify</option>
      </select>
    </label>
    <div class="custom-target" hidden>
      <label class="field">Target role<input name="title" placeholder="e.g. Data analyst" maxlength="100" disabled></label>
      <label class="field">Required skills<input name="skills" maxlength="550" placeholder="SQL, Excel, Tableau" disabled></label>
      <small>Separate skills with commas. Include only requirements listed for this job.</small>
      <label class="field">Job description (optional)<textarea name="description" rows="4" maxlength="4500" placeholder="Paste the role responsibilities and requirements. Leave out contact details." disabled></textarea></label>
    </div>`;
}

function selectedTarget(form) {
  const scope = form.elements.scope.value;
  if (scope === 'general') return {};
  if (scope === 'custom') return {
    title: form.elements.title.value.trim(),
    description: form.elements.description.value.trim(),
    skills: form.elements.skills.value.split(',').map(s => s.trim()).filter(Boolean),
  };
  const job = getJob(scope);
  return demo ? { title: job.title, skills: job.skills } : { jobId: scope };
}

function targetForm(saved) {
  const existing = saved && !demo;
  return `<form id="private-form" class="coach-form" data-revision="${existing ? saved.revision : ''}">
    ${!existing ? resumePicker() : ''}
    ${demo ? button('Use sample resume', 'sample-resume', 'file-earmark-pdf') : ''}
    ${targetPicker()}
    ${reviewQuestionField()}
    <p class="coach-privacy">${icon('shield-lock')} <span>${demo ? 'Use fictional data. This demo keeps results only on this page.' :
      'Only you can view this review. Nothing is sent to a recruiter.' +
      (sessionInfo.aiEnabled ? ' Selected excerpts may go to an external AI provider for additional guidance.' : ' SmartHire reviews your resume automatically when you choose review.')}</span></p>
    <p class="form-error" role="alert" hidden></p>
    <div class="actions">
      <button type="submit" class="btn primary">${icon('stars')} ${existing ? 'Review saved resume' : demo ? 'Review resume' : 'Save and review'}</button>
      ${!existing && !demo ? '<button type="submit" class="btn secondary" value="save">Save only</button>' : ''}
    </div>
  </form>`;
}

function reviewFileInfo(saved) {
  return `<section class="panel saved-document">
    ${square('file-earmark-text','purple')}
    <div><h3>${escapeHtml(saved.filename)}</h3>
      <p>${Math.ceil(saved.size / 1024).toLocaleString()} KB · ${demo ? 'Demo' : 'Private'} · ${dateLabel(saved.uploaded, true)}</p>
    </div>
    <div class="actions">
      ${demo ? button('Review another resume', 'reset-review','arrow-repeat') :
      `<a class="btn secondary" href="/api/me/resume/${saved.revision}" download>${icon('download')} Download</a>
      ${button('Replace file', 'save-file', 'arrow-repeat', 'secondary', saved.revision)}
      ${button('Remove', 'remove-file', 'trash', 'secondary', saved.revision)}`}
    </div>
  </section>`;
}

function loadPrivateReview(review) {
  const request = privateResult = { id: review.id };
  api('/me/reviews/' + review.id).then(result => {
    request.detail = result;
  }).catch(error => {
    request.error = error.message;
  }).finally(() => {
    if (role === 'applicant' && currentPage()[0] === 'resume' && privateResult === request) render();
  });
}

function myResumePage() {
  if (sessionInfo.apiOnly && !demo) return studioPage();
  const saved = demo ? demoReview : state.savedResume;
  const review = saved?.review;
  const heading = pageHeading('My resume', 'Get a private review and prepare for interviews before you apply.',
    '<a class="btn secondary" href="#browse">Browse jobs ' + icon('arrow-right') + '</a>');
  const file = saved ? reviewFileInfo(saved) : '';
  if (!review || review.processing === 'Needs attention') {
    return heading + file + `<div class="coach-grid">
      <section class="panel coach-entry">
        <div class="review-panel-title">${square('stars','purple')}<h2>Resume review</h2></div>
        ${review?.issue ? `<p class="form-error">${escapeHtml(review.issue)} Replace your file and try again.</p>` : ''}
        ${targetForm(saved)}
      </section>
      <section class="panel coach-benefits">
        <h2>What you’ll get</h2>
        ${[
          ['graph-up', 'Resume rating and ATS checks', 'Check readable text and section headings. Compare skills against a job and see which need examples.'],
          ['pencil-square', 'Specific edits', 'Find missing details, weak bullets and examples worth highlighting.'],
          ['chat-square-text', 'Interview questions and answers', 'Prepare tailored questions with your AI provider, rehearse your answers and download feedback.'],
        ].map(([glyph, title, copy]) => `<div>${square(glyph, 'purple')}<div><h3>${title}</h3><p>${copy}</p></div></div>`).join('')}
      </section>
    </div>`;
  }
  if (review.processing !== 'Ready') return heading + file + `<section class="panel coach-loading" role="status">
    ${square('stars','purple')}<div><h2>Reviewing your resume</h2><p>Checking your examples and preparing interview questions. This page updates automatically.</p></div>
  </section>`;
  if (privateResult?.id !== review.id) loadPrivateReview(review);
  if (!privateResult.detail) return heading + file + `<div class="panel coach-loading" role="status">${privateResult.error ?
    escapeHtml(privateResult.error) + button('Retry', 'retry-private') : 'Opening your review…'}</div>`;
  const candidate = currentPrivateCandidate();
  const coaching = candidate.coaching;
  const rating = coaching.rating.score;
  const general = candidate.score == null;
  const title = review.target.title;
  const first = coaching.edits[0];
  const ats = candidate.ats;
  const sections = [['review','Review'], ...(ats ? [['ats','ATS checks']] : []),
    ['interview','Interview'], ...(demo ? [] : [['plan','Action plan'],['coach','Ask coach']])];
  const section = privatePractice ? 'interview' :
    privateResult.section && sections.some(([id]) => id === privateResult.section) ? privateResult.section : 'review';
  return `<div class="review-page results">
    <header class="result-top">
      <div><small>${icon('shield-lock')} Private review</small>
        <h1 dir="auto">${e(title)}</h1>
        <div class="result-meta"><bdi>${e(saved.filename)}</bdi> · ${e(candidate.source === 'Local rules' ? 'SmartHire checklist' : candidate.source)}</div>
      </div>
      <div class="actions">${demo ? '' : button('Upload new resume','save-file','cloud-arrow-up','primary',saved.revision) + button('Change target', 'change-target', 'arrow-repeat')}
        <details class="file-actions"><summary>File options</summary>${file}</details>
      </div>
    </header>
    <nav class="result-tabs" aria-label="Resume sections">${sections.map(([id,label]) =>
      `<button type="button" data-tool="result-section" data-key="${id}" aria-pressed="${section===id}">${label}</button>`).join('')}</nav>
    ${section === 'review' ? autoProgress(review.automatic) : ''}
    ${section === 'review' ? `<div class="result-grid">
      <section class="panel first-edit">
        <small>${icon('pencil-square')} First improvement</small>
        <h2 dir="auto">${e(first?.title || 'Review your examples')}</h2>
        <p dir="auto">${e(first?.action || candidate.feedback)}</p>
        ${actionRow(tool('Edit my resume','from-review','pencil-square','btn primary'),
          tool('Build a skills plan','from-gaps','stars'))}
        ${first?.example ? `<details><summary>Example phrasing</summary><p dir="auto">${e(first.example)}</p></details>` : ''}
      </section>
      <section class="panel result-metrics">
        ${general ? '' : `<div><span>Skills found</span><strong dir="ltr">${candidate.skills.length} / ${review.target.skills.length}</strong></div>`}
        ${ats ? `<div><span>ATS checks</span><strong dir="ltr">${ats.checks.filter(([,ok])=>ok).length} / ${ats.checks.length}</strong></div>` : ''}
        <div><span>Writing quality</span><strong dir="ltr">${rating} / 100</strong></div>
        <button type="button" class="text-button" data-action="private-breakdown">See scoring breakdown ${icon('arrow-down-right')}</button>
      </section>
    </div>
    ${versionComparison(coaching.rating,title)}
    ${versionArchive(state.hub.versions)}
    ${feedbackPanel(candidate, coaching, true)}` : ''}
    ${section === 'interview' ? practicePanel(candidate, coaching, general ? 'your next interview' : title) : ''}
    ${section === 'ats' ? atsFindings(ats) + actionRow(tool('Edit my resume','from-review','pencil-square','btn primary')) : ''}
    ${section === 'plan' ? actionPlan(candidate) : ''}
    ${section === 'coach' ? reviewChatPanel('resume', review.id) : ''}
  </div>`;
}

function currentPrivateCandidate() {
  const saved = demo ? demoReview : state.savedResume;
  if (!saved?.review || !privateResult?.detail || privateResult.id !== saved.review.id) return null;
  return { ...privateResult.detail, ...(privateResult.detail.studio ? {coaching:studioCoaching(privateResult.detail.studio)} : {}), id: saved.review.id, applied: saved.uploaded, jobTitle: saved.review.target.title,
    skills: privateResult.detail.matched, mine: true, private: true };
}

function privateTab(practice, breakdown = false) {
  privatePractice = practice;
  if (privateResult) privateResult.section = practice ? 'interview' : 'review';
  render();
  if (breakdown) expandRating();
}

function replaceSavedDialog(revision) {
  if (sessionInfo.apiOnly) {
    if(state.savedResume?.revision !== revision) return notify('This resume has changed. Refresh and try again.');
    showDialog('Upload new resume','This replaces your private file and its report. Previous applications keep their submitted copies.',
      '<div class="dialog-main studio">'+studioForm(null,revision)+'</div>');
    return;
  }
  showDialog('Replace saved resume', 'This clears your private review. Previous applications keep their submitted copy.', `
    <form id="private-form" class="coach-form dialog-main" data-id="${revision}">
      ${resumePicker()} ${targetPicker()}
      ${reviewQuestionField()}
      ${sessionInfo.aiEnabled ? '<p>Selected excerpts may go to an external AI provider for additional guidance.</p>' : ''}
      <p class="form-error" role="alert" hidden></p>
      <div class="actions">${button('Cancel', 'close')}
        <button type="submit" class="btn primary">${icon('stars')} Replace and review</button>
        <button type="submit" class="btn secondary" value="save">Replace only</button>
      </div>
    </form>`);
}

async function savePrivateFile(form, submit) {
  if (form.dataset.busy) return;
  const body = new FormData(form);
  const saving = submit?.value === 'save';
  const existing = form.dataset.revision;
  if (form.dataset.id) body.set('previous', form.dataset.id);
  formError(form, '');
  const buttons = form.querySelectorAll('button[type="submit"]');
  form.dataset.busy = '1';
  buttons.forEach(button => button.disabled = true);
  const label = submit?.innerHTML;
  if (submit) submit.textContent = saving ? 'Saving…' : 'Reviewing…';
  try {
    const target = selectedTarget(form);
    const auto=body.get('autoConsent')==='yes';
    if (sessionInfo.apiOnly && !demo && !auto && !saving) {
      throw Error(form.querySelector('[data-automatic]')?.dataset.rev ? 'Confirm provider access to run an AI review.' : 'Connect an API key first, or save the file without analysis.');
    }
    const opts={};
    if(auto) {
      if(saving) throw Error('Choose review to run the API, or clear the API checkbox to save only.');
      opts.autoRevision=form.querySelector('[data-automatic]').dataset.rev;
      opts.autoConsent='yes';
      opts.autoLanguage=body.get('autoLanguage');
      body.set('autoRevision',opts.autoRevision);
      body.delete('question');
    }
    const question = demo || auto || sessionInfo.apiOnly ? '' : coachQuestion(form);
    if (saving && question) throw new Error('Choose review to include your question, or clear the question to save only.');
    if (!saving) body.set('target', JSON.stringify(target));
    if (demo) {
      const response = await api('/demo/review', { method: 'POST', body });
      if (leaving) return;
      if(demoReview && privateResult?.detail?.coaching)state.hub.previous={...privateResult.detail.coaching.rating,title:demoReview.review.target.title,created:demoReview.uploaded};
      demoReview = { filename: response.filename, size: response.size, uploaded: new Date().toISOString(),
        review: { id: response.id, processing: 'Ready', target: response.target } };
      privateResult = { id: response.id, detail: response.result };
    } else {
      await api(existing ? '/me/resume/' + existing + '/review' : '/me/resume',
        { method: 'POST', body: existing ? { ...target, ...opts, question, share: body.get('share') === 'yes' } : body });
      privateResult = null;
      await refreshWorkspace();
    }
    if (dialog.contains(form)) dialog.close();
    privatePractice = false;
    render();
    notify(saving ? 'Your resume was saved privately.' : 'Private review requested.');
  } catch (error) {
    formError(form, error.message);
  } finally {
    delete form.dataset.busy;
    buttons.forEach(button => button.disabled = false);
    if (submit) submit.innerHTML = label;
  }
}

function applicationResumePicker() {
  const saved = state.savedResume;
  if (!saved || demo) return resumePicker();
  return `<div class="resume-choice">
    <label class="field">Resume to submit
      <select name="savedResume">
        <option value="">Upload a new file</option>
        <option value="${saved.revision}">Use saved resume · ${escapeHtml(saved.filename)}</option>
      </select>
    </label>
    ${resumePicker()}
    <p class="saved-choice" hidden>${icon('file-earmark-text')} ${escapeHtml(saved.filename)} · Saved ${dateLabel(saved.uploaded, true)}</p>
  </div>`;
}
