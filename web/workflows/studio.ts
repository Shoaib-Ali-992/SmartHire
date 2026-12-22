// The private studio displays provider reports only. File parsing never supplies a rating.
function studioForm(file, previous='') {
  const target = state.savedResume?.review?.target;
  const custom = target && target.title !== 'General resume review' && !target.job_id;
  const scope = target?.job_id && getJob(target.job_id)?.open ? target.job_id : custom ? 'custom' : 'general';
  return `<form id="private-form" class="studio-form" data-id="${e(previous)}" data-revision="${e(file?.revision)}">
    ${file ? '' : `<label class="studio-drop">
      <input type="file" name="resume" required accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document">
      ${icon('cloud-arrow-up')}<strong>Choose a resume or drop it here</strong><small>PDF or DOCX · Up to 5 MB</small>
    </label>`}
    <label class="field">Review against<select name="scope">
      ${option('general','General resume quality',scope)}
      ${state.jobs.filter(j=>j.open).map(j=>option(j.id,j.title,scope)).join('')}
      ${option('custom','Custom role or job description',scope)}</select></label>
    <div class="custom-target" ${custom?'':'hidden'}>
      ${field('Target role','title',custom?target.title:'','text','maxlength="100" '+(custom?'required':'disabled'))}
      ${field('Required skills (optional)','skills',custom?target.skills.join(', '):'','text','maxlength="550" placeholder="SQL, Excel, Tableau" '+(custom?'':'disabled'))}
      ${field('Job description (optional)','description',custom?target.description:'','area','maxlength="4500" rows="4" '+(custom?'':'disabled'))}
    </div>
    ${automaticChoice() || '<p>API reviews are currently unavailable. You can still save your resume.</p>'}
    <p class="form-error" role="alert" hidden></p>
    <div class="actions"><button type="submit" class="btn primary" data-analyze disabled>${icon('stars')}${previous?'Replace and analyze':'Analyze resume'}</button>
    ${file?'':`<button type="submit" value="save" class="btn secondary">${previous?'Replace only':'Save only'}</button>`}</div>
    <small>${icon('shield-lock')} Private to your account. Saving alone never calls a provider.</small>
  </form>`;
}

document.addEventListener('change',({target})=>{
  const drop=target.closest('.studio-drop');
  if(!drop) return;
  const file=target.files?.[0];
  drop.querySelector('strong').textContent=file?.name || 'Choose a resume or drop it here';
  drop.querySelector('small').textContent=file ? Math.ceil(file.size/1024)+' KB · Choose another file' : 'PDF or DOCX · Up to 5 MB';
  target.setCustomValidity(file && (file.size>5242880 || !/\.(pdf|docx)$/i.test(file.name))?'Choose a PDF or DOCX up to 5 MB.':'');
});

function studioIntro() {
  return `<aside class="panel studio-intro"><div class="studio-art" aria-hidden="true">
    <div><i></i><b></b><b></b><b></b><b></b><b></b>${icon('stars')}</div></div>
    <h2>Inside your report</h2>
    ${[['bar-chart-line','Score breakdown','See what earned points across five writing criteria.'],
       ['pencil-square','Editable ATS resume','Review rewritten sections and export to Word or PDF.'],
       ['chat-square-text','Interview preparation','Practice questions based on your actual experience.']]
      .map(([glyph,title,copy])=>`<div class="studio-benefit">${square(glyph,'purple')}<div><h3>${title}</h3><p>${copy}</p></div></div>`).join('')}
  </aside>`;
}

function studioPage() {
  const file=state.savedResume, review=file?.review;
  const processing=review && review.processing!=='Needs attention' &&
    (review.processing!=='Ready' || ['Running','Queued','Retrying'].includes(review.automatic));
  const ready=readyForPlan(review) && review.automatic==='Ready';
  const title=ready?'AI resume review':'Resume studio';
  const fileActions=file ? `<div class="actions">
    ${button('Upload new resume','save-file','cloud-arrow-up','primary',file.revision)}
    <details class="file-actions"><summary>File options</summary>
      <div class="studio-options"><a class="btn secondary" href="/api/me/resume/${e(file.revision)}" download>${icon('download')} Download original</a>
      ${button('Remove','remove-file','trash','secondary',file.revision)}</div>
    </details></div>` : `<a class="btn secondary" href="#builder">${icon('pencil-square')} Build from notes</a>`;
  const heading=`<header class="studio-heading"><div><h1>${title}</h1>${file?
    `<p>${icon('file-earmark-text')} <bdi translate="no">${e(file.filename)}</bdi> · ${dateLabel(file.uploaded,true)}</p>`:
    '<p>Upload your resume or start with a few notes.</p>'}</div>${fileActions}</header>`;
  let content;
  if(processing) {
    content=`<section class="panel studio-wait" role="status">${square('stars','purple')}<div><h2>${review.processing!=='Ready'?'Reading your resume':'Waiting for the AI report'}</h2>
      <p>${review.automatic==='Retrying'?'Your provider is busy. One retry is scheduled.':'You can leave this page. Your report will appear automatically.'}</p></div></section>`;
  } else if(!ready) {
    const messages={
      'Limit reached':'Your API allowance has been used. Check your usage before trying again.',
      'Access denied':'Your provider rejected access. Check your key and model permissions.',
      'Provider limit':'Provider quota reached. Check your provider account before retrying.',
      'Incomplete response':'The provider stopped early. Choose a model with a larger output limit.',
      'Unverified response':'The report was incomplete or included unsupported evidence. No score was saved.',
      'Cancelled':'Your API session changed. Connect your key and try again.',
      'Check provider':'No usable reply. Check your key, model and provider availability.',
      'Unavailable':'This API connection is unavailable. Check API settings.'
    };
    const error=review?.issue || messages[review?.automatic];
    content=`<div class="studio-columns">
      <section class="panel studio-upload" data-workbench>
        <h2>${file?'Analyze your saved resume':'Upload your resume'}</h2>
        ${error?`<p class="studio-warning" role="alert">${e(error)} <a href="#api-key">API settings</a></p>`:''}
        ${review?.processing==='Needs attention'?button('Choose another file','save-file','cloud-arrow-up','secondary',file.revision):studioForm(file)}
      </section>${studioIntro()}</div>`;
  } else {
    if(privateResult?.id!==review.id) loadPrivateReview(review);
    content=privateResult?.detail?.studio ? studioReport(currentPrivateCandidate()) :
      `<section class="panel studio-wait" role="status">${privateResult?.error?e(privateResult.error)+button('Retry','retry-private'):'Opening your AI report…'}</section>`;
  }
  return `<div class="studio">${heading}${content}</div>`;
}

function studioCoaching(report) {
  const criteria=[...report.rating.criteria].sort((a,b)=>a.earned/a.max-b.earned/b.max);
  return {rating:report.rating,practice:report.practice,edits:criteria.slice(0,3).map(c=>
    ({title:c.label,action:c.reason,example:c.quote}))};
}
function studioList(items) {
  return `<ul>${items.map(s=>`<li dir="auto">${e(s)}</li>`).join('')}</ul>`;
}
function studioReport(candidate) {
  const r=candidate.studio, rating=r.rating;
  const page=privatePractice?'interview':privateResult.section||'review';
  const nav=[['review','Review'],['ats','ATS checks'],['interview','Interview'],['plan','Action plan'],['coach','Ask coach']];
  const tabs=`<nav class="result-tabs" aria-label="Resume sections">${nav.map(([id,label])=>
    `<button type="button" data-tool="result-section" data-key="${id}" aria-pressed="${page===id}">${label}</button>`).join('')}</nav>`;
  if(page==='coach')return tabs+reviewChatPanel('resume',candidate.id);
  if(page==='plan')return tabs+actionPlan(candidate);
  const useDraft=tool('Edit AI resume','from-review','pencil-square','btn primary');
  if(page==='interview') return tabs+`<section class="panel studio-sheet"><div class="release-row"><h2>Interview preparation</h2>
    ${tool('Practice questions','plan-practice','mic','btn primary')}</div>
    ${r.practice.map((q,i)=>`<article class="studio-item"><h3 dir="auto">${i+1}. ${e(q.question)}</h3>
    ${q.focus?`<p class="brief-label" dir="auto">${e(q.focus)}</p>`:''}
    <strong>Answer outline</strong><p dir="auto">${e(q.outline)}</p><strong>Follow-up</strong><p dir="auto">${e(q.follow_up)}</p>
    ${q.pitfall?`<div class="studio-before"><strong>${accountText('Avoid','احتیاط')}</strong><p dir="auto">${e(q.pitfall)}</p></div>`:''}</article>`).join('')}</section>`;
  if(page==='ats'){
    const a=candidate.ats;
    return tabs+`<div class="studio-columns"><section class="panel studio-sheet"><h2>File readability</h2>
      <p>These checks describe extracted text. Actual applicant tracking systems may read the file differently.</p>
      ${a.checks.map(([label,ok,note])=>`<div class="studio-check">${square(ok?'check-lg':'exclamation-circle',ok?'mint':'orange')}
        <div><h3>${e(label)}</h3><p>${ok?'Detected':e(note)}</p></div></div>`).join('')}</section>
      <section class="panel studio-sheet"><h2>Target skills</h2>
      ${candidate && state.savedResume.review.target.skills.length?
        [['In examples',a.in_examples],['Listed only',a.listed_only],['Missing evidence',a.missing]].map(([name,x])=>
          `<h3>${name}</h3>${x.length?tags(x):'<p>None</p>'}`).join(''):'<p>Choose a role with required skills to compare terms.</p>'}
      ${tool('Change target','studio-target','arrow-repeat')}${useDraft}</section></div>`;
  }
  return tabs+`<section class="studio-hero">
    <div class="studio-gauge"><svg viewBox="0 0 110 110" aria-hidden="true"><circle cx="55" cy="55" r="49"/><circle cx="55" cy="55" r="49" pathLength="100" stroke-dasharray="${rating.score} 100" transform="rotate(-90 55 55)"/></svg>
      <strong dir="ltr">${rating.score}<small>/100</small></strong><span>Writing score</span></div>
    <div><small>${icon('stars')} ${e(r.provider)} · <bdi>${e(r.model)}</bdi></small>
      <h2 dir="auto">${e(candidate.jobTitle)}</h2><p dir="auto">${e(r.assessment)}</p>
      <div class="actions">${useDraft}${tool('Change target','studio-target','arrow-repeat','btn secondary')}</div></div>
  </section>
  ${premiumOverview(r)}
  <div class="studio-columns">
    <section class="panel studio-sheet"><h2>Priority edits</h2>
    ${r.changes.map((x,i)=>`<article class="studio-item">
      <h3>${i+1}. <span dir="auto">${e(x.why)}</span></h3>
      <div class="studio-before"><strong>Before</strong><p dir="auto" translate="no">${e(x.before)}</p></div>
      <div class="studio-after"><strong>After</strong><p dir="auto">${e(x.after)}</p></div></article>`).join('')}
      ${r.gaps.length?`<h3>Evidence to add</h3>${studioList(r.gaps)}`:''}
    </section>
    <aside class="panel studio-sheet"><h2>Score breakdown</h2><p>Expand a criterion to see the evidence and suggested edit.</p>
      ${rating.criteria.map((c,i)=>`<details class="studio-criterion" ${i===0?'open':''}><summary>
        ${icon('chevron-down')} ${e(c.label)} <b dir="ltr">${c.earned} / ${c.max}</b>
        <progress value="${c.earned}" max="${c.max}" aria-label="${e(c.label)}"></progress></summary>
        ${c.quote?`<blockquote dir="auto" translate="no">${e(c.quote)}</blockquote>`:''}<p dir="auto">${e(c.reason)}</p></details>`).join('')}
      <small>Writing quality for this target. This is not a hiring prediction or an ATS pass rate.</small>
    </aside>
  </div>
  ${studioPrompts(r)}
  ${versionComparison(rating,candidate.jobTitle)}${versionArchive(state.hub.versions)}`;
}
function studioPrompts(data) {
  if(!data?.questions?.length && !data?.ideas?.length)return '';
  return `<section class="panel studio-sheet studio-prompts">
    ${data.questions.length?`<h2>Details to confirm</h2>${studioList(data.questions)}`:''}
    ${data.ideas.length?`<h2>Project ideas</h2><p>These are suggestions for future work. They are excluded from the resume.</p>${studioList(data.ideas)}`:''}
  </section>`;
}
toolHandlers['studio-target']=()=>showDialog('Change target','A new target replaces the current report. The original file stays saved.',
  '<div class="dialog-main studio">'+studioForm(state.savedResume)+'</div>');


let studioBackup, studioHints, studioLetter='', studioRun=null;
function resetStudio() {
  studioBackup=studioHints=studioRun=null;
  studioLetter='';
}
function importStudio(candidate) {
  if((writer || writerDraft) && !confirm('Replace the draft in this tab with this AI resume?')) return;
  resetStudio();
  const p=candidate.profile;
  studioHints=candidate.studio;
  writer=null;
  writerDraft={...studioHints.draft, name:p.name||sessionInfo.user.name,
    contact:[...p.emails,...p.phones].join(' · ').slice(0,220)||sessionInfo.user.email,
    target:candidate.jobTitle==='General resume review'?'':candidate.jobTitle, theme:'Classic'};
  go('builder');
  notify('Check your name, contact details and every claim before exporting.');
}

function studioEditor() {
  const user=sessionInfo.user, profile=state.hub.profile;
  const data=writerDraft || {name:user.name, contact:user.email, skills:profile.skills, summary:profile.about};
  const area=(label,key,max,placeholder)=>field(label,key,data[key],'area',
    `rows="3" maxlength="${max}" dir="auto" placeholder="${e(placeholder)}"`);
  const block=(title,inside,open=false)=>`<details class="editor-section" ${open?'open':''}><summary>${title}${icon('chevron-down')}</summary>${inside}</details>`;
  return `<div class="studio" data-workbench>
    <header class="studio-heading"><div><h1>Resume builder</h1>
      <p>Start with short notes. Review the AI draft and edit any section.</p></div>
      <a class="btn secondary" href="#resume">${icon('file-earmark-text')} My resume</a></header>
    <div class="editor-grid">
      <section class="panel studio-sheet">
        <form data-sh="writer" class="studio-form" novalidate>
          <div class="editor-title"><h2>Your details</h2>${studioBackup?tool('Undo AI rewrite','studio-undo','arrow-counterclockwise','text-button'):''}</div>
          <div class="form-grid">
            ${field('Full name','name',data.name,'text','required maxlength="120" autocomplete="name"')}
            ${field('Target role','target',data.target,'text','maxlength="100" placeholder="Required for AI writing"')}
          </div>
          ${field('Contact and links','contact',data.contact,'text','required maxlength="220" placeholder="Email · Phone · Location · Portfolio"')}
          ${field('Skills','skills',data.skills,'text','maxlength="1000" placeholder="Python, Excel, SQL"')}
          ${area('Experience','work',4500,'One fact per line. Include employers, dates and what you did.')}
          ${area('Projects','projects',4000,'Project name, your contribution, tools and results. Leave blank for project ideas.')}
          ${area('Education','education',1000,'Degree, school and year')}
          <p class="form-error" role="alert" hidden></p>
          <div class="actions"><button class="btn primary" type="submit">${icon('stars')} Write with AI</button>
          <a href="#api-key" class="text-button">API settings</a></div>
          <small>Only your role and career notes are sent for writing. Leave contact details out of your notes.</small>
          ${block('Professional summary',area('Summary','summary',1000,'Leave blank for AI to write from your notes.'),!!data.summary)}
          ${block('Certifications and achievements', area('Certifications','certifications',1000,'One certification per line')+
              area('Achievements','achievements',1500,'One achievement per line'),!!(data.certifications || data.achievements))}
          ${block('Cover letter details',field('Company','company',data.company,'text','maxlength="100"')+
              area('Why this company?','motivation',800,'Describe what interests you about the company.'))}
          <small>Drafts stay in this tab until reload or sign-out. Download a copy to keep your work.</small>
        </form>
      </section>
      <div class="editor-preview">
        <div class="editor-title"><h2>Live preview</h2>
        ${selectBox('Style','theme',['Classic','Modern','Forest'].map(x=>[x,x]),data.theme||'Classic')}</div>
        <div class="actions studio-export">
          ${tool('PDF','studio-export','download','btn primary','pdf')}
          ${tool('Word','studio-export','file-earmark-word','btn secondary','docx')}
          ${tool('Copy','studio-copy','copy')}
          ${tool('Preview','studio-preview','arrows-fullscreen')}</div>
        <p class="editor-note" role="status">${studioHints?'AI draft · Verify every fact before applying.':'Single column · Empty sections stay out of exports.'}</p>
        <article id="studio-paper" dir="ltr" translate="no" class="sh-paper"></article>
        ${studioPrompts(studioHints)}
        <details class="panel studio-sheet"><summary>Cover letter</summary>
          <textarea id="sh-letter" placeholder="Write your letter or generate one with your API" rows="10" aria-label="Cover letter">${e(studioLetter)}</textarea>
          ${actionRow(tool('Write with API','ai-compose','stars','btn secondary','cover'),
          tool('PDF','studio-export','download','btn secondary','cover-pdf'),tool('Word','studio-export','download','btn secondary','cover-docx'))}
        </details>
      </div>
    </div>
  </div>`;
}
function editorFields() {
  return {...Object.fromEntries(new FormData($sh('[data-sh=writer]'))),theme:$sh('.editor-preview [name=theme]').value};
}
function previewStudio() {
  const paper=$sh('#studio-paper');
  if(!paper)return;
  const x=editorFields();
  const rows=[[x.name,'name'],[x.target,'role'],[x.contact,'contact']];
  for(const [key,label] of Object.entries({summary:'Professional summary',skills:'Skills',work:'Experience',projects:'Projects',
    education:'Education',certifications:'Certifications',achievements:'Achievements'})) {
    if(!x[key]?.trim())continue;
    rows.push([label,'h']);
    if(['summary','skills'].includes(key))rows.push([x[key].trim(),'text']);
    else x[key].split(/\r?\n/).map(l=>l.replace(/^[ •-]+|[ •-]+$/g,'').trim()).filter(Boolean).forEach(l=>
      rows.push([(key==='education'?'':'• ')+l,'text']));
  }
  paper.className='sh-paper '+x.theme;
  paper.innerHTML=rows.filter(([text])=>text?.trim()).map(([text,level])=>`<p class="sh-${level}">${e(text.trim())}</p>`).join('');
}
document.addEventListener('input',({target})=>{
  if(!target.closest('.editor-grid'))return;
  if(target.id==='sh-letter')studioLetter=target.value;
  writerDraft=editorFields();
  previewStudio();
});
document.addEventListener('change',({target})=>{
  if(target.closest('.editor-grid')){
    writerDraft=editorFields();
    previewStudio();
  }
});
function editorCheck(fields, exporting=false) {
  const form=$sh('[data-sh=writer]');
  const missing=(exporting?['name','contact']:['target']).find(k=>!fields[k]?.trim());
  if(missing){
    form.elements[missing].focus();
    throw Error('Enter '+({name:'your full name',contact:'your contact details',target:'a target role'}[missing])+'.');
  }
  if(!['skills','work','education','projects','certifications','achievements','summary'].some(k=>fields[k]?.trim()))
    throw Error('Add a skill, project, qualification or work example. A name alone cannot support a resume.');
}
async function writeStudio(form) {
  const before=editorFields();
  editorCheck(before);
  if(studioRun)throw Error('A draft is already being written.');
  const config=await api('/personal-ai');
  if(!form.isConnected || leaving)return;
  if(!config.active)throw Error('Add your personal API key in API settings first.');
  const name=config.options[config.active.provider]+' · '+config.active.model;
  if(!confirm('Send your role, skills, summary, experience, projects, education, certifications and achievements to '+name+'? Provider charges may apply. Verify the draft before sharing.')) return;
  const notes={};
  for(const k of ['skills','target','work','projects','education','summary','certifications','achievements'])notes[k]=before[k];
  const run=studioRun={};
  try {
    const result=await post('/personal-ai/draft',{notes,revision:config.active.revision,consent:true});
    if(studioRun!==run || leaving)return;
    if(!form.isConnected || JSON.stringify(editorFields())!==JSON.stringify(before)){
      return notify('Your notes changed. The AI draft did not replace them.');
    }
    studioBackup={fields:before,hints:studioHints};
    studioHints=result;
    writerDraft={...before,...result.draft};
    render();
    $sh('#studio-paper').scrollIntoView({block:'nearest'});
    notify('Draft updated. Review each section or undo the rewrite.');
  }finally{ if(studioRun===run)studioRun=null; }
}
toolHandlers['studio-undo']=()=>{
  if(!studioBackup||!confirm('Restore the notes from before your last AI rewrite?'))return;
  writerDraft=studioBackup.fields;
  studioHints=studioBackup.hints;
  studioBackup=null;
  render();
};
toolHandlers['studio-preview']=()=>box('Resume preview','Review the wording and check your contact details.',
  $sh('#studio-paper').outerHTML.replace('id="studio-paper"',''));
toolHandlers['studio-copy']=async()=>{
  editorCheck(editorFields(),true);
  const text=[...$sh('#studio-paper').children].map(p=>p.textContent).join('\n');
  try { await navigator.clipboard.writeText(text);notify('Resume copied.'); }
  catch {box('Copy resume','Select the text to copy it.',`<textarea readonly rows="14">${e(text)}</textarea>`);$sh('dialog textarea').select();}
};
toolHandlers['studio-export']=async(which)=>{
  const fields=editorFields();
  editorCheck(fields,true);
  const kind=which.startsWith('cover-')?'cover':'resume';
  if(kind==='cover'&&!studioLetter.trim())throw Error('Write your cover letter before downloading.');
  const format=which.endsWith('pdf')?'pdf':'docx';
  const response=await fetch('/api/tools/'+format,{method:'POST',
    headers:{'X-CSRF-Token':sessionInfo.csrf,'Content-Type':'application/json'},
    body:JSON.stringify({...fields,kind,cover:studioLetter})});
  if(!response.ok)throw Error((await response.json()).error);
  saveReport(await response.blob(),'SmartHire-'+kind+'.'+format);
};


function premiumOverview(r){
  if(!r.priorities?.length)return '';
  return `<section class="panel studio-sheet brief">
    <h2>${accountText('Your next three edits','اگلی تین اہم تبدیلیاں')}</h2>
    <div class="brief-grid">${r.priorities.map((p,i)=>`<article>
      <span class="brief-label">0${i+1}</span><h3 dir="auto">${e(p.area)}</h3>
      <strong dir="auto">${e(p.action)}</strong><p dir="auto">${e(p.why)}</p>
      <div class="brief-check">${icon('check2-circle')} <span dir="auto">${e(p.check)}</span></div>
    </article>`).join('')}</div>
    <h3>${accountText('Evidence worth keeping','برقرار رکھنے کے قابل شواہد')}</h3>
    ${r.strengths.map(x=>`<blockquote translate="no" dir="auto">${e(x.quote)}</blockquote><p dir="auto">${e(x.why)}</p>`).join('')}
  </section>`;
}

