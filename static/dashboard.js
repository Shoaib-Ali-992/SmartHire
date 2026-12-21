// The dashboard uses the same role-scoped data as the linked pages.
let dashboardRenderedAt = 0;
// Polls can return identical records even when a meeting has started or a date changed.
function dashboardExpired() {
  const page = currentPage()[0];
  if (!['home','overview'].includes(page)) return false;
  const now = Date.now();
  if (page === 'home' && new Date(now).toDateString() !== new Date(dashboardRenderedAt).toDateString()) return true;
  if (page === 'overview' && Math.floor(now / DAY) !== Math.floor(dashboardRenderedAt / DAY)) return true;
  return Object.values(state.hub.meetings || {}).some(meeting => {
    const start = Date.parse(meeting.start_at);
    return meeting.stage === 'Interview scheduled' && start >= dashboardRenderedAt && start < now;
  });
}

function upcomingInterviews(applications) {
  const now = Date.now();
  return applications.map(candidate => ({candidate, meeting:state.hub.meetings?.[candidate.id]}))
    .filter(({meeting}) => meeting?.stage === 'Interview scheduled' && Date.parse(meeting.start_at) >= now)
    .sort((a,b) => Date.parse(a.meeting.start_at) - Date.parse(b.meeting.start_at));
}

function resumeSpotlight() {
  const file = demo ? demoReview : state.savedResume;
  const review = file?.review;
  const ready = review?.processing === 'Ready' && (!sessionInfo.apiOnly || demo || Number.isFinite(review.writingScore));
  const score = demo ? privateResult?.detail?.coaching?.rating?.score : review?.writingScore;
  const rated = ready && Number.isFinite(score) && score >= 0 && score <= 100;
  let title = 'Get your first resume review';
  let description = 'Upload a PDF or DOCX for a writing score, practical edits and interview questions.';
  let label = 'Upload resume';
  if (ready) {
    title = review.target.title;
    description = 'Review your writing score and see which edits to make next.';
    label = 'View my review';
  } else if (review?.processing === 'Needs attention') {
    title = 'Check your resume file';
    description = 'Open the upload details to see what went wrong and replace your file.';
    label = 'Check file';
  } else if (review && sessionInfo.apiOnly && review.processing==='Ready' && !['Queued','Running','Retrying'].includes(review.automatic)) {
    title = 'Your resume is saved';
    description = 'Open your resume to set up or retry the API review.';
    label = 'Review saved resume';
  } else if (review) {
    title = 'Reviewing your resume';
    description = 'Your review will appear here when it’s ready.';
    label = 'View progress';
  } else if (file) {
    title = 'Your resume is saved';
    description = 'Choose a job or start a general review of your saved file.';
    label = 'Review saved resume';
  }
  return `<section class="home-review">
    <div class="home-copy">
      <span class="home-label">${icon('shield-lock')} Private review</span>
      <h2 dir="auto" ${ready && title!=='General resume review'?'translate="no"':''}>${e(title)}</h2>
      <p>${description}</p>
      <a class="btn" href="#resume" data-action="home-review" data-id="review">${icon(file?'file-earmark-text':'cloud-arrow-up')}${label}</a>
    </div>
    ${rated ? `<div class="home-score">
      <svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="54"/>
        <circle cx="60" cy="60" r="54" pathLength="100" stroke-dasharray="${score} 100" transform="rotate(-90 60 60)"/></svg>
      <strong dir="ltr">${score}<small>/100</small></strong><span>Writing score</span>
    </div>` : `<div class="home-document" aria-hidden="true">${icon('file-earmark-person')}${icon('stars')}${icon('check-circle-fill')}</div>`}
  </section>`;
}

function readyForPlan(review) { return review?.processing==='Ready' && (!sessionInfo.apiOnly || Number.isFinite(review.writingScore)); }

function applicantHome() {
  const first = demo ? '' : sessionInfo.user.name.trim().split(/\s+/)[0];
  const applications = state.candidates.filter(c => c.mine).sort(sortNewest);
  const meetings = upcomingInterviews(applications);
  const next = meetings[0];
  const jobs = state.jobs.filter(j => j.open);
  const saved = jobs.filter(j => state.hub.saved.includes(j.id));
  const applied = new Set(applications.map(c => c.jobId));
  const available = jobs.filter(j => !applied.has(j.id)).sort((a,b) =>
    (a.deadline || '9999').localeCompare(b.deadline || '9999') || Date.parse(b.created)-Date.parse(a.created));
  const review = state.savedResume?.review;
  const progress = readyForPlan(review) ? Number(review.completed) : null;
  const stats = [
    ['Open roles',jobs.length,'briefcase','purple','browse'],
    ['Saved jobs',saved.length,'bookmark','orange','saved'],
    ['My applications',applications.length,'file-earmark-text','blue','applications'],
    ['Upcoming interviews',meetings.length,'calendar3','mint',next ? reviewLink(next.candidate.id,'details').slice(1) : 'applications'],
  ];
  const roleTitle = c => e(c.jobTitle || getJob(c.jobId)?.title || 'Application');
  const applicationRows = applications.slice(0,4).map(c => `
    <a class="home-row" href="${reviewLink(c.id)}">
      ${square('briefcase','purple')}
      <div><strong dir="auto" translate="no">${roleTitle(c)}</strong>
      <small><span>Applied</span> ${dateLabel(c.applied)}</small></div>
      ${statusBadge(c.status)}${icon('chevron-right')}
    </a>`).join('');
  const openings = available.slice(0,3).map(j => `
    <button class="home-row" type="button" data-action="apply" data-id="${e(j.id)}">
      ${square(j.icon || 'briefcase',j.tone || 'purple')}
      <div><strong dir="auto" translate="no">${e(j.title)}</strong>
        <small>${e(j.team)} · ${e(j.mode)}</small></div>
      ${j.deadline ? `<small><span>Closes</span> ${dateLabel(j.deadline)} UTC</small>` : ''}
      ${icon('arrow-up-right')}
    </button>`).join('');
  const shortcuts = [
    ['builder','Resume builder','pencil-square','blue'],
    ['mock','Mock interview','mic','purple'],
    ['career','Career plan','stars','mint']
  ];
  return `<div class="home-dashboard">
    <header class="home-heading"><h1><span>${first?'Welcome,':'My dashboard'}</span> <bdi translate="no">${e(first)}</bdi></h1>
      <div>${icon('calendar3')} ${dateLabel(new Date().toISOString())}</div></header>
    ${starterGuide()}
    <div class="home-columns">
      ${resumeSpotlight()}
      <section class="panel home-next">
        ${next ? `<span class="home-label">${icon('calendar3')} Next interview</span>
          <h2 dir="auto" translate="no">${roleTitle(next.candidate)}</h2>
          <p>${dateLabel(next.meeting.start_at,true)}</p>
          <a class="text-button" href="${reviewLink(next.candidate.id,'details')}">View interview ${icon('arrow-right')}</a>` :
          `<span class="home-label">${icon('mic')} Interview practice</span>
          <h2>Practice your answers</h2>
          <p>Rehearse a role-specific question and get feedback on your answer.</p>
          ${textLink('Start practice','mock')}`}
      </section>
    </div>
    <nav class="home-stats" aria-label="Job search summary">${stats.map(([name,value,glyph,tone,target]) => `
      <a class="panel" href="#${target}">${square(glyph,tone)}<div><strong>${value}</strong><span>${name}</span></div>${icon('chevron-right')}</a>`).join('')}
    </nav>
    <div class="home-columns home-lower">
      <div>
        <section class="panel home-list">
          <header><h2>Recent applications</h2>${textLink('View all','applications')}</header>
          ${applicationRows || `<p>Track each application here after you apply.</p>`}
        </section>
        <section class="panel home-list">
          <header><h2>Open roles</h2>${textLink('Browse jobs','browse')}</header>
          ${openings || `<p>${jobs.length?'You’ve applied to all current openings.':'There are no open roles today.'}</p>`}
        </section>
      </div>
      <section class="panel home-list home-tools">
        <header><h2>Career tools</h2></header>
        ${Number.isFinite(progress) ? `<a href="#resume" data-action="home-review" data-id="plan" class="home-progress"><strong>Action plan</strong>
          <span dir="ltr">${progress} / 6</span><progress aria-label="Steps completed" value="${progress}" max="6"></progress></a>` : ''}
        ${shortcuts.map(([page,name,glyph,tone])=>`<a class="home-row" href="#${page}">${square(glyph,tone)}<strong>${name}</strong>${icon('chevron-right')}</a>`).join('')}
      </section>
    </div>
  </div>`;
}

// Use UTC calendar days throughout, including the date filters on Candidates.
function activityBuckets(now = Date.now()) {
  const end = Math.floor(now / DAY) * DAY;
  const span = chartPeriod / 7;
  const iso = ms => new Date(ms).toISOString().slice(0,10);
  return Array.from({length:7}, (_,index) => {
    const last = end - (6-index) * span * DAY;
    const from = iso(last - (span-1)*DAY), to = iso(last);
    const value = state.candidates.filter(c => {
      const day = c.applied.slice(0,10);
      return day >= from && day <= to;
    }).length;
    const label = new Date(last).toLocaleDateString('en-US',{timeZone:'UTC',month:'short',day:'numeric'});
    return {value,label,from,to};
  });
}

function updateActivityTable(buckets) {
  const table = document.querySelector('.activity-data');
  if (!table) return;
  const total = buckets.reduce((n,b) => n + b.value,0);
  table.querySelector('summary strong').textContent = total;
  const rows = table.querySelector('tbody');
  const html = buckets.map(({from,to,value}) => `<tr>
    <th scope="row" dir="ltr">${dateLabel(from)}${from===to?'':` – ${dateLabel(to)}`}</th>
    <td>${value}</td>
    <td>${value ? `<button type="button" class="text-button" data-action="activity-range" data-id="${from}/${to}">View ${icon('arrow-right')}</button>` : '—'}</td>
  </tr>`).join('');
  if (rows.dataset.period !== String(chartPeriod) || rows.dataset.counts !== buckets.map(b=>b.value).join() || rows.dataset.end !== buckets[6].to) {
    rows.innerHTML = html;
    rows.dataset.period = chartPeriod;
    rows.dataset.counts = buckets.map(b=>b.value).join();
    rows.dataset.end = buckets[6].to;
  }
}

const hiringStages = ['Interview scheduled','Interview completed','Offer letter'];
function filterPipeline(id) {
  clearFilters();
  if (id==='Shortlisted') filters.status = id;
  if (hiringStages.includes(id)) filters.stage = id;
  go('candidates');
}
