// The browser receives the provider name, model and a revision, never a saved credential.
function workspaceControls(data) {
  if (demo || !data.workspace) return '';
  const {available,active:w,usage:u,date} = data.workspace;
  const options = data.personal?.options || data.workspace.options;
  const password = () => field('Confirm administrator password','password','','password',
    'required autocomplete="current-password" maxlength="512"');
  const usage = `<div class="allowance shared-stats">
    <div><h3>Today · UTC</h3><strong>${u.today}${w?' / '+w.daily:''}</strong><small>Attempts</small></div>
    <div><h3>${e(date.slice(0,7))}</h3><strong>${u.calls}${w?' / '+w.monthly:''}</strong><small>Monthly attempts</small></div>
    <div><h3>Reported tokens</h3><strong>${(u.sent+u.received).toLocaleString()}</strong><small>${u.failed} unconfirmed calls</small></div>
    <div><h3>Estimated cost</h3><strong>${u.priced ? '$'+Number(u.cost).toFixed(4) : '—'}</strong><small>${u.priced} of ${u.calls} priced</small></div>
  </div>`;
  const limits=(label,name,value)=>field(label,name,value,'number','required min="1" max="100000"');
  const rate=(label,name,value)=>field(label,name,value??'','number','min="0" max="10000" step="any"');
  const revision=w?.revision || '';
  const edit=available?`<details class="workspace-fold"><summary>${w?'Replace workspace settings':'Set up a shared provider'}</summary>
    <form class="pa-form" data-sh="workspace-enable" data-key="${e(revision)}" autocomplete="off">
      <p>Use a restricted organization key. Applicants cannot see it. Replacing the settings invalidates pending requests. Counters carry over.</p>
      <div class="coach-selects">${selectBox('Provider','service',Object.entries(options),w?.provider||'gemini')}
        ${field('Workspace API key','credential','','password','required minlength="12" maxlength="1024" autocomplete="new-password"')}</div>
      ${modelPicker(w)}
      <div class="shared-caps">${limits('Per person / day','perUser',w?.per_user||2)}
        ${limits('Total / day','daily',w?.daily||10)}${limits('Total / month','monthly',w?.monthly||100)}</div>
      <div class="coach-selects">${rate('Input USD / 1M tokens','inputPrice',w?.input_price)}
        ${rate('Output USD / 1M tokens','outputPrice',w?.output_price)}</div>
      <small>Limits count attempts, including tests and failed calls. Rates are optional estimates. Set a spending cap with your provider.</small>
      ${check('allowHiring','Also fund recruiter reviews of submitted resumes under these limits.',!!data.workspace.hiring)}
      ${password()}${check('acceptCosts','I authorize processing for consenting applicants and accept possible provider charges.',false)}
      <p class="form-error" role="alert" hidden></p>
      <button type="submit" class="btn primary">Enable workspace reports</button>
    </form></details>`:'<p>Shared reports are disabled on this server.</p>';
  const manage=w?`<div class="shared-actions">
    ${available?`<details><summary>Test connection</summary>${shForm('workspace-test',
      '<p>Send a fictional question without a resume. This counts as one attempt.</p>'+password()+
      check('acceptCosts','I accept potential charges for this test.',false),'Send test',revision)}</details>`:''}
    <details><summary>Remove shared key</summary>${shForm('workspace-remove',
       '<p>Stops future requests. Calls already sent cannot be recalled.</p>'+password(),'Remove key',revision)}</details>
    </div>`:'';
  return `<section class="panel sh-card pa-settings shared-control">
    <div class="release-row"><h2>Workspace resume reviews</h2><strong>${w&&available?'Enabled':'Off'}</strong></div>
    <p>${w?e(options[w.provider])+' · '+e(w.model)+' · '+w.per_user+' attempts per person per day · Recruiter reviews '+(data.workspace.hiring?'on':'off'):
    'Offer optional reports using one workspace account. Each upload needs the applicant’s permission.'}</p>
    ${usage}${edit}${manage}</section>`;
}
for (const action of ['enable','test','remove']) {
  formHandlers['workspace-'+action]=async(d,revision,form)=>{
    const body={action,revision,password:d.password,acceptCosts:d.acceptCosts==='on'};
    if (action==='enable') {
      Object.assign(body,{allowHiring:d.allowHiring==='on',provider:d.service,key:d.credential.trim(),model:d.model===modelManual?d.customModel.trim():d.model,
        daily:d.daily,monthly:d.monthly,perUser:d.perUser,inputPrice:d.inputPrice,outputPrice:d.outputPrice});
      form.elements.credential.value='';
      delete form.dataset.lookup;
    }
    form.elements.password.value='';
    await aiChange('workspace-provider',body);
    document.querySelector('.shared-control')?.scrollIntoView({block:'start'});
  };
}


// The plan is derived from the current private checklist and needs no provider.
function planItems(candidate) {
  const edits=candidate.coaching.edits;
  const practice=candidate.coaching.practice;
  const focus=practice.find(q=>q.follow_up)||practice[0];
  return [
    ...['gap','evidence','presentation'].map((key,i)=>{
      const edit=edits.find(x=>x.kind===key)||edits[i];
      return [key,edit?.title||'Review the example',edit?.action||'Check the details against your original file.',candidate.studio ? null : edit?.example];
    }),
    ['practice','Rehearse a specific example',focus?.question,focus?.outline],
    ['followup','Prepare for a follow-up',focus?.follow_up||'What would you do differently next time?','Explain a decision, one alternative and the evidence you used.'],
    ['verify','Check the final file','Open the exported document, check contact details and dates, and remove placeholders. Verify each claim before applying.']
  ];
}
function nextStepTitle(items,completed) {
  const next=items.find(([id])=>!completed.includes(id));
  return next?'Next step · '+next[1]:'All six steps complete';
}
function actionPlan(candidate) {
  const items=planItems(candidate);
  const completed=candidate.completedSteps||[];
  const versions=(state.hub.versions||[]).filter(v=>v.target===candidate.jobTitle).slice(0,4).reverse();
  const task=([key,title,body,hint])=>`<div class="plan-item">
    <label><input data-plan-step="${key}" type="checkbox" ${completed.includes(key)?'checked':''}>
      <span><strong dir="auto">${e(title)}</strong><span dir="auto">${e(body)}</span></span></label>
    ${hint?`<details><summary>${key==='practice'||key==='followup'?'Answer outline':'Example to adapt'}</summary><p dir="auto">${e(hint)}</p></details>`:''}
    </div>`;
  return `<div class="plan-page">
    <div class="panel plan-hero">
      <div><small>${icon('shield-lock')} Private action plan</small>
        <h2>${e(nextStepTitle(items,completed))}</h2>
        <p>Tick each step as you finish. Progress is saved for this review only.</p></div>
      <div class="plan-count"><strong role="status">${completed.length} of ${items.length} complete</strong>
        <progress max="${items.length}" value="${completed.length}" aria-label="Steps completed"></progress></div>
    </div>
    <div class="plan-grid">
      <section class="panel"><h3>${icon('pencil-square')} Improve your resume</h3>
        ${items.slice(0,3).map(task).join('')}
        ${tool('Open resume builder','from-review','arrow-right','btn secondary')}
      </section>
      <section class="panel"><h3>${icon('mic')} Prepare for interviews</h3>
        ${items.slice(3).map(task).join('')}
        ${tool('Start practice','plan-practice','play-circle','btn primary')}
      </section>
    </div>
    <section class="panel plan-history"><div class="release-row"><h3>Score history</h3>
       ${tool('Download action plan','download-plan','download')}</div>
       <p>Writing scores for this target title. Changes to job criteria may also affect your score.</p>
       ${[...versions,{score:candidate.coaching.rating.score}].map(v=>`<div><span>${v.created?dateLabel(v.created,true):'Current review'}</span>
       <progress value="${Number(v.score)}" max="100" aria-label="Writing score"></progress><strong>${Number(v.score)}/100</strong></div>`).join('')}
    </section></div>`;
}
document.addEventListener('change', async ({target})=>{
  if(!target.matches('[data-plan-step]'))return;
  const request=privateResult, candidate=currentPrivateCandidate();
  if(!candidate||request.savingStep)return;
  request.savingStep=true;
  const plan=target.closest('.plan-page');
  const controls=plan.querySelectorAll('input,button');
  controls.forEach(x=>x.disabled=true);
  try {
    const saved=await post('/me/reviews/'+candidate.id+'/progress',{step:target.dataset.planStep,done:target.checked});
    if(request!==privateResult)return;
    request.detail.completedSteps=saved.completedSteps;
    if(state.savedResume?.review?.id===candidate.id) {
      state.savedResume.review.completed=saved.completedSteps.length;
      if(currentPage()[0]==='home') render();
    }
    const current=$sh('.plan-page');
    if(!current)return;
    current.querySelectorAll('[data-plan-step]').forEach(x=>x.checked=saved.completedSteps.includes(x.dataset.planStep));
    const bar=current.querySelector('.plan-count progress');
    bar.value=saved.completedSteps.length;
    current.querySelector('.plan-hero h2').textContent=nextStepTitle(planItems(candidate),saved.completedSteps);
    current.querySelector('.plan-count strong').textContent=bar.value+' of '+bar.max+' complete';
  }catch(error){
    target.checked=!target.checked;
    notify(error.message);
  }finally{
    controls.forEach(x=>x.disabled=false);
    request.savingStep=false;
  }
});
toolHandlers['plan-practice']=()=>{
  const c=currentPrivateCandidate();
  startPractice(c.jobTitle,c.coaching.practice.flatMap(q=>[q.question,q.follow_up]).filter(Boolean),false,true);
};
toolHandlers['download-plan']=()=>{
  const c=currentPrivateCandidate();
  const lines=planItems(c).map(([key,title,body,hint])=>
     [(c.completedSteps?.includes(key)?'[x] ':'[ ] ')+title,body,hint].filter(Boolean).join('\n'));
  saveText([c.jobTitle,...lines].join('\n\n'),'smarthire-action-plan');
};

