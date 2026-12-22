// Shared registration status, verification and first-workspace guidance.
function accountText(en, ur) { return urdu ? ur : en; }

function signupSteps(current) {
  const labels = urdu ? ['تفصیلات','تصدیق','تیار'] : ['Details','Verify','Ready'];
  return `<ol class="join-steps" aria-label="${accountText('Sign-up progress','اکاؤنٹ کے مراحل')}">
    ${labels.map((label,i)=>`<li class="${i+1<current?'done':''}" ${i+1===current?'aria-current="step"':''}>
      <span>${i+1<current?icon('check-lg'):i+1}</span>${label}</li>`).join('')}</ol>`;
}

function deliveryLabel(state) {
  const labels = {
    queued: ['Preparing your email…','ای میل تیار ہو رہی ہے۔'],
    accepted: ['Email sent. Check your inbox and spam folder.','ای میل بھیج دی گئی۔ ان باکس اور اسپیم چیک کریں۔'],
    delivered: ['Your mail server confirmed delivery. Check spam if needed.','ای میل سرور نے وصولی کی تصدیق کی ہے۔ اسپیم بھی دیکھیں۔'],
    retrying: ['Delivery delayed. We’ll retry automatically.','ای میل میں تاخیر ہے۔ دوبارہ کوشش خود ہو گی۔'],
    failed: ['Delivery failed. Check the address or request a new code.','ای میل نہیں پہنچی۔ پتہ چیک کریں یا نیا کوڈ منگوائیں۔']
  };
  return accountText(...(labels[state] || labels.queued));
}

function trackSignup(form, pending) {
  const status=form.querySelector('#delivery-status');
  function show(value){
    status.dataset.state=value;
    status.textContent=deliveryLabel(value);
  }
  show(pending.delivery);
  let attempts=0;
  async function poll(){
    if(!form.isConnected || ['failed','delivered'].includes(status.dataset.state) || ++attempts>21)return;
    if(!document.hidden){
      try{
        const {pendingSignup:latest}=await api('/register/status');
        if(!form.isConnected || !latest || latest.email!==pending.email)return;
        show(latest.delivery);
      }catch{ /* The form remains usable during a transient connection loss. */ }
    }
    setTimeout(poll,attempts<4?3000:12000);
  }
  setTimeout(poll,2000);
  const pin=form.elements.code;
  pin.addEventListener('paste',event=>{
    const digits=event.clipboardData?.getData('text').replace(/[\s-]/g,'');
    if(/^[0-9]{6}$/.test(digits)){
      event.preventDefault();
      pin.value=digits;
      pin.dispatchEvent(new Event('input'));
    }
  });
  pin.addEventListener('input',()=>{
    pin.removeAttribute('aria-invalid');
    formError(form,'');
  });
}

function signupSuccess() {
  const t=accountText, user=sessionInfo.user, employer=user.role==='recruiter';
  const title=t('Your account is ready','آپ کا اکاؤنٹ تیار ہے');
  const label=employer?t('Recruiter','ریکروٹر'):t('Applicant','درخواست گزار');
  const next=employer?t('Set up company profile','کمپنی کا پروفائل بنائیں'):t('Add your resume','ریزیومے شامل کریں');
  document.title=title+' | SmartHire';
  views.content(`<main id="main" tabindex="-1" class="recovery-page join-page">
    <div class="auth-container">
      <a class="brand" href="/"><img alt="" src="/static/assets/favicon.png">SmartHire</a>
      <section class="auth-card join-complete" aria-labelledby="ready-title">
        ${signupSteps(3)}
        <span class="ready-seal">${icon('check-lg')}</span>
        <h1 id="ready-title" tabindex="-1">${title}</h1>
        <div class="ready-account">
          <bdi translate="no">${e(user.name)}</bdi><span>${label}</span>
          <bdi dir="ltr" translate="no">${e(user.email)}</bdi>
          <strong>${icon('patch-check-fill')} ${t('Email verified','ای میل تصدیق شدہ')}</strong>
        </div>
        ${promoCode?`<p class="ref-applied">${icon('gift')} ${t('Referral code applied','ریفرل کوڈ درج ہو گیا')}</p>`:''}
        <p>${t('A welcome email is on its way. No further verification is needed.','خوش آمدید کی ای میل بھیجی جا رہی ہے۔ مزید ای میل تصدیق کی ضرورت نہیں۔')}</p>
        <div class="ready-next">
          <b>${employer?t('Introduce your company','اپنی کمپنی کا تعارف دیں'):t('Start with your resume','ریزیومے سے شروعات کریں')}</b>
          <p>${employer?t('Add your company details before posting a job. Company approval is separate.','جاب پوسٹ کرنے سے پہلے کمپنی کی تفصیل شامل کریں۔ کمپنی کی منظوری الگ ہے۔'):t('Upload a PDF or DOCX, or create a resume from scratch. Saving it does not apply to jobs.','PDF یا DOCX اپ لوڈ کریں یا نیا ریزیومے بنائیں۔ محفوظ کرنے سے درخواست نہیں جاتی۔')}</p>
        </div>
        <button class="btn primary" id="join-next" type="button">${next} ${icon('arrow-right')}</button>
        <button class="text-button" id="join-home" type="button">${t('Go to dashboard','ڈیش بورڈ پر جائیں')}</button>
        <p class="form-error" role="alert" hidden></p>
      </section>
    </div></main>`);
  document.getElementById('ready-title').focus();
  async function open(page) {
    const card=document.querySelector('.join-complete');
    card.querySelectorAll('button').forEach(btn=>btn.disabled=true);
    try {
      history.replaceState(null,'','/#'+page);
      await startWorkspace();
    } catch(err) {
      formError(card,err.message);
      card.querySelectorAll('button').forEach(btn=>btn.disabled=false);
    }
  }
  document.getElementById('join-next').onclick=()=>open(employer?'settings':'resume');
  document.getElementById('join-home').onclick=()=>open(employer?'overview':'home');
}

function starterGuide() {
  if(demo || !state.hub?.referral?.confirmed || role==='admin')return '';
  const t=accountText, p=state.hub.profile, hiring=role==='recruiter';
  const items=[
    [t('Email verified','ای میل تصدیق شدہ'),'settings',true],
    [hiring?t('Company profile','کمپنی پروفائل'):t('Add skills','مہارتیں شامل کریں'),'settings',hiring?p.company:p.skills],
    [hiring?t('Post a job','جاب پوسٹ کریں'):t('Add resume','ریزیومے شامل کریں'),hiring?'jobs':'resume',hiring?state.jobs.length:state.savedResume],
    [hiring?t('First application','پہلی درخواست'):t('Apply for a job','درخواست دیں'),hiring?'candidates':'browse',state.candidates.length]
  ];
  if(items[3][2] || Date.now()-Date.parse(p.created)>14*86400000)return '';
  const done=items.filter(item=>item[2]).length;
  const next=items.find(item=>!item[2]);
  return `<section class="start-guide">
    <div><strong>${t('Getting started','ابتدائی مراحل')}</strong> <span dir="ltr">${done} / ${items.length}</span></div>
    <div>${items.map(item=>`<a href="#${item[1]}" class="${item[2]?'finished':item===next?'next':''}">${icon(item[2]?'check-circle-fill':item===next?'arrow-right-circle':'circle')} ${item[0]}</a>`).join('')}</div>
  </section>`;
}
