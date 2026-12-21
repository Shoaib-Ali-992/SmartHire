// Private review and account controls. No credentials or resume text in browser storage.
function apiAllowance(usage) {
  if (!usage) return '';
  const cost = usage.priced ? '$' + Number(usage.cost).toFixed(5) : 'No estimate';
  return `<section class="allowance" aria-label="Today’s API usage">
    <div><h3>Today’s API usage</h3><small>${e(usage.date)} · UTC</small></div>
    <div><strong>${usage.calls} / ${usage.cap}</strong><small>Calls attempted</small></div>
    <div><strong>${usage.sent.toLocaleString()} / ${usage.received.toLocaleString()}</strong><small>Reported tokens in / out</small></div>
    <div><strong>${cost}</strong><small>Estimated for ${usage.priced} of ${usage.calls} calls</small></div>
    <progress value="${Math.min(usage.calls,usage.cap)}" max="${usage.cap}" aria-label="Daily API call allowance"></progress>
  </section>`;
}

function automaticChoice() {
  if (demo || !(sessionInfo.personalAI || sessionInfo.workspaceAI)) return '';
  return '<div data-automatic></div>';
}
function setAutomatic(active) {
  const shared=sessionInfo.workspaceAI;
  const choices=(sessionInfo.apiOnly ? [active,shared] : [shared,active]).filter(Boolean);
  document.querySelectorAll('[data-automatic]').forEach(node=>{
    const stamp=choices.map(x=>x.revision).join('/')||'empty';
    if(node.dataset.providers===stamp)return;
    node.dataset.providers=stamp;
    const selected=choices[0];
    const analyze=node.closest('form')?.querySelector('[data-analyze]');
    if(analyze)analyze.disabled=!selected;
    if(!selected){
      delete node.dataset.rev;
      node.innerHTML=sessionInfo.apiOnly ? '<div class="studio-connect"><strong>Connect a provider to run AI analysis</strong><a class="btn secondary" href="#api-key">Add API key</a></div>' : '<div class="release-row"><span>Private checklist included</span><a class="text-button" href="#api-key" data-rc-work>Connect API for a full review ↗</a></div>';
      return;
    }
    const title=x=>(x===shared?'Workspace':'Personal')+' · '+x.provider+' / '+x.model;
    node.innerHTML=`<div class="auto-choice">
      <div>${icon('stars')} <strong>${sessionInfo.apiOnly?'AI review and rewrite':'Optional full review'}</strong></div>
      ${choices.length>1 ? selectBox('Provider and billing','reviewSource',choices.map(x=>[x.revision,title(x)]),selected.revision)
        : '<bdi>'+e(title(selected))+'</bdi>'}
      <small data-source-note></small>
      <label class="sh-check"><input type="checkbox" name="autoConsent" value="yes">
        <span>Send filtered resume text, job requirements and checklist findings to the provider above for this review. Contact filtering can miss details. <span data-charge></span></span></label>
      <div data-auto-options hidden>${selectBox('Report language','autoLanguage',[['English','English'],['Urdu','اردو'],['Hindi','हिन्दी'],['Arabic','العربية'],['Spanish','Español'],['French','Français']],urdu?'Urdu':'English')}
        <small>Includes line edits, evidence gaps and interview practice. ${sessionInfo.apiOnly?'The editable resume is in English.':''}</small></div>
    </div>`;
    const source=node.querySelector('[name=reviewSource]');
    const choose=()=>{
      const revision=source?.value||selected.revision;
      const funded=revision===shared?.revision;
      node.dataset.rev=revision;
      node.querySelector('[data-source-note]').textContent=funded?'Covered by the workspace. No personal key required.':'Uses your personal API key. A rate limit may trigger one retry.';
      node.querySelector('[data-charge]').textContent=funded?'':'I agree to potential provider charges.';
      node.querySelector('[name=autoConsent]').checked=false;
      node.querySelector('[data-auto-options]').hidden=true;
      const other=node.closest('form')?.querySelector('.rc-upload');
      if(other)other.hidden=false;
    };
    source?.addEventListener('change',choose);
    choose();
  });
}
document.addEventListener('change', event=>{
  const check=event.target;
  if(check.name !== 'autoConsent')return;
  const root=check.closest('[data-automatic]');
  root.querySelector('[data-auto-options]').hidden=!check.checked;
  const other=check.form.querySelector('.rc-upload');
  if(other) other.hidden=check.checked;
});
function autoProgress(status) {
  if (!status) return '';
  const pending = ['Queued','Running','Retrying'].includes(status);
  const done = status === 'Ready';
  return `<div class="release-row pipeline" role="status">
    <div><strong>${icon(done?'check-circle':'stars')} API review · ${e(status)}</strong>
    <p>${done?'Your edits and interview guide are saved with this review.':pending?
      'Your checklist is ready. Your API report will appear here automatically.':
      status==='Incomplete response'?'The provider stopped early. Your checklist remains available. Try asking for one section at a time.':
      'Your checklist is available. If you used a workspace report, ask your administrator to check usage and provider access.'}</p></div>
    ${done?tool('Open report','result-section','arrow-right','btn primary','coach'):pending?'<span class="waiting-dot"></span>':'<a href="#api-key" class="btn secondary">API settings</a>'}
  </div>`;
}

function versionArchive(versions) {
  if(!versions?.length) return '';
  return `<details class="panel workspace-fold history-panel"><summary>Review history · ${versions.length} previous</summary>
    <p>Only the scores, criteria, dates and target titles are retained here. Compare the same target for a useful trend.</p>
    ${versions.map(v=>`<details><summary>${e(v.target)} · ${dateLabel(v.created,true)} · ${v.score}/100</summary>
      ${v.criteria.map(item=>pct(e(item.label),item.earned,item.max)).join('')}</details>`).join('')}</details>`;
}

function pipelineSummary(candidates) {
  if(!candidates.length)return '';
  const meetings = candidates.map(c => state.hub.meetings?.[c.id]?.stage);
  const counts = [
    ['Applications',candidates.length],
    ['Shortlisted now',candidates.filter(c=>c.status==='Shortlisted').length],
    ['Interview scheduled',meetings.filter(v=>v==='Interview scheduled').length],
    ['Interview completed',meetings.filter(v=>v==='Interview completed').length],
    ['Offers recorded',meetings.filter(v=>v==='Offer letter').length],
  ];
  return `<section class="panel pipeline-overview"><div class="release-row"><h2>Hiring pipeline</h2><small>Share of all applications · stages may overlap</small></div>
    <div class="stage-grid">${counts.map(([label,n],i)=>`<button type="button" data-action="pipeline-filter" data-id="${['all','Shortlisted',...hiringStages][i]}">
      <span>${label}</span><strong>${n}</strong>${icon('arrow-up-right')}
      <progress aria-label="${label}" value="${n}" max="${candidates.length}"></progress></button>`).join('')}</div></section>`;
}

toolHandlers.speak = (_,btn) => {
  const synth = window.speechSynthesis;
  synth.cancel();
  const text = practiceSession.questions[practiceSession.rounds.length];
  const speech = new SpeechSynthesisUtterance(text);
  speech.lang = /[\u0600-\u06ff]/.test(text) ? 'ur-PK' : 'en-US';
  const voice = synth.getVoices().find(v=>v.localService && v.lang.slice(0,2)===speech.lang.slice(0,2));
  if(!voice) return notify('No offline voice available for this language on your device.');
  speech.voice=voice;
  synth.speak(speech);
};
window.addEventListener('hashchange',()=>window.speechSynthesis?.cancel());

function googleCalendar(meeting) {
  if(!meeting?.start_at || meeting.stage!=='Interview scheduled') return '';
  const start = new Date(meeting.start_at);
  const fmt = d=>d.toISOString().replace(/[-:]/g,'').slice(0,15)+'Z';
  const params = new URLSearchParams({action:'TEMPLATE',text:'Interview',dates:fmt(start)+'/'+fmt(new Date(start.getTime()+3600000))});
  return `<a class="text-button" target="_blank" rel="noopener noreferrer" href="https://calendar.google.com/calendar/render?${e(params.toString())}">Google Calendar · time only ↗</a>`;
}

toolHandlers['ai-compose'] = async (kind, btn) => {
  const config=await api('/personal-ai');
  if(!config.active) return notify('Connect a personal key on the API Key page first.');
  const isJob=kind==='job';
  const form=btn.closest('form') || document.querySelector('[data-sh=writer]');
  const values=Object.fromEntries(new FormData(form));
  const parts=isJob ? ['title','skills','experience','mode','type'] :
    ['target','company','work','projects','skills','education','motivation'];
  const prompt=isJob?'Draft a concise inclusive job description under 1400 characters based only on these role details.':
    'Write a concise cover letter in plain text, without personal contact details or invented claims.';
  const question=prompt+'\n'+parts.map(k=>k+' · '+(values[k]||'')).join('\n');
  if(!values[isJob?'title':'target']?.trim())return notify('Enter the role first.');
  if(question.length>7000)throw Error('Shorten the experience and skill details.');
  if(!confirm(`Send ${parts.join(', ')} to ${config.options[config.active.provider]} using your session key? Provider charges may apply. Review your fields for private information first.`)) return;
  const field=isJob?form.elements.description:document.getElementById('sh-letter');
  const initial=field.value;
  btn.textContent='Drafting…';
  try{
    const result=await post('/personal-ai/'+(isJob?'job':'practice'),{question,revision:config.active.revision,consent:true});
    if(!field.isConnected || !btn.isConnected || leaving) return;
    const draft=result.answer.trim();
    if(draft.length>(isJob?1500:10000))return notify('Draft exceeds the field limit. Ask for a shorter version.');
    if(field.value!==initial || initial.trim()){
      if(!confirm('Replace the current draft with this suggestion?\n\n'+draft))return;
    }
    field.value=draft;
    field.dispatchEvent(new Event('input',{bubbles:true}));
    field.focus();
  }finally{btn.textContent=isJob?'Draft with API':'Write with API';}
};


function evidenceGrid(job, records) {
  if(!records.length)return '';
  return `<details class="workspace-fold"><summary>Compare skill evidence · ${records.length} records</summary>
    <div class="evidence-scroll" tabindex="0" role="region" aria-label="Skill evidence table">
    <table><thead><tr><th scope="col">Record</th>${job.skills.map(s=>`<th scope="col">${e(s)}</th>`).join('')}</tr></thead>
    <tbody>${records.map(c=>`<tr><th scope="row">${e(c.name)}</th>${job.skills.map(skill=>{
      const match=it=>it.toLowerCase()===skill.toLowerCase();
      return `<td>${c.skills.some(match)?'<b>Found</b>':c.missing.some(match)?'Verify':'Not checked'}</td>`;
    }).join('')}</tr>`).join('')}</tbody></table></div>
    <small>Found means the document mentions the skill. Check depth and context with the applicant.</small></details>`;
}
