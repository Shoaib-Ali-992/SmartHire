function renderVerification(message = '') {
  clearInterval(polling);
  app.innerHTML = `<main id="main" class="startup-error">
    <h1>Verify your email</h1>
    <p>Open the confirmation link sent to ${escapeHtml(sessionInfo.user.email)} to use your workspace.</p>
    ${message ? `<p role="status">${escapeHtml(message)}</p>` : ''}
    <div class="actions">${tool('Email me a code','email-code')}${button('Resend verification email', 'resend-verification', 'envelope', 'primary')}${button('Sign out', 'sign-out')}</div>
  </main>`;
}

let promoCode = '';
function emailInput(value='', readOnly=false) {
  return `<div class="field"><label for="auth-email">Email address</label>
    <div class="auth-input">${icon('envelope')}<input id="auth-email" type="email" name="email" autocomplete="email"
      maxlength="254" required value="${e(value)}" ${readOnly?'readonly':''} dir="ltr"></div></div>`;
}
function passwordInput(label, key='password', current=false) {
  return `<div class="field"><div class="auth-label"><label for="auth-${key}">${label}</label>
    ${current?'<button type="button" class="text-button recover-link" data-action="recover">Forgot password?</button>':''}</div>
    <div class="auth-input">${icon('lock')}<input id="auth-${key}" type="password" name="${key}" dir="ltr" autocomplete="${current?'current':'new'}-password"
    ${current?'':'minlength="12"'} required maxlength="128">
    <button type="button" class="eye-control" aria-label="Show password" aria-pressed="false" aria-controls="auth-${key}">${icon('eye')}</button></div></div>`;
}
let resendAfter=0, recoveryTimer;
function showRecovery(mode, email='', message='') {
  clearInterval(recoveryTimer);
  const reset = mode === 'reset';
  const enabled = sessionInfo.recoveryEnabled;
  document.title='Reset your password | SmartHire';
  app.innerHTML = `<main id="main" class="recovery-page">
    <div class="auth-container">
      <a class="brand" href="/signin"><img src="/static/assets/favicon.png" alt="">SmartHire</a>
      <section class="auth-card">
        <span class="recovery-symbol">${icon(reset?'envelope-check':'shield-lock')}</span>
        <h2>${reset?'Set a new password':'Reset your password'}</h2>
        ${enabled?`<p>${reset?'If your account exists, check your inbox for a six-digit code. It expires in 10 minutes.':'Enter your account email to receive a one-time code.'}</p>
        <form id="recovery-form" data-mode="${mode}">
          ${emailInput(email,reset)}
          ${reset?`<div class="auth-label"><label for="email-pin">Email code</label>
            <button type="button" class="text-button" id="send-again">Resend code</button></div>
            <input class="pin-input" id="email-pin" name="code" type="text" required inputmode="numeric" autocomplete="one-time-code"
              maxlength="6" pattern="[0-9]{6}" placeholder="000000" dir="ltr">
            ${passwordInput('New password')}${passwordInput('Confirm password','confirm')}
            <small>Use at least 12 characters.</small>`:''}
          <p class="form-error" role="alert" hidden></p>
          <p class="auth-status" role="status" ${message?'':'hidden'}>${e(message)}</p>
          <button class="btn primary" type="submit">${reset?'Save new password':'Send email code'} ${icon(reset?'check-lg':'send')}</button>
          ${reset?'<button type="button" class="text-button" id="change-recovery-email">Change email address</button>':''}
        </form>`:'<p class="mail-off" role="status">Email recovery is temporarily unavailable. Please contact your SmartHire administrator.</p>'}
        ${!enabled && sessionInfo.canRetryMail?`<button class="btn secondary" id="retry-delivery" type="button">${icon('arrow-repeat')} ${urdu?'دوبارہ چیک کریں':'Check again'}</button>`:''}
        <a class="text-button recovery-back" href="/signin">${icon('arrow-left')} Back to sign in</a>
      </section>
    </div>
  </main>`;
  document.querySelector(reset?'#email-pin':'#auth-email')?.focus();
  const resend=document.getElementById('send-again');
  if(!resend)return;
  function tick(){
    if(!resend.isConnected){ clearInterval(recoveryTimer);return; }
    const seconds=Math.max(0,Math.ceil((resendAfter-Date.now())/1000));
    resend.disabled=seconds>0;
    resend.textContent=seconds?(urdu?'دوبارہ بھیجیں ':'Resend in ')+seconds+'s':(urdu?'دوبارہ بھیجیں':'Resend code');
    if(!seconds)clearInterval(recoveryTimer);
  }
  recoveryTimer=setInterval(tick,1000);
  tick();
}
document.addEventListener('click', async event=>{
  const btn=event.target.closest('button');
  if(!btn)return;
  if(btn.id==='retry-delivery'){
    btn.disabled=true;
    const status=document.querySelector('.mail-off');
    status.textContent=urdu?'ای میل سروس چیک ہو رہی ہے۔':'Checking email availability…';
    try{
      const probe=await post('/password/availability');
      for(let i=0;i<6 && btn.isConnected;i++){
        if(probe.pending)await new Promise(done=>setTimeout(done,2000));
        const updated=await api('/session');
        if(!btn.isConnected)return;
        if(updated.recoveryEnabled){
          sessionInfo.recoveryEnabled=true;
          if(btn.closest("#auth-form")){
            status.remove();
            btn.id='send-signup';
            btn.className='btn primary';
            btn.textContent=accountText('Send verification code','تصدیقی کوڈ بھیجیں');
            btn.type='submit';
            return;
          }
          return showRecovery('request');
        }
        if(!probe.pending)break;
      }
      status.textContent=urdu?'فی الحال ای میل دستیاب نہیں۔':'Email is still unavailable. Contact your administrator.';
    }catch(err){status.textContent=err.message;}
    finally{btn.disabled=false;}
    return;
  }
  if(btn.matches('.eye-control')){
    const input=document.getElementById(btn.getAttribute('aria-controls'));
    const reveal=input.type==='password';
    input.type=reveal?'text':'password';
    btn.innerHTML=icon(reveal?'eye-slash':'eye');
    btn.setAttribute('aria-pressed',String(reveal));
    btn.setAttribute('aria-label',urdu?(reveal?'پاس ورڈ چھپائیں':'پاس ورڈ دکھائیں'):(reveal?'Hide password':'Show password'));
  }else if(btn.id==='change-recovery-email'){
    showRecovery('request',btn.form.elements.email.value);
  }else if(btn.id==='send-again'){
    const form=btn.form;
    btn.disabled=true;
    formError(form,'');
    try{
      await post('/password/request',{email:form.elements.email.value});
      if(!form.isConnected)return;
      resendAfter=Date.now()+60000;
      showRecovery('reset',form.elements.email.value,'Use the latest code from your email.');
    }catch(error){formError(form,error.message);btn.disabled=false;}
  }
});
async function submitRecovery(form) {
  const submit = form.querySelector('[type="submit"]');
  const values = Object.fromEntries(new FormData(form));
  submit.disabled = true;
  formError(form, '');
  try {
    if (form.dataset.mode === 'reset') {
      if(values.password!==values.confirm)throw Error('Passwords do not match.');
      sessionInfo = await post('/password/reset',{password:values.password,email:values.email,code:values.code});
      sessionChannel?.postMessage('changed');
      signUp = false;
      renderAuth();
      document.getElementById('auth-email').value=values.email;
      document.getElementById('auth-password').focus();
      notify(accountText('Password updated. Sign in with your new password.','پاس ورڈ تبدیل ہو گیا ہے۔ نئے پاس ورڈ سے لاگ اِن کریں۔'));
    } else {
      await post('/password/request',{email:values.email});
      resendAfter=Date.now()+60000;
      showRecovery('reset',values.email);
    }
  } catch (error) {
    formError(form, error.message);
  } finally {
    submit.disabled = false;
  }
}

let sessionInfo = { user: null, csrf: '' };
let demo = false;
let signUp = false;
let polling;
let refreshSequence = 0;
let leaving = false;
const sessionChannel = typeof BroadcastChannel === 'function' ? new BroadcastChannel('smarthire-session') : null;

// A session is shared across tabs. Drop account data before navigating away.
function leaveWorkspace() {
  if (leaving) return;
  leaving = true;
  activeKey = keyRevision = keyLookup = undefined;
  keyTest = '';
  window.speechSynthesis?.cancel();
  clearInterval(polling);
  clearTimeout(toastTimer);
  refreshSequence++;
  detailRequest++;
  formVersion++;
  sessionInfo = { user: null, csrf: '' };
  state = { jobs: [], candidates: [] };
  role = null;
  writer=writerDraft=practiceSession=null;
  resetStudio();
  unsentQuestions.clear();
  demo = false;
  reviewDetails = null;
  temporaryPractice.clear();
  privateResult = demoReview = null;
  if (dialog.open) dialog.close();
  document.querySelector('#dialog-body').replaceChildren();
  document.querySelector('#toast').replaceChildren();
  app.replaceChildren();
  history.replaceState(null, '', '/');
  location.reload();
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers);
  if (path !== '/session') headers.set('X-CSRF-Token', sessionInfo.csrf);
  if (options.body && !(options.body instanceof FormData) && !(options.body instanceof Blob)) {
    headers.set('Content-Type', 'application/json');
    options.body = JSON.stringify(options.body);
  }
  const response = await fetch('/api' + path, { ...options, headers });
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401 && sessionInfo.user) leaveWorkspace();
    const error = new Error(data.error || 'The request could not be completed.');
    error.code = response.status;
    throw error;
  }
  return data;
}

async function checkCurrentSession() {
  const before = sessionInfo.csrf;
  if (!before || leaving) return;
  try {
    const current = await api('/session');
    if (before === sessionInfo.csrf && (before !== current.csrf ||
      current.user?.role !== sessionInfo.user?.role || current.user?.verified !== sessionInfo.user?.verified)) {
      leaveWorkspace();
    }
  } catch { /* The next authenticated request will also check this session. */ }
}

sessionChannel?.addEventListener('message', () => checkCurrentSession());
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) checkCurrentSession();
});
window.addEventListener('pageshow', event => {
  if (event.persisted) leaveWorkspace();
});

async function refreshWorkspace() {
  const requestId = ++refreshSequence;
  const [workspace,hub] = await Promise.all([api('/workspace'),api('/hub')]);
  workspace.hub=hub;
  if (requestId !== refreshSequence || leaving) return;
  state = workspace;
  if (role === "applicant") sessionInfo.workspaceAI = workspace.workspaceAI;
}

function showSignupCode(pending, resent=false) {
  if (!pending) return renderAuth('Start sign-up again to get a new code.');
  promoCode=pending.invite||"";
  const t=(en,ur)=>urdu?ur:en;
  const title=t('Verify your email','اپنی ای میل کی تصدیق کریں');
  document.title=title+' | SmartHire';
  const accountType=pending.role==='recruiter'?t('Recruiter','ریکروٹر'):t('Applicant','درخواست گزار');
  app.innerHTML=`<main id="main" class="recovery-page join-page">
    <div class="auth-container">
      <a class="brand" href="/"><img src="/static/assets/favicon.png" alt="">SmartHire</a>
      <section class="auth-card">
        ${signupSteps(2)}
        <h1 class="join-title">${title}</h1>
        <p>${accountType} · <bdi class="signup-address" dir="ltr" translate="no">${e(pending.email)}</bdi></p>
        <form id="signup-code">
          <p id="delivery-status" role="status"></p>
          <p id="signup-hint">${resent?t('Use only the newest six-digit code.','صرف تازہ ترین چھ ہندسوں کا کوڈ استعمال کریں۔'):t('Enter the six-digit code in this browser.','چھ ہندسوں کا کوڈ اسی براؤزر میں درج کریں۔')}</p>
          <div class="auth-label"><label for="signup-pin">${t('Email code','ای میل کوڈ')}</label>
            <button type="button" class="text-button" id="signup-resend"></button></div>
          <input class="pin-input" id="signup-pin" name="code" type="text" inputmode="numeric" required
            aria-describedby="signup-hint signup-time signup-error" autocomplete="one-time-code" maxlength="6" pattern="[0-9]{6}" dir="ltr" placeholder="000000">
          <div class="code-time">${icon('clock')} <span>${t('Time left','باقی وقت')}</span> <bdi dir="ltr" id="signup-time" role="timer"></bdi></div>
          <p class="form-error" id="signup-error" role="alert" hidden></p>
          <button type="submit" class="btn primary">${t('Verify & create account','تصدیق کر کے اکاؤنٹ بنائیں')} ${icon('arrow-right')}</button>
          <button type="button" id="signup-edit" class="text-button">${t('Edit sign-up details','تفصیلات تبدیل کریں')}</button>
          <button type="button" id="signup-back" class="text-button">${t('Back to sign in','لاگ اِن پر واپس جائیں')}</button>
        </form>
      </section>
    </div>
  </main>`;
  const form=document.getElementById('signup-code'), input=form.elements.code;
  const resend=form.querySelector('#signup-resend'), submit=form.querySelector('[type=submit]');
  const start=Date.now();
  let busy=false, locked=pending.locked;
  trackSignup(form,pending);
  function tick(){
    if(!form.isConnected){clearInterval(timer);return;}
    const elapsed=Math.floor((Date.now()-start)/1000);
    const seconds=Math.max(0,pending.resendIn-elapsed);
    const remaining=Math.max(0,pending.expiresIn-elapsed);
    form.querySelector('#signup-time').textContent=`${Math.floor(remaining/60)}:${String(remaining%60).padStart(2,'0')}`;
    const expired=remaining===0;
    resend.disabled=busy||seconds>0||expired;
    resend.textContent=seconds?t(`Resend in ${seconds}s`,`${seconds} سیکنڈ بعد`):t('Resend code','دوبارہ بھیجیں');
    submit.disabled=input.disabled=busy||locked||expired;
    if(expired||locked)formError(form,expired?t('Code expired. Edit your details to start again.','کوڈ ختم ہو گیا۔ تفصیلات میں جا کر دوبارہ شروع کریں۔'):t('Too many incorrect codes. Request a new code.','غلط کوششوں کی حد پوری ہو گئی۔ نیا کوڈ منگوائیں۔'));
    if(expired)clearInterval(timer);
  }
  const timer=setInterval(tick,1000);
  tick();
  input.focus();
  async function run(action){
    if(busy)return;
    busy=true;
    const code=input.value;
    const original=submit.textContent;
    form.setAttribute('aria-busy','true');
    submit.textContent=action==='verify'?t('Verifying…','تصدیق ہو رہی ہے…'):t('Please wait…','انتظار کریں…');
    formError(form,'');
    form.querySelectorAll('button').forEach(b=>b.disabled=true);
    try {
      if(action==='resend')return showSignupCode((await post('/register/resend')).pendingSignup,true);
      if(action==='verify'){
        sessionInfo=await post('/register/verify',{code});
        sessionChannel?.postMessage('changed');
        if(new URLSearchParams(location.search).has('connect'))return await startWorkspace();
        return signupSuccess();
      }
      sessionInfo=await post('/register/cancel');
      signUp=action==='edit';
      renderAuth();
      const fields=document.getElementById('auth-form').elements;
      fields.email.value=pending.email;
      if(signUp){
        fields.name.value=pending.name;
        fields.role.value=pending.role;
        fields.email.select();
      } else fields.password.focus();
    } catch(err){
      if(action==='verify' && err.code===400){
        const updated=await api('/session').catch(()=>null);
        locked=!!updated?.pendingSignup?.locked;
        input.setAttribute('aria-invalid','true');
        input.select();
        if(updated?.pendingSignup){
          const count=updated.pendingSignup.remaining;
          formError(form,t(`Incorrect code. Attempts left ${count}.`,`غلط کوڈ۔ باقی کوششیں ${count}۔`));
          return;
        }
      }
      formError(form,urdu && err.code===400?'کوڈ غلط ہے یا اس کی مدت ختم ہو چکی ہے۔ تازہ ترین کوڈ استعمال کریں۔':err.message);
    } finally {
      busy=false;
      form.removeAttribute("aria-busy");
      submit.textContent=original;
      form.querySelectorAll('button').forEach(b=>b.disabled=false);
      tick();
    }
  }
  form.onsubmit=event=>{event.preventDefault();if(!submit.disabled)run('verify');};
  resend.onclick=()=>run('resend');
  form.querySelector('#signup-edit').onclick=()=>run('edit');
  form.querySelector('#signup-back').onclick=()=>run('back');
}


function renderAuth(error = '') {
  clearInterval(polling);
  document.title = (signUp ? 'Create account' : 'Sign in') + ' | SmartHire';
  const mailOff = signUp && sessionInfo.signupOtp && !sessionInfo.recoveryEnabled;
  const accountChoice = signUp && sessionInfo.recruiterSignup ? `
    <fieldset class="account-types">
      <legend>Account type</legend>
      <label><input type="radio" name="role" value="applicant" checked><span>${icon('mortarboard')} Applicant</span></label>
      <label><input type="radio" name="role" value="recruiter"><span>${icon('briefcase')} Recruiter</span></label>
    </fieldset>
    ` : '';
  const samples = !signUp && sessionInfo.demoEnabled ? `
    <section class="sample-picker" aria-label="Demo workspaces">
      <h3>Explore with sample data</h3>
      <div>
        <a class="btn secondary" href="/demo?role=applicant">${icon('mortarboard')} Applicant demo</a>
        <a class="btn secondary" href="/demo?role=recruiter">${icon('briefcase')} Recruiter demo</a>
        <a class="text-button admin-example" href="/demo?role=admin">Administrator demo ${icon("arrow-right")}</a>
      </div>
    </section>` : '';
  app.innerHTML = `<main id="main" tabindex="-1" class="auth-shell">
    <section class="auth-story">
      <a class="brand" href="/"><img src="/static/assets/favicon.png" alt="">SmartHire</a>
      <div class="auth-story-copy">
        <h1>Find your next role.<br><span>Hire your next teammate.</span></h1>
        <div class="auth-feature"><span>${icon('mortarboard')}</span><div><strong>Students and applicants</strong><small>Explore jobs, get resume feedback and practice for interviews.</small></div></div>
        <div class="auth-feature"><span>${icon('briefcase')}</span><div><strong>Recruiters</strong><small>Post jobs, review applications and manage your shortlist.</small></div></div>
      </div>
      <span class="auth-orbit" aria-hidden="true"></span>
    </section>
    <section class="auth-access">
      <div class="auth-container">
        <div class="auth-card">
          ${signUp && sessionInfo.signupOtp?signupSteps(1):''}
          <h2>${signUp ? 'Create your account' : 'Sign in to SmartHire'}</h2>
          <p>${signUp ? (sessionInfo.recruiterSignup ? 'Choose the workspace you’ll use with this email.' : 'Register as an applicant to start applying for jobs.') : 'Your account opens your workspace automatically.'}</p>
          <form id="auth-form">
            ${accountChoice}
            ${signUp ? '<label class="field">Full name<input name="name" autocomplete="name" required maxlength="100"></label>' : ''}
            ${emailInput()}
            ${passwordInput('Password','password',!signUp)}
            ${signUp?`<small id="password-hint">Use at least 12 characters.</small>
              <label class="field" id="invite-field">Referral code (optional)
              <input type="text" name="invite" value="${e(promoCode)}" dir="ltr" spellcheck="false" maxlength="180" autocomplete="off" placeholder="SH-…"></label>`:''}
            <p class="form-error" role="alert" ${error ? '' : 'hidden'}>${escapeHtml(error)}</p>
            ${mailOff?`<p class="mail-off" role="status">${urdu?'تصدیقی ای میل فی الحال دستیاب نہیں۔ کچھ دیر بعد کوشش کریں۔':'Sign-up email is temporarily unavailable. Please try again later.'}</p>
              ${sessionInfo.canRetryMail?'<button type="button" id="retry-delivery" class="btn secondary">Check again</button>':''}`:
              `<button class="btn primary" type="submit">${signUp ? (sessionInfo.signupOtp?(urdu?'تصدیقی کوڈ بھیجیں':'Send verification code'):'Create account') : 'Sign in'} ${icon('arrow-right')}</button>`}
          </form>
          <p class="auth-switch">${signUp ? 'Already registered?' : 'New to SmartHire?'} <button type="button" class="text-button" data-action="auth-toggle">${signUp ? 'Sign in' : 'Create an account'}</button></p>
          ${!signUp && sessionInfo.googleEnabled ? '<a class="btn secondary" href="/auth/google">Sign in with Google</a>' : ''}
          ${samples}
          <div class="sh-auth-actions">${preferences()}${tool('Privacy & terms','legal','','text-button')}</div>
        </div>
        ${!signUp && sessionInfo.sourceAvailable ? `<a class="text-button auth-source" href="/downloads/SmartHire.zip">${icon('file-earmark-zip')} Download application source</a>` : ''}
      </div>
    </section>
  </main>`;
  if(signUp){
    const input=document.getElementById('auth-password');
    const hint=document.getElementById('password-hint');
    input.setAttribute('aria-describedby','password-hint');
    input.addEventListener('input',()=>{
      const length=Array.from(input.value).length;
      hint.dataset.valid=String(length>=12);
      hint.textContent=length>=12?accountText('Minimum length met','مطلوبہ لمبائی پوری ہے'):
        accountText(`At least 12 characters · ${12-length} more needed`,`کم از کم ۱۲ حروف · مزید ${12-length} درکار ہیں`);
    });
  }
}

async function submitAuth(form) {
  if(form.querySelector(".mail-off"))return;
  const submit = form.querySelector('[type="submit"]');
  if(submit.disabled)return;
  const prior=submit.innerHTML;
  submit.disabled = true;
  form.setAttribute('aria-busy','true');
  submit.textContent=signUp && sessionInfo.signupOtp?accountText('Requesting code…','کوڈ کی درخواست ہو رہی ہے…'):accountText('Please wait…','انتظار کریں…');
  formError(form, '');
  try {
    const logged = await api(signUp ? '/register' : '/login', {
      method: 'POST', body: Object.fromEntries(new FormData(form)),
    });
    if(logged.pendingSignup){
      return showSignupCode(logged.pendingSignup);
    }
    if(logged.challenge) return otpDialog();
    sessionInfo=logged;
    const referred=signUp && form.elements.invite?.value.trim();
    sessionChannel?.postMessage('changed');
    await startWorkspace();
    if(referred && sessionInfo.user?.verified && state.hub?.referral?.joined && sessionInfo.recoveryEnabled){
      box('Referral code applied.','Confirm your email to complete the referral.',
        actionRow(tool('Verify my email','email-code','envelope-check','btn primary')));
    }
  } catch (error) {
    if (error.code === 403 || error.code === 409) {
      const current = await api('/session').catch(() => null);
      if (current?.user) return leaveWorkspace();
      if (current) sessionInfo = current;
    }
    formError(form, error.message);
    if(signUp && error.code===409){
      const link=document.createElement('button');
      link.type='button';
      link.className='text-button';
      link.textContent=accountText('Sign in with this email','اسی ای میل سے لاگ اِن کریں');
      link.onclick=()=>{
        const email=form.elements.email.value;
        signUp=false;
        renderAuth();
        const login=document.getElementById('auth-form');
        login.elements.email.value=email;
        login.elements.password.focus();
      };
      form.querySelector('.form-error').append(' ',link);
    }
  } finally {
    submit.disabled = false;
    submit.innerHTML=prior;
    form.removeAttribute('aria-busy');
  }
}

async function startWorkspace() {
  if (!sessionInfo.user.verified) { renderVerification(); return; }
  await refreshWorkspace();
  if (leaving) return;
  role = sessionInfo.user.role;
  clearFilters();
  history.replaceState(null, '', '/' + location.hash);
  render();
  clearInterval(polling);
  let lastRefresh = 0;
  polling = setInterval(async () => {
    if (document.hidden || demo || !sessionInfo.user) return;
    syncReviewChat();
    const pending = state.candidates.filter(candidate => ['Queued', 'Processing'].includes(candidate.processing));
    if (!pending.length && !['Queued','Running','Retrying'].includes(state.savedResume?.review?.automatic) && !['Processing', 'Queued'].includes(state.savedResume?.review?.processing) && Date.now() - lastRefresh < 12000) return;
    lastRefresh = Date.now();
    const previous = JSON.stringify(state);
    try {
      await refreshWorkspace();
      if (previous === JSON.stringify(state) && !dashboardExpired()) return;
      if(state.hub.events?.[0]?.occurred && previous && !previous.includes(state.hub.events[0].occurred)){
        notify(state.hub.events[0].label);
        if(!document.querySelector('[data-action=activity] b'))document.querySelector('[data-action=activity]')?.insertAdjacentHTML('beforeend','<b class="dot"></b>');
      }
      if(!dialog.open && document.querySelector('[data-workbench]')) return;
      if (!dialog.open) {
        const filteredList = document.querySelector('#filtered-list');
        if (filteredList && document.activeElement?.closest('.filter-panel')) {
          filteredList.innerHTML = candidateTable(visibleCandidates(), true);
        } else {
          render();
        }
      }
      if (dialog.open && dialog.dataset.guide && !getCandidate(dialog.dataset.guide)) {
        dialog.close();
        render();
      }
      if (dialog.open && dialog.dataset.candidate) {
        const candidate = getCandidate(dialog.dataset.candidate);
        if (!candidate) {
          dialog.close();
          render();
        } else if (pending.some(item => item.id === candidate.id && item.processing !== candidate.processing)) {
          await candidateDialog(candidate.id);
        }
      }
    } catch { /* Expired sessions are handled by api(). Retry transient failures on the next poll. */ }
  }, 3500);
}

async function bootstrap() {
  try {
    sessionInfo = await api('/session');
    const link = new URLSearchParams(location.hash.slice(1));
    if(!sessionInfo.user && /^SH-[A-Z2-7]{13}$/i.test(link.get('ref')||'')){
      promoCode=link.get('ref').toUpperCase();
      signUp=true;
      history.replaceState(null,'','/signin');
    }
    if (link.has('verify') || link.has('reset')) {
      history.replaceState(null, '', '/');
      if (link.has('reset')) {
        showRecovery('request');
        return;
      }
      try {
        sessionInfo = await api('/verification', { method: 'POST', body: { token: link.get('verify') } });
        if (sessionInfo.user) await startWorkspace();
        else renderAuth();
        notify('Email address verified.');
      } catch (error) {
        if (sessionInfo.user && !sessionInfo.user.verified) renderVerification(error.message);
        else renderAuth(error.message);
      }
      return;
    }
    if (sessionInfo.user) {
      await startWorkspace();
    } else if (sessionInfo.pendingSignup && !signUp && !location.hash && location.pathname!=='/demo') {
      showSignupCode(sessionInfo.pendingSignup);
    } else if (location.pathname === '/demo' && sessionInfo.demoEnabled) {
      demo = true;
      role = ['admin','recruiter'].find(r=>r===new URLSearchParams(location.search).get('role')) || 'applicant';
      loadDemo();
      render();
    } else {
      renderAuth(location.hash==='#google-error'?'Use a verified SmartHire account with the same Google address.':'');
      if(location.hash==='#otp') otpDialog();
    }
  } catch (error) {
    app.innerHTML = `<main id="main" class="startup-error"><h1>SmartHire is unavailable</h1><p>${escapeHtml(error.message)}</p><a class="btn primary" href="/">Try again</a></main>`;
  }
}

async function finishMutation(path, options, message, after) {
  await api(path, options);
  await refreshWorkspace();
  notify(message);
  return after();
}

function processingBadge(candidate) {
  if (candidate.processing === 'Needs attention') return '<span class="status on-hold">Manual review</span>';
  if (candidate.evidenceReviewed) return '<span class="status">Evidence available</span>';
  if (candidate.score == null && candidate.processing === 'Ready') return '<span class="status">Ready for review</span>';
  if (candidate.score == null) return '<span class="status">Processing</span>';
  return scoreBadge(candidate.score);
}

const app = document.querySelector('#app');
const dialog = document.querySelector('#dialog');
const demoKey = () => 'smarthire-demo-v2:' + role;
const statuses = ['In review', 'Shortlisted', 'On hold', 'Rejected'];
const recruiterNav = [
  ['overview', 'Overview', 'grid-1x2'],
  ['jobs', 'Job postings', 'briefcase'],
  ['candidates', 'Candidates', 'people'],
  ['interviews', 'Interviews', 'chat-square-text'],
  ['compare','Compare resumes','layout-split'],['team','Hiring team','person-plus'],['ai-work','AI workspace','cpu'],['settings','Settings','gear'],
];
const applicantNav = [
  ['home', 'Home', 'house-door'],
  ['browse', 'Browse jobs', 'search'],
  ['applications', 'My applications', 'file-earmark-text'],
  ['resume', 'My resume', 'file-earmark-person'],
  ['builder','Resume builder','pencil-square'],['career','Career plan','stars'],['mock','Mock interview','mic'],
  ['saved','Saved jobs','bookmark'],['ai-work','AI workspace','cpu'],['settings','Settings','gear'],
];
const filters = { name: '', job: '', status: '', stage: '', score: '', skill: '', experience: '', from: '', to: '' };
let jobView = 'current';

let state = { jobs: [], candidates: [] };
let role = null;
let chartPeriod = 28;
let toastTimer;
let formVersion = 0;
let detailRequest = 0;

function loadDemo() {
  const defaults = makeDemo(role);
  try {
    const saved = JSON.parse(sessionStorage.getItem(demoKey()));
    state = Array.isArray(saved?.jobs) && Array.isArray(saved?.candidates) ? saved : defaults;
  } catch {
    state = defaults;
  }
  state.hub ||= demoHub();
  if(role==='admin'){state.jobs=[];state.candidates=[];return;}
  state.candidates = state.candidates.filter(candidate => role === 'applicant' ? candidate.mine : candidate.sample);
}

function save() {
  if (!demo) return true;
  try {
    sessionStorage.setItem(demoKey(), JSON.stringify(state));
    return true;
  } catch {
    return false;
  }
}

function escapeHtml(value = '') {
  return String(value).replace(/[&<>"']/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[char]);
}

const icon = name => `<i class="bi bi-${name}" aria-hidden="true"></i>`;
const initials = name => name.trim().split(/\s+/).slice(0, 2).map(word => word[0] || '').join('').toUpperCase();
function dateLabel(value, withTime = false) {
  const date = new Date(value);
  if (!value || Number.isNaN(date.getTime())) return '—';
  const options = { day: 'numeric', month: 'short', year: 'numeric' };
  if (value.length === 10) options.timeZone = 'UTC';
  if (withTime) Object.assign(options, { hour: 'numeric', minute: '2-digit' });
  return `<time datetime="${escapeHtml(value)}">${escapeHtml(date.toLocaleString(undefined, options))}</time>`;
}

const getJob = id => state.jobs.find(job => job.id === id);
const getCandidate = id => state.candidates.find(candidate => candidate.id === id);
const sortNewest = (a, b) => b.applied.localeCompare(a.applied);
const countForJob = id => state.candidates.filter(candidate => candidate.jobId === id).length;
const textLink = (name, page) => `<a class="text-button" href="#${page}">${name}${icon('arrow-right')}</a>`;
const tags = words => `<div class="tags">${words.map(word => `<span class="tag">${escapeHtml(word)}</span>`).join('')}</div>`;
const statusBadge = status => `<span class="status ${status.toLowerCase().replaceAll(' ', '-')}">${status}</span>`;
const scoreBadge = score => `<span class="score ${score >= 85 ? 'good' : score < 70 ? 'low' : ''}" aria-label="${score} out of 100">${score}%</span>`;
const square = (name, tone) => `<span class="square-icon tone-${tone}">${icon(name)}</span>`;

function button(label, action, name = '', style = 'secondary', id = '') {
  return `<button type="button" class="btn ${style}" data-action="${action}" data-id="${id}">${name ? icon(name) : ''}${label}</button>`;
}

function option(value, label, selected) {
  return `<option value="${escapeHtml(value)}"${value === selected ? ' selected' : ''}>${escapeHtml(label)}</option>`;
}

function pageHeading(title, description, action = '') {
  return `<div class="page-heading"><div><h1>${title}</h1><p>${description}</p></div>${action}</div>`;
}

function panelHead(title, description, action = '') {
  return `<div class="panel-head"><div><h2>${title}</h2>${description ? `<p>${description}</p>` : ''}</div>${action}</div>`;
}

function empty(title, description, name = 'inbox') {
  return `<div class="empty">${icon(name)}<h3>${title}</h3><p>${description}</p></div>`;
}

function currentNav() {
  const pages = workspacePages().slice();
  if (!demo) pages.splice(1, 0, ['api-key','API Key','key']);
  return pages;
}

function workspacePages() {
  if(role==='admin')return [['admin','Administration','grid-1x2'],['users','Accounts','people'],['moderate','Job moderation','shield-check'],['support','Complaints','chat-square-text'],['logs','Activity log','clock-history'],['integrations','AI integrations','plug'],['settings','Settings','gear']];
  if (role === 'recruiter') return recruiterNav;
  return applicantNav;
}

function currentPage() {
  if (role === 'applicant' && reviewRoute()) return ['application', 'Application review'];
  const requested = location.hash.slice(1);
  return currentNav().find(([id]) => id === requested) || currentNav()[0];
}

function go(page) {
  if (location.hash === '#' + page) render();
  else location.hash = page;
  window.scrollTo(0, 0);
}

function render() {
  if (!role || leaving || (!demo && (!sessionInfo.user?.verified || role !== sessionInfo.user.role))) return;
  const [page, title] = currentPage();
  if (page === 'home' || page === 'overview') dashboardRenderedAt = Date.now();
  if (page !== 'application' && location.hash !== '#' + page) {
    history.replaceState(null, '', location.pathname + location.search + '#' + page);
  }
  const reviewCount = state.candidates.filter(candidate => candidate.status === 'In review').length;
  const primary = role === 'applicant' ? [
    ['browse','Jobs','briefcase'], ['resume','Resume','file-earmark-person'],
    ['applications','Applications','file-earmark-text'], ['mock','Practice','mic'],
  ] : workspacePages().slice(0,4);
  const group = role === 'applicant' ? ({
    application:'applications', builder:'resume', saved:'browse', career:'mock', 'ai-work':'resume',
  }[page] || page) : page;
  const navItems = pages => pages.map(([id,label,name]) => `
    <a href="#${id}" class="nav-link ${id === group ? 'active' : ''}" ${id === group ? 'aria-current="page"' : ''}>
      ${icon(name)}<span>${label}</span>${id === 'candidates' && reviewCount ? `<span class="nav-count">${reviewCount}</span>` : ''}
    </a>`).join('');
  const nav = navItems(primary);
  const secondary = role === 'applicant' ? [] : workspacePages().slice(4);
  const sections = role === 'applicant' && page !== 'application' ? {
    browse: [['browse','All jobs'],['saved','Saved jobs']],
    resume: [['resume','My resume'],['builder','Resume builder'],['ai-work','AI workspace']],
    mock: [['mock','Mock interview'],['career','Career plan']],
  }[group] : null;
  const contextNav = sections ? `<nav class="context-nav" aria-label="Related pages">${sections.map(([id,label]) =>
    `<a href="#${id}" ${page===id?'aria-current="page"':''}>${label}</a>`).join('')}</nav>` : '';
  const roleName = role==='admin'?'Administrator':role === 'recruiter' ? 'Recruiter' : 'Applicant';
  const renderedPages = {
    ...suitePages, home: applicantHome, overview, jobs: () => jobsPage(false), candidates: candidatesPage, interviews, browse: () => jobsPage(true),
    applications: applicantCards, application: applicantReviewPage, resume: myResumePage,
  };
  document.title = title + ' | SmartHire';
  app.innerHTML = `
    <aside class="sidebar">
      <a class="brand" href="#${currentNav()[0][0]}"><img src="/static/assets/favicon.png" alt="">SmartHire</a>
      <p class="nav-label">${roleName} workspace</p>
      <nav class="nav-group" aria-label="Workspace">${role==='applicant' ? navItems(applicantNav.slice(0,1)) : ''}${nav}${navItems(secondary)}</nav>
      <div class="side-footer">
        ${role === 'applicant' ? navItems([['settings','Settings','gear']]) : ''}
        <button type="button" class="role-button" data-action="account">
          <span class="role-icon">${icon(role === 'recruiter' ? 'briefcase' : 'mortarboard')}</span>
          <span><strong>${demo ? roleName + ' demo' : escapeHtml(sessionInfo.user.name)}</strong><small>${demo ? 'Sample workspace' : roleName + ' account'}</small></span>
          ${icon('chevron-expand')}
        </button>
      </div>
    </aside>
    <div class="shell">
      <header class="topbar">
        <button type="button" class="icon-button sh-menu" data-tool="navigation" aria-label="All workspace pages">${icon('list')}</button>
        ${role==='applicant' ? `<a class="icon-button home-link" href="#home" aria-label="Home" ${page==='home'?'aria-current="page"':''}>${icon('house-door')}</a>` : ''}
        <div class="breadcrumb"><span>${roleName} workspace</span>${icon('chevron-right')}<strong>${title}</strong></div>
        <div class="top-actions">
          ${demo ? '' : `<a class="key-access" href="#api-key" ${page==='api-key'?'aria-current="page"':''}>${icon('key')} API Key <span data-key-state></span></a>`}
          ${preferences()}
          <button class="quick-search" type="button" data-action="search" aria-label="Quick search">${icon('search')}<span>Quick search</span><kbd>Ctrl K</kbd></button>
          <button class="icon-button" type="button" data-action="activity" aria-label="Recent activity">${icon('bell')}${((reviewCount && role === 'recruiter')||hasNewEvents()) ? '<b class="dot"></b>' : ''}</button>
          <button class="top-role" type="button" data-action="account" aria-label="Account menu"><span class="avatar purple">${demo ? roleName[0] : escapeHtml(initials(sessionInfo.user.name))}</span></button>
        </div>
      </header>
      <nav class="mobile-nav main-links" aria-label="Workspace">${nav}</nav>
      <main id="main" tabindex="-1" class="main">
        ${demo ? `<div class="sample-banner">
          <span class="sample-caption">${icon('play-circle')} <strong>${roleName} demo</strong> · Sample data</span>
          <button type="button" class="text-button" data-action="exit-demo">Exit demo ${icon('box-arrow-right')}</button>
        </div>` : ''}
        ${state.hub.profile.blind?'<div class="sample-banner">Blind screening is on. Identifying details are hidden. <a href="#settings">Settings</a></div>':''}
        ${contextNav}${renderedPages[page]()}
      </main>
    </div>`;
  if (page === 'overview') drawChart();
  if (page === 'integrations' || page === 'ai-work' || page === 'api-key') loadAiPanel();
  if (page === 'resume') syncReviewChat(true);
  if (!demo) showKeyStatus();
  if(page==='browse' && state.jobs.some(j=>j.open)) filterOpenings();
  if(page==='mock' && practiceSession) paintPractice();
  if(page==='builder' && writer?.result) paintWriter();
  if(page==='builder' && sessionInfo.apiOnly && !demo) previewStudio();
}

function overview() {
  const candidates = [...state.candidates].sort(sortNewest);
  const shortlisted = candidates.filter(candidate => candidate.status === 'Shortlisted').length;
  const pending = candidates.filter(candidate => candidate.status === 'In review').length;
  const open = state.jobs.filter(job => job.open).length;
  const scored = candidates.filter(candidate => Number.isFinite(candidate.score));
  const average = scored.length ? Math.round(scored.reduce((total, candidate) => total + candidate.score, 0) / scored.length) : null;
  const metrics = [
    ['Open roles', open, 'briefcase', 'purple', 'Across the workspace'],
    ['Applications', candidates.length, 'people', 'blue', `<strong>${pending} <span>awaiting review</span></strong>`],
    sessionInfo.apiOnly && !demo ? ['Ready for review', candidates.filter(c=>c.processing==='Ready'&&c.status==='In review'&&c.canDownload).length,'file-earmark-text','orange','Readable files awaiting review'] : ['Average match', average === null ? '—' : average + '%', 'stars', 'orange', `${scored.length} / ${candidates.length} <span>applications scored</span>`],
    ['Shortlisted', shortlisted, 'person-check', 'mint', 'Ready for interview prep'],
  ];
  const nextMeeting = upcomingInterviews(candidates)[0];
  const metricHtml = metrics.map(([label, value, name, tone, note]) => `
    <section class="metric">
      <div class="metric-top">${square(name, tone)}<span>${label}</span></div>
      <div class="metric-value">${value}</div>
      <p class="metric-note">${note}</p>
    </section>`).join('');
  const period = `<select id="chart-period" aria-label="Application activity date range">
    ${option('28', 'Last 4 weeks', String(chartPeriod))}${option('14', 'Last 2 weeks', String(chartPeriod))}${option('7', 'Last 7 days', String(chartPeriod))}
  </select>`;
  return `
    ${pageHeading('Hiring overview', 'Track open roles, review candidates, and prepare for interviews.', button('Post a job', 'new-job', 'plus-lg', 'primary'))}
    ${starterGuide()}
    <section class="hero">
      <div class="hero-copy">
        ${!candidates.length && !demo?`
        <span class="hero-label">${icon('briefcase')} ${accountText('Hiring workspace','بھرتی کا ڈیش بورڈ')}</span>
        <h2>${open?accountText('Waiting for applications','درخواستوں کا انتظار ہے'):accountText('Start hiring','بھرتی شروع کریں')}</h2>
        <p>${open?accountText('Your open roles are listed. New applications will appear here for review.','آپ کی آسامیاں شائع ہو گئی ہیں۔ نئی درخواستیں جائزے کے لیے یہاں نظر آئیں گی۔'):accountText('Add the role, skills and closing date so applicants know what to expect.','عہدہ، ضروری مہارتیں اور آخری تاریخ شامل کریں۔')}</p>
        <div class="hero-actions"><a class="btn" href="#jobs">${icon('briefcase')} ${accountText('Manage job postings','ملازمتوں کے اشتہارات دیکھیں')}</a></div>
        `:`<span class="hero-label">${icon('lightning-charge')} Application review</span>
        <h2>${pending ? `${pending} <span>${pending === 1 ? 'application to review' : 'applications to review'}</span>` : 'You’re all caught up'}</h2>
        <p>Review match details and decide who moves to the next stage.</p>
        <div class="hero-actions">
          <a class="btn" href="#candidates" data-action="${pending ? 'review-queue' : 'pipeline-filter'}">${pending ? 'Review candidates' : 'View all candidates'} ${icon('arrow-right')}</a>
        </div>`}
      </div>
      <div class="hero-art" aria-hidden="true">
        <div class="orbit"></div><div class="orbit two"></div><div class="orbit three"></div>
        <div class="hero-tile">${icon('file-earmark-person')}<span class="tile-line"></span><span class="tile-line short"></span></div>
        <i class="bi bi-stars hero-spark"></i><i class="bi bi-check-lg hero-check"></i>
      </div>
    </section>
    ${nextMeeting ? `<section class="panel provider-link upcoming">
      <div><h2>Next interview</h2><p>${e(nextMeeting.candidate.name)} · ${e(new Date(nextMeeting.meeting.start_at).toLocaleString())}</p></div>
      ${tool('View interview','workflow','calendar3','btn secondary',nextMeeting.candidate.id)}
    </section>` : ''}
    <div class="metrics">${metricHtml}</div>
    ${pipelineSummary(candidates)}
    <div class="chart-grid">
      <section class="panel">
        ${panelHead('Application activity', 'New applications across all roles (UTC)', period)}
        <div class="chart-body"><canvas id="activity-chart" role="img" aria-label="Application activity"></canvas></div>
        <details class="activity-data">
          <summary><span>View date breakdown</span> · <strong></strong> <span>total</span></summary>
          <table><thead><tr><th scope="col">Dates (UTC)</th><th scope="col">Count</th><th scope="col">Candidates</th></tr></thead><tbody></tbody></table>
        </details>
      </section>
      <section class="panel">
        ${panelHead('Top candidate skills', 'Most common matches across applications')}
        ${skillsChart(candidates)}
      </section>
    </div>
    <div class="row dashboard-secondary">
      <div class="col-lg-8"><section class="panel table-panel">
      ${panelHead('Recent candidates', 'Latest applications across your job postings', textLink('View all candidates', 'candidates'))}
      ${candidateTable(candidates.slice(0, 5), false)}
      </section></div>
      <div class="col-lg-4"><section class="panel">
        ${panelHead('Applications per role', 'Select a role to review its applications.')}
        ${applicationsPerRole()}
      </section></div>
    </div>`;
}

function applicationsPerRole() {
  const jobs = state.jobs.filter(job => !job.archived).map(job => ({ ...job, count: countForJob(job.id) }));
  const top = jobs.sort((a, b) => b.count - a.count).slice(0, 6);
  if (!top.length) return empty('No roles yet', 'Post a job to start tracking applications.', 'briefcase');
  return `<div class="role-applications">${top.map(job => `
    <button type="button" class="role-application" data-action="job-candidates" data-id="${job.id}">
      ${square(job.icon, job.tone)}<span>${escapeHtml(job.title)}</span><strong>${job.count}</strong>
    </button>`).join('')}</div>`;
}

function skillsChart(candidates) {
  const counts = new Map();
  for (const candidate of candidates) {
    for (const skill of candidate.skills) counts.set(skill, (counts.get(skill) || 0) + 1);
  }
  const top = [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 5);
  if (!top.length) return empty('No skills yet', 'Skills appear after you review a resume.', 'bar-chart');
  return `<div class="skill-list">${top.map(([name, count]) => `
    <div><div class="skill-title"><span>${escapeHtml(name)}</span><strong>${count}</strong></div>
    <div class="track" aria-hidden="true"><i style="width:${(count / top[0][1]) * 100}%"></i></div></div>`).join('')}</div>`;
}

function drawChart() {
  const canvas = document.querySelector('#activity-chart');
  if (!canvas) return;
  const buckets = activityBuckets();
  updateActivityTable(buckets);
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return;
  const scale = window.devicePixelRatio || 1;
  canvas.width = width * scale;
  canvas.height = height * scale;
  const context = canvas.getContext('2d');
  if (!context) return;
  context.scale(scale, scale);
  context.direction = 'ltr';
  context.textAlign = 'left';
  const tick = Math.max(1, Math.ceil(Math.max(...buckets.map(bucket => bucket.value)) / 3));
  context.font = '10px Inter, Arial';
  const left = Math.max(22,context.measureText(String(3 * tick)).width + 7);
  const right = width - 15;
  const top = 15;
  const bottom = height - 23;
  const points = buckets.map(({ value }, index) => ({
    x: left + index * (right - left) / 6,
    y: bottom - value / (tick * 3) * (bottom - top),
  }));
  context.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--muted');
  for (let index = 0; index <= 3; index++) {
    const y = bottom - (bottom - top) * index / 3;
    context.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue('--border');
    context.beginPath();
    context.moveTo(left, y);
    context.lineTo(right, y);
    context.stroke();
    context.fillText(String(index * tick), 0, y + 3);
  }
  function path() {
    context.moveTo(points[0].x, points[0].y);
    for (let index = 1; index < points.length; index++) {
      const previous = points[index - 1];
      const next = points[index];
      const middle = (previous.x + next.x) / 2;
      context.bezierCurveTo(middle, previous.y, middle, next.y, next.x, next.y);
    }
  }
  const gradient = context.createLinearGradient(0, top, 0, bottom);
  gradient.addColorStop(0, '#9d7bf451');
  gradient.addColorStop(1, '#9d7bf408');
  context.beginPath();
  path();
  context.lineTo(right, bottom);
  context.lineTo(left, bottom);
  context.closePath();
  context.fillStyle = gradient;
  context.fill();
  context.beginPath();
  path();
  context.lineWidth = 2.4;
  context.strokeStyle = '#7656df';
  context.stroke();
  points.forEach(({ x, y }, index) => {
    context.beginPath();
    context.arc(x, y, 3.2, 0, Math.PI * 2);
    context.fillStyle = '#7656df';
    context.fill();
    if (width >= 360 || index % 2 === 0) {
      const label = buckets[index].label;
      const labelX = Math.max(0, Math.min(width - context.measureText(label).width, x - 12));
      context.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--muted');
      context.fillText(label, labelX, height - 6);
    }
  });
  canvas.setAttribute('aria-label', buckets.map(({from,to,value}) => `${from} to ${to} UTC, ${value} applications`).join('. '));
}

function candidateTable(candidates, showExperience) {
  if (!candidates.length) return empty('No candidates found', 'Adjust the filters or check back for new applications.', 'people');
  return `<div class="table-scroll candidate-list" tabindex="0" aria-label="Candidate list"><table>
    <thead><tr><th scope="col">Candidate</th><th scope="col">Job role</th><th scope="col">Resume review</th>
    ${showExperience ? '<th scope="col">Experience</th>' : ''}<th scope="col">Status</th><th scope="col">Applied</th><th scope="col"><span>Details</span></th></tr></thead>
    <tbody>${candidates.map(candidate => {
      const job = getJob(candidate.jobId);
      return `<tr>
        <td><button type="button" class="person" data-action="candidate" data-id="${candidate.id}">
          <span class="avatar ${candidate.tone}" aria-hidden="true">${escapeHtml(initials(candidate.name))}</span><span class="person-name">${escapeHtml(candidate.name)}</span>
        </button></td>
        <td>${escapeHtml(job?.title || candidate.jobTitle || 'Deleted role')}</td><td><span class="cell-label">Resume review</span>${processingBadge(candidate)}</td>
        ${showExperience ? `<td><span class="cell-label">Experience</span>${candidate.experience === null ? 'Unreported' : candidate.experience + (candidate.sample ? ' yrs' : ' yrs reported')}</td>` : ''}
        <td><span class="cell-label">Status</span>${statusBadge(candidate.status)}</td><td><span class="cell-label">Applied</span>${dateLabel(candidate.applied)}</td>
        <td><button type="button" class="icon-button row-action" data-action="candidate" data-id="${candidate.id}" aria-label="Review ${escapeHtml(candidate.name)}">${icon('arrow-up-right')}</button></td>
      </tr>`;
    }).join('')}</tbody>
  </table></div>`;
}

function visibleCandidates() {
  const norm = value => value.trim().toLowerCase();
  return state.candidates.filter(candidate =>
    norm(candidate.name + ' ' + (getJob(candidate.jobId)?.title || '')).includes(norm(filters.name)) &&
    (!filters.job || candidate.jobId === filters.job) &&
    (!filters.status || candidate.status === filters.status) &&
    (!filters.stage || state.hub.meetings?.[candidate.id]?.stage === filters.stage) &&
    (!filters.score || (candidate.score !== null && candidate.score >= Number(filters.score))) &&
    (!filters.skill || candidate.skills.some(skill => norm(skill).includes(norm(filters.skill)))) &&
    (!filters.experience || (candidate.experience !== null && candidate.experience >= Number(filters.experience))) &&
    (!filters.from || candidate.applied.slice(0, 10) >= filters.from) &&
    (!filters.to || candidate.applied.slice(0, 10) <= filters.to)
  ).sort(sessionInfo.apiOnly && !demo ? sortNewest : (a, b) => (b.score ?? -1) - (a.score ?? -1) || sortNewest(a, b));
}

function extraFilterCount() {
  return ['skill','score','experience','from','to','stage'].filter(key => filters[key] !== '').length;
}

function candidatesPage() {
  return `
    ${pageHeading('Candidates', 'Open a resume to check job evidence and prepare interview questions.', '<a class="btn secondary" href="#compare">Compare resumes</a>')}
    <div class="panel filter-panel">
      <label>Search candidates<input data-filter="name" type="search" placeholder="Name or job role" value="${escapeHtml(filters.name)}"></label>
      <label>Job posting<select data-filter="job">${option('', 'All roles', filters.job)}${state.jobs.map(job => option(job.id, job.title, filters.job)).join('')}</select></label>
      <label>Status<select data-filter="status">${option('', 'All statuses', filters.status)}${statuses.map(status => option(status, status, filters.status)).join('')}</select></label>
      <details class="extra-filters" ${extraFilterCount() ? 'open' : ''}>
      <summary>More filters <span data-extra-count>${extraFilterCount() || ''}</span></summary>
      <div><label>Hiring stage<select data-filter="stage">${option('', 'All stages', filters.stage)}${hiringStages.map(value => option(value,value,filters.stage)).join('')}</select></label>
      ${sessionInfo.apiOnly&&!demo?'':`<label>Minimum score<input data-filter="score" type="number" min="0" max="100" placeholder="0–100" value="${escapeHtml(filters.score)}"></label>`}
      <label>Matched skill<input data-filter="skill" type="search" placeholder="e.g. Python" value="${escapeHtml(filters.skill)}"></label>
      <label>Minimum experience<input data-filter="experience" type="number" min="0" max="70" placeholder="Years" value="${escapeHtml(filters.experience)}"></label>
      <label>Applied from (UTC)<input data-filter="from" type="date" value="${escapeHtml(filters.from)}"></label>
      <label>Applied through (UTC)<input data-filter="to" type="date" value="${escapeHtml(filters.to)}"></label>
      </div></details>
      <div class="actions">${button('Clear filters', 'clear-filters', 'x-lg')}</div>
    </div>
    <section class="panel table-panel">
      ${panelHead('Applications', '', `<div class="actions">${button('Export CSV', 'csv', 'download')}${button('Download PDF', 'pdf', 'file-earmark-pdf')}</div>`)}
      <div id="filtered-list">${candidateTable(visibleCandidates(), true)}</div>
    </section>`;
}

function jobsPage(isApplicant) {
  const jobs = state.jobs.filter(job => isApplicant ? job.open : Boolean(job.archived) === (jobView === 'archived'));
  const reviewAction = button('Post a job', 'new-job', 'plus-lg', 'primary');
  return `
    ${isApplicant ? pageHeading('Browse jobs', 'Find a role that fits your skills and save it for later.') :
      pageHeading('Job postings', 'Create, close, and manage active or archived postings.', reviewAction)}
    ${isApplicant ? `<div class="apply-banner applicant-banner">
      ${square('file-earmark-person', 'purple')}
      <div><h2>Get a private resume review</h2>
        <p>Check your score, find gaps and practice interview questions before you apply.</p></div>
      <a class="btn primary" href="#resume">${icon('stars')} ${state.savedResume?.review ? 'View my review' : 'Review my resume'}</a>
    </div>` : `<div class="role-tabs job-tabs" role="group" aria-label="Job list">
      <button type="button" data-action="job-view" data-id="current" aria-pressed="${jobView === 'current'}">Current postings</button>
      <button type="button" data-action="job-view" data-id="archived" aria-pressed="${jobView === 'archived'}">Archived</button>
    </div>`}
    ${isApplicant && jobs.length?openingFilters():''}
    ${jobs.length ? `<div class="jobs-grid">${jobs.map(job => jobCard(job, isApplicant)).join('')}</div>` :
      `<div class="panel">${empty(jobView === 'archived' && !isApplicant ? 'No archived postings' : 'No job postings',
        isApplicant ? 'Check back for open roles.' : 'Post a job to start accepting applications.', 'briefcase')}</div>`}`;
}

function jobCard(job, isApplicant) {
  const count = countForJob(job.id);
  const submitted = isApplicant && state.candidates.find(candidate => candidate.mine && candidate.jobId === job.id);
  const jobStatus = job.archived ? 'Archived' : job.open ? 'Open' : 'Closed';
  return `<article class="job-card" data-opening="${escapeHtml(job.id)}">
    <div class="job-top">${square(job.icon, job.tone)}${statusBadge(jobStatus)}</div>
    <div><h2>${escapeHtml(job.title)}</h2><p>${escapeHtml(job.team)} · ${escapeHtml(job.type)} · ${escapeHtml(job.mode)}</p></div>
    <div class="job-dates">
      <span>${icon('calendar3')} Posted ${dateLabel(job.created)}</span>
      ${job.deadline ? `<span>${icon('clock')} Closes ${dateLabel(job.deadline)} UTC</span>` : ''}
    </div>
    <p class="job-description" dir="auto">${escapeHtml(job.description)}</p>
    ${tags(job.skills)}
    ${jobExtras(job,isApplicant)}
    <div class="job-bottom">
      ${isApplicant ? `<span>${job.experience ? job.experience + '+ years experience' : 'Entry level'}</span>
        ${submitted ? button('View application', 'candidate', 'arrow-up-right', 'secondary', submitted.id) :
          button(state.savedResume ? 'Apply now' : 'Upload resume', 'apply', state.savedResume ? 'send' : 'cloud-arrow-up', 'primary', job.id)}` :
        `<button class="text-button" type="button" data-action="job-candidates" data-id="${job.id}">${count} application${count === 1 ? '' : 's'} ${icon('arrow-right')}</button>
        ${job.archived ? button('Restore posting', 'restore-job', 'arrow-counterclockwise', 'secondary', job.id) :
          button('Manage', 'edit-job', 'gear', 'secondary', job.id)}`}
    </div>
  </article>`;
}

function interviews() {
  const ready = state.candidates.filter(c => c.processing==='Ready' && c.canDownload || c.score != null).sort((a,b) =>
    Number(b.status === 'Shortlisted') - Number(a.status === 'Shortlisted') || sortNewest(a,b));
  return `
    ${pageHeading('Interview preparation', 'Open a guide for any screened application. Shortlisted candidates appear first.')}
    <section class="panel interview-list">
      ${panelHead('Candidate guides', 'Open an application for evidence, follow-ups and a practical exercise.')}
      ${ready.length ? ready.map(c => `<div class="guide-row">
        <div class="person"><span class="avatar ${c.tone}">${escapeHtml(initials(c.name))}</span>
          <div><button type="button" class="text-button" data-action="candidate" data-id="${c.id}">${escapeHtml(c.name)}</button>
          <small>${escapeHtml(getJob(c.jobId)?.title || c.jobTitle)}</small></div></div>
        <div class="sh-mini">${statusBadge(c.status)}${tool('Schedule & notes','workflow','calendar3','text-button',c.id)}</div>
        <div class="sh-stack">${state.hub.meetings?.[c.id]?'<small>'+escapeHtml(state.hub.meetings[c.id].stage)+(state.hub.meetings[c.id].link?' · '+dateLabel(state.hub.meetings[c.id].start_at,true):'')+'</small>':''}${button(c.score==null?'Open review':'Interview guide',c.score==null?'candidate':'open-interview','chat-square-text','secondary',c.id)}</div>
      </div>`).join('') : empty('No screened applications yet', 'Guides will appear after a readable resume is processed.', 'chat-square-text')}
    </section>`;
}

function showDialog(title, description, body, footer = '') {
  formVersion++;
  delete dialog.dataset.candidate;
  delete dialog.dataset.guide;
  document.querySelector('#dialog-body').innerHTML = `
    <div class="dialog-header">
      <div><h2 id="dialog-title">${escapeHtml(title)}</h2>${description ? `<p>${escapeHtml(description)}</p>` : ''}</div>
      <button type="button" data-action="close" class="icon-button" aria-label="Close dialog">${icon('x-lg')}</button>
    </div>
    ${body}
    ${footer ? `<div class="dialog-footer">${footer}</div>` : ''}`;
  if (!dialog.open) dialog.showModal();
  if(!demo) setAutomatic(activeKey);
}

function notify(message) {
  const toast = document.querySelector('#toast');
  clearTimeout(toastTimer);
  toast.textContent = message;
  toastTimer = setTimeout(() => { toast.textContent = ''; }, 3600);
}

function saveAndNotify(message) {
  const persisted = save();
  notify(persisted ? message : message + ' Browser storage is unavailable. Changes last until refresh.');
}

function editJob(id) {
  const job = getJob(id) || { title: '', team: '', type: 'Full-time', mode: 'Hybrid', experience: 0, skills: [], description: '', open: true };
  const editing = Boolean(id);
  showDialog(editing ? 'Manage job posting' : 'Post a job', 'Define the criteria candidates will be matched against.', `
    <form id="job-form" data-id="${id}">
      <div class="dialog-main">
        <label class="field">Job title<input name="title" required maxlength="100" value="${escapeHtml(job.title)}" placeholder="e.g. Python Developer"></label>
        ${tool('Draft description & skills','draft-job','stars')}
        ${!demo && sessionInfo.personalAI ? tool('Draft with API','ai-compose','stars','btn secondary','job'):''}
        <div class="form-grid">
          <label class="field">Team<input name="team" required maxlength="80" value="${escapeHtml(job.team)}" placeholder="e.g. Engineering"></label>
          <label class="field">Minimum experience (years)<input name="experience" type="number" min="0" max="70" required value="${job.experience}"></label>
          <label class="field">Employment type<select name="type">${['Full-time', 'Part-time', 'Contract', 'Internship'].map(type => option(type, type, job.type)).join('')}</select></label>
          <label class="field">Work arrangement<select name="mode">${['Hybrid', 'Remote', 'On-site'].map(mode => option(mode, mode, job.mode)).join('')}</select></label>
        </div>
        <label class="field">Required skills<input name="skills" required maxlength="350" value="${escapeHtml(job.skills.join(', '))}" placeholder="Python, Flask, SQL"></label>
        <label class="field">Job description<textarea name="description" required maxlength="1500" placeholder="Describe the role and expected responsibilities.">${escapeHtml(job.description)}</textarea></label>
        <label class="field">Application deadline (optional, UTC)<input name="deadline" type="date" value="${escapeHtml(job.deadline || '')}"></label>
        ${editing ? `<label class="field checkbox-field"><input name="open" type="checkbox" ${(job.accepting ?? job.open) ? 'checked' : ''}> Accept applications</label>` : ''}
        <p class="form-error" role="alert" hidden></p>
      </div>
      <div class="dialog-footer">
        ${editing && countForJob(id) ? button('Archive posting', 'confirm-archive', 'archive', 'secondary', id) : ''}
        ${editing && !countForJob(id) ? button('Delete posting', 'confirm-delete', 'trash', 'danger', id) : ''}
        ${button('Cancel', 'close')}
        <button type="submit" class="btn primary">${editing ? 'Save changes' : 'Post job'}</button>
      </div>
    </form>`);
}

function formError(form, message) {
  const error = form.querySelector('.form-error');
  error.hidden = !message;
  error.textContent = message;
}

async function submitJob(form) {
  const values = new FormData(form);
  const id = form.dataset.id;
  const rawSkills = String(values.get('skills')).split(',').map(skill => skill.trim()).filter(Boolean);
  const skills = [...new Map(rawSkills.map(skill => [skill.toLowerCase(), skill])).values()];
  const title = values.get('title').trim();
  const team = values.get('team').trim();
  const description = values.get('description').trim();
  if (!title || !team || !description || !skills.length) {
    formError(form, 'Enter a job title, team, description, and at least one required skill.');
    return;
  }
  const details = {
    title, team, description, skills, experience: Number(values.get('experience')),
    type: values.get('type'), mode: values.get('mode'), open: id ? values.has('open') : true,
    deadline: values.get('deadline') || null,
  };
  if (!demo) {
    const submit = form.querySelector('[type="submit"]');
    submit.disabled = true;
    try {
      await finishMutation(id ? '/jobs/' + id : '/jobs', {
        method: id ? 'PATCH' : 'POST', body: details,
      }, id ? 'Job posting updated.' : 'Job posted.', () => { dialog.close(); go('jobs'); });
    } catch (error) {
      formError(form, error.message);
    } finally {
      submit.disabled = false;
    }
    return;
  }
  const updated = new Date().toISOString();
  const listing = { ...details, updated, accepting: details.open,
    open: details.open && (!details.deadline || details.deadline >= updated.slice(0, 10)) };
  if (id) Object.assign(getJob(id), listing);
  else state.jobs.unshift({ ...listing, id: crypto.randomUUID(), icon: 'briefcase', tone: 'purple', created: updated });
  jobView = 'current';
  dialog.close();
  saveAndNotify(id ? 'Job posting updated.' : 'Job posted.');
  go('jobs');
}


async function candidateDialog(id) {
  const summary = getCandidate(id);
  if (!summary || (role === 'applicant' && !summary.mine)) return;
  if (role === 'applicant') return openApplication(id);
  const requestId = ++detailRequest;
  const version = formVersion;
  const extra = demo ? {} : await api('/applications/' + id);
  if (requestId !== detailRequest || version !== formVersion) return;
  const latest = getCandidate(id);
  if (!latest) return;
  const candidate = { ...latest, ...extra };
  const job = getJob(candidate.jobId);
  const roleTitle = job?.title || candidate.jobTitle || 'this role';
  const focusSkill = candidate.skills[0] || job?.skills[0] || 'a relevant skill';
  const questions = candidate.questions?.length ? candidate.questions : [
    `Walk through how you used ${focusSkill} in a recent project. How did you verify the result?`,
    `How would you approach an assignment for ${roleTitle} that required ${candidate.missing[0] || 'a difficult trade-off'}?`,
    'Describe a time you clarified an ambiguous requirement. How did you help the team reach a decision?',
  ];
  const preparation = candidate.status === 'Shortlisted' && candidate.score != null ? `
    <section class="feedback"><h3>Interview questions</h3><ol>
      ${questions.map((question, index) => `<li><strong>${['Technical', 'Role scenario', 'Behavioral'][index]}</strong> ${escapeHtml(question)}</li>`).join('')}
    </ol></section>` : '';
  const evidence = Object.entries(candidate.evidence || {}).filter(([, excerpt]) => excerpt);
  const analysis = candidate.score == null && candidate.processing==='Ready' ? '' : candidate.score == null ? `<section class="feedback" aria-live="polite">
    <h3>${candidate.processing === 'Needs attention' ? 'Manual review needed' : 'Resume processing'}</h3>
    <p>${escapeHtml(candidate.issue || 'SmartHire is extracting text and checking the required skills.')}</p>
  </section>` : `
    <div class="detail-grid">
      <section><h3>Matched skills</h3>${candidate.skills.length ? tags(candidate.skills) : '<p>None found</p>'}</section>
      <section><h3>Skills to verify</h3>${candidate.missing.length ? tags(candidate.missing) : '<p>All required skills found</p>'}</section>
    </div>
    ${evidence.length ? `<details class="resume-section" open><summary>Evidence from the resume</summary>
       <dl>${evidence.map(([skill, excerpt]) => `<div><dt>${escapeHtml(skill)}</dt><dd>${escapeHtml(excerpt)}</dd></div>`).join('')}</dl>
    </details>` : ''}
    ${resumeProfile(candidate.profile, candidate.source)}`;
  const updated = candidate.updated || candidate.applied;
  const events = candidate.timeline || [{ label: 'Application submitted', occurred: candidate.applied }];
  showDialog(candidate.name, roleTitle, `
    <div class="dialog-main">
      <div class="actions">${statusBadge(candidate.status)} ${processingBadge(candidate)}</div>
      <div class="detail-dates"><div><span>Applied</span>${dateLabel(candidate.applied, true)}</div>
      <div><span>Last updated</span>${dateLabel(updated, true)}</div></div>
      ${candidate.score != null ? `<p>${candidate.sample ? 'Sample match score' :
        'The match score shows the share of required skills evidenced in the resume. Review proficiency and experience separately.'}</p>` : ''}
      ${candidate.email ? `<p>Applicant contact <a class="text-button" href="mailto:${escapeHtml(candidate.email)}">${escapeHtml(candidate.email)}</a></p>` : ''}
      ${candidate.experience == null ? '' : `<p>Relevant experience: ${candidate.experience} ${candidate.experience === 1 ? 'year' : 'years'}${candidate.sample ? '' : ' reported'}</p>`}
      ${analysis}
      ${meetingCard(id)}
      ${tool('Schedule, notes & offers','workflow','calendar3','btn secondary',id)}
      ${candidate.score == null ? '' : `<div class="guide-link">
        <div><strong>Interview preparation</strong><p>${escapeHtml(candidate.source || 'Structured interview')} · Questions and rating guide</p></div>
        ${button('Interview guide','open-interview','chat-square-text','primary',id)}
      </div>`}
      ${candidate.insights?.highlights?.length ? `<section class="feedback">
        <h3>Examples to verify</h3><p>Local AI selected these excerpts. Confirm the context with the candidate.</p>
        <ul>${candidate.insights.highlights.map(line => `<li>${escapeHtml(line)}</li>`).join('')}</ul>
      </section>` : ''}
      ${candidate.canDownload && candidate.processing==='Ready' && !state.hub.profile.blind ? reviewChatPanel('application', id) : ''}
      ${preparation}
      <section><h3>Review decision</h3>
        <label class="field">Application status<select id="decision" data-id="${id}">${statuses.map(status => option(status, status, candidate.status)).join('')}</select></label>
      </section>
      <details class="resume-section"><summary>Application timeline</summary><ol class="timeline">
        ${events.map(event => `<li><span>${escapeHtml(event.label)}</span>${dateLabel(event.occurred, true)}</li>`).join('')}
      </ol></details>
    </div>`, [
      candidate.canDownload ? `<a class="btn secondary" href="/api/applications/${id}/resume" download>${icon('download')} Download resume</a>` : '',
      button('Done', 'close', '', 'primary'),
    ].join(''));
  dialog.dataset.candidate = id;
  syncReviewChat(true);
}

function resumeProfile(profile, source) {
  if (!profile?.name) return '';
  const fields = [
    ['Name', [profile.name]],
    ['Contact', [...(profile.emails || []), ...(profile.phones || [])]],
    ['Skills', profile.skills],
    ['Education', profile.education],
    ['Experience', profile.experience],
    ['Projects', profile.projects],
  ];
  return `<details class="resume-section"><summary>Parsed resume</summary>
    ${source ? `<small>${escapeHtml(source)} · Verify these details against the original resume.</small>` : ''}
    <dl>${fields.map(([label, values]) => `
      <div><dt>${label}</dt><dd>${values?.length ? values.map(escapeHtml).join('<br>') : 'No details detected'}</dd></div>`).join('')}
    </dl>
  </details>`;
}

function resumePicker() {
  return `<div class="resume-picker">
    ${square('cloud-arrow-up', 'purple')}
    <label class="field">Resume
      <input name="resume" required type="file" accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        aria-describedby="resume-hint">
    </label>
    <p id="resume-hint">Drop a PDF or DOCX here · Maximum 5 MB. The recruiter may use a third-party AI provider to review filtered text.</p>
  </div>`;
}

function applyDialog(id) {
  const job = getJob(id);
  if (!job?.open) return;
  const existing = state.candidates.find(candidate => candidate.mine && candidate.jobId === id);
  if (existing) return candidateDialog(existing.id);
  showDialog('Apply for ' + job.title, [job.team, job.type, job.mode].join(' · '), `
    <form id="apply-form" data-id="${id}">
      <div class="dialog-main">
        <div class="job-dates"><span>${icon('calendar3')} Posted ${dateLabel(job.created)}</span>
          ${job.deadline ? `<span>${icon('clock')} Closes ${dateLabel(job.deadline)} UTC</span>` : ''}
        </div>
        <p>${escapeHtml(job.description)}</p>
        <section><h3>Required skills</h3>${tags(job.skills)}</section>
        ${demo ? '<label class="field">Your name<input name="name" required maxlength="100" placeholder="Full name" autocomplete="name"></label>' : ''}
        <label class="field">Relevant experience (years, optional)<input name="experience" type="number" min="0" max="70" placeholder="Whole years"></label>
        ${applicationResumePicker()}
        ${demo ? button('Use sample resume', 'sample-resume', 'file-earmark-pdf') : ''}
        <p>${demo ? 'Use a fictional resume. The demo keeps your results in this tab until you exit.' :
          'The recruiter can read your resume and may use a third-party AI provider to review filtered text. Filtering may leave identifying details.' +
          (sessionInfo.aiEnabled ? ' Selected sections with contact details removed may be processed by an external AI provider.' : '')}</p>
        <p class="form-error" role="alert" hidden></p>
      </div>
      <div class="dialog-footer">${button('Cancel', 'close')}<button type="submit" class="btn primary">${icon('send')} Submit application</button></div>
    </form>`);
}

function replaceResumeDialog(id) {
  showDialog('Replace your resume', 'Your application and original submission date will be kept.', `
    <form id="replace-form" data-id="${id}">
      <div class="dialog-main">${resumePicker()}<p class="form-error" role="alert" hidden></p></div>
      <div class="dialog-footer">${button('Cancel', 'candidate', '', 'secondary', id)}
        <button type="submit" class="btn primary">${icon('cloud-arrow-up')} Upload replacement</button>
      </div>
    </form>`);
}

async function useSampleResume() {
  const form = document.querySelector('#apply-form, #private-form');
  if (!demo || !form) return;
  const response = await fetch('/demo/sample-resume.pdf');
  if (!response.ok) throw new Error('The sample resume couldn’t be prepared.');
  const file = new File([await response.blob()], 'smarthire-sample-resume.pdf', { type: 'application/pdf' });
  if (!form.isConnected) return;
  const transfer = new DataTransfer();
  transfer.items.add(file);
  form.elements.resume.files = transfer.files;
  if (form.elements.name && !form.elements.name.value.trim()) form.elements.name.value = 'Alex Rivera';
  if (form.elements.experience && !form.elements.experience.value) form.elements.experience.value = '2';
  formError(form, '');
  notify('Sample resume selected.');
}

async function submitApplication(form) {
  const version = formVersion;
  const isReplacement = form.id === 'replace-form';
  const id = form.dataset.id;
  const job = getJob(id);
  const data = new FormData(form);
  const name = demo ? data.get('name').trim() : sessionInfo.user.name;
  const resume = data.get('resume');
  const usingSaved = !demo && !isReplacement && data.get('savedResume');
  if (!name || (!usingSaved && (!resume?.size || resume.size > 5 * 1024 * 1024 || !/\.(pdf|docx)$/i.test(resume.name)))) {
    formError(form, 'Choose a PDF or DOCX file up to 5 MB and complete the required fields.');
    return;
  }
  const submit = form.querySelector('[type="submit"]');
  const label = submit.innerHTML;
  submit.disabled = true;
  submit.textContent = usingSaved ? 'Submitting application…' : 'Uploading resume…';
  formError(form, '');
  try {
    let applicationId;
    if (!demo) {
      const path = isReplacement ? '/applications/' + id + '/resume' : '/jobs/' + job.id + '/applications';
      const result = await api(path, { method: isReplacement ? 'PATCH' : 'POST', body: data });
      await refreshWorkspace();
      applicationId = isReplacement ? id : result.id;
    } else {
      data.set('job', JSON.stringify(job));
      const result = await api('/resume', { method: 'POST', body: data, signal: AbortSignal.timeout(12000) });
      if (version !== formVersion || !dialog.open) return;
      if (!job?.open || state.candidates.some(candidate => candidate.mine && candidate.jobId === job.id)) {
        throw new Error('Check your applications or choose another open role.');
      }
      const stamp = new Date().toISOString();
      applicationId = crypto.randomUUID();
      state.candidates.unshift({
        ...result, id: applicationId, name, jobId: id, jobTitle: job.title, skills: result.matched,
        status: 'In review', processing: 'Ready', applied: stamp, updated: stamp, tone: 'purple', mine: true,
        filename: resume.name, resumeUpdated: stamp,
        experience: data.get('experience') ? Number(data.get('experience')) : null,
        timeline: [{ label: 'Application submitted', occurred: stamp }, { label: 'Resume screened', occurred: stamp }],
      });
      save();
    }
    if (version !== formVersion || !dialog.open) return;
    notify(isReplacement ? 'Replacement uploaded for screening.' : 'Application submitted.');
    openApplication(applicationId);
  } catch (error) {
    if (version === formVersion && dialog.open) {
      formError(form, error.name === 'TimeoutError' ? 'Resume processing timed out. Please try again.' : error.message);
    }
  } finally {
    if (form.isConnected) {
      submit.disabled = false;
      submit.innerHTML = label;
    }
  }
}

function showAccount() {
  const label = role==='admin'?'Administrator':role === 'recruiter' ? 'Recruiter' : 'Applicant';
  if (demo) {
    showDialog(label + ' demo', 'This workspace uses sample data.',
      '<div class="dialog-main"><p>Exit to clear this demo and return to sign in.</p></div>',
      button('Exit demo', 'exit-demo', 'box-arrow-right', 'primary'));
    return;
  }
  const user = sessionInfo.user;
  showDialog(user.name, label + ' account',
    `<div class="dialog-main"><p>${escapeHtml(user.email)}</p><a class="btn secondary" data-rc-work href="#settings">${icon("gear")} Settings</a></div>`,
    button('Sign out', 'sign-out', 'box-arrow-right', 'primary'));
}

function showActivity() {
  if(role==='admin') return go('logs');
  if(state.hub.events?.length) return notifications();
  const applicant = role === 'applicant';
  const latest = state.candidates.filter(candidate => !applicant || candidate.mine)
    .sort((a, b) => (b.updated || b.applied).localeCompare(a.updated || a.applied)).slice(0, 5);
  showDialog('Recent activity', applicant ? 'Updates to your applications' : 'Applications to your job postings', `<div class="dialog-main">
    ${latest.length ? `<ul class="activity-list">${latest.map(candidate => `
      <li>${square('file-earmark-person', candidate.tone)}<div>
        <button type="button" class="text-button" data-action="candidate" data-id="${candidate.id}">${applicant ? '' : escapeHtml(candidate.name) + ' · '}${escapeHtml(getJob(candidate.jobId)?.title || 'Application')}</button>
        <small>${dateLabel(candidate.updated || candidate.applied)} · ${candidate.status}</small>
      </div></li>`).join('')}</ul>` :
      empty('No activity yet', applicant ? 'Your applications will appear here after you apply.' : 'New applications will appear here.')}
  </div>`);
}

function showSearch() {
  const applicant = role === 'applicant';
  showDialog('Quick search', applicant ? 'Find open jobs and your applications' : 'Find your job postings and candidates', `
    <div class="dialog-main">
      <label class="field">Search workspace<input type="search" id="quick-input" placeholder="${applicant ? 'Enter a job title' : 'Enter a name or job title'}" autofocus></label>
      <div id="quick-results" aria-live="polite"></div>
    </div>`);
  updateSearch('');
  document.querySelector('#quick-input').focus();
}

function updateSearch(rawValue) {
  const value = rawValue.trim().toLowerCase();
  const applicant = role === 'applicant';
  const matches = title => title.toLowerCase().includes(value);
  const items = [];
  for (const job of state.jobs) {
    if (!matches(job.title)) continue;
    if (applicant) {
      const mine = state.candidates.find(candidate => candidate.mine && candidate.jobId === job.id);
      if (mine) items.push([mine.id, job.title, 'My application', 'candidate']);
      else if (job.open) items.push([job.id, job.title, 'Open job', 'apply']);
    } else if (!job.archived) {
      items.push([job.id, job.title, 'Job posting', 'edit-job']);
    }
    if (items.length === 8) break;
  }
  if (!applicant && value) {
    const candidates = state.candidates.filter(candidate => matches(candidate.name)).slice(0, 6);
    items.push(...candidates.map(candidate => [candidate.id, candidate.name, 'Candidate', 'candidate']));
  }
  document.querySelector('#quick-results').innerHTML = items.length ? items.map(([id, name, kind, action]) => `
    <button type="button" class="search-result" data-id="${id}" data-action="${action}">${escapeHtml(name)} <small>${kind}</small></button>`).join('') :
    '<p>No matching results.</p>';
}

function csvCell(value) {
  const text = String(value ?? '');
  const safe = /^[\s]*[=+\-@]/u.test(text) || /^[\r\n\t]/u.test(text) ? "'" + text : text;
  return '"' + safe.replaceAll('"', '""') + '"';
}

async function exportCandidates(format) {
  if(state.hub.profile.blind)return notify('Exports are disabled in blind screening.');
  const rows = visibleCandidates();
  if (!rows.length) {
    notify('There are no candidates to export with these filters.');
    return;
  }
  if (format === 'pdf') {
    const payload = demo ? { rows: rows.map(candidate => ({
      ...candidate, jobTitle: getJob(candidate.jobId)?.title || candidate.jobTitle || 'Job role',
    })) } : { ids: rows.map(candidate => candidate.id) };
    const response = await fetch(demo ? '/api/demo/reports/pdf' : '/api/reports/pdf', {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': sessionInfo.csrf },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error((await response.json()).error || 'The PDF report could not be generated.');
    saveReport(await response.blob(), 'smarthire-candidates.pdf');
    notify('PDF report downloaded.');
    return;
  }
  const columns = [
    ['Candidate', 'Job role', 'Match score', 'Status', 'Experience years', 'Matched skills', 'Skills to verify', 'Applied (UTC)', 'Updated (UTC)'],
    ...rows.map(candidate => [
      candidate.name, getJob(candidate.jobId)?.title || candidate.jobTitle, candidate.score, candidate.status, candidate.experience,
      candidate.skills.join(', '), candidate.missing.join(', '), candidate.applied, candidate.updated || candidate.applied,
    ]),
  ];
  const contents = columns.map(row => row.map(csvCell).join(',')).join('\r\n');
  saveReport(new Blob(['\uFEFF', contents], { type: 'text/csv;charset=utf-8' }), 'smarthire-candidates.csv');
  notify('Candidate report exported.');
}

function saveReport(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function clearFilters() {
  for (const key of Object.keys(filters)) filters[key] = '';
}

async function archivePosting(id, archived) {
  const message = archived ? 'Job posting archived.' : 'Posting restored as closed.';
  const after = () => {
    if (dialog.open) dialog.close();
    render();
  };
  if (!demo) {
    await finishMutation('/jobs/' + id + '/archive', { method: 'POST', body: { archived } }, message, after);
  } else {
    const updated = new Date().toISOString();
    Object.assign(getJob(id), { archived: archived ? updated : null, open: false, accepting: false, updated });
    saveAndNotify(message);
    after();
  }
}

const actions = {
  'new-job': () => editJob(''),
  'open-interview': openInterview,
  'export-interview': exportInterview,
  'edit-job': editJob,
  apply: applyDialog,
  'sample-resume': useSampleResume,
  'replace-resume': replaceResumeDialog,
  'save-file': replaceSavedDialog,
  'reset-review': () => {
    if(demoReview && privateResult?.detail?.coaching)state.hub.previous={...privateResult.detail.coaching.rating,title:demoReview.review.target.title,created:demoReview.uploaded};
    demoReview = privateResult = null; privateTab(false); },
  'retry-private': () => { privateResult = null; render(); },
  'change-target': () => showDialog('Change review target', 'This will replace your previous review.',
    '<div class="dialog-main">' + targetForm(state.savedResume) + '</div>'),
  'practice-private': () => privateTab(!privatePractice),
  'private-breakdown': () => privateTab(false, true),
  'feedback-private': () => privateTab(false),
  'interview-private': () => privateTab(true),
  'remove-file': id => showDialog('Remove saved resume?', 'You’ll need to upload a new resume for future applications. Previously submitted copies stay with those applications.',
    '', button('Cancel', 'close') + button('Remove file', 'delete-file', 'trash', 'danger', id)),
  'delete-file': id => finishMutation('/me/resume/' + id, { method: 'DELETE' }, 'Saved resume removed.', () => {
    dialog.close();
    render();
  }),
  'exit-demo': () => {
    if (!demo) return;
    try { sessionStorage.removeItem(demoKey()); } catch { /* Storage is optional. */ }
    leaveWorkspace();
  },
  'job-view': view => { jobView = view; render(); },
  'confirm-archive': id => showDialog('Archive job posting?', 'This posting will stop accepting new applications. Its existing candidates stay available.',
    '', button('Cancel', 'edit-job', '', 'secondary', id) + button('Archive posting', 'archive-job', 'archive', 'primary', id)),
  'archive-job': id => archivePosting(id, true),
  'restore-job': id => archivePosting(id, false),
  candidate: candidateDialog,
  'download-practice': downloadPracticeGuide,
  'retry-review': () => { reviewDetails = null; render(); },
  'rating-breakdown': () => {
    const { id } = reviewRoute();
    const target = reviewLink(id);
    if (location.hash !== target) {
      location.hash = target;
      window.addEventListener('hashchange', expandRating, { once: true });
    } else {
      expandRating();
    }
  },
  account: showAccount,
  activity: showActivity,
  search: showSearch,
  close: () => dialog.close(),
  recover: () => showRecovery('request',document.querySelector('#auth-email')?.value),
  'resend-verification': async () => {
    await api('/verification/resend', { method: 'POST' });
    renderVerification('A new verification email is on its way.');
  },
  'auth-toggle': () => { signUp = !signUp; renderAuth(); },
  'sign-out': async () => {
    await api('/logout', { method: 'POST' });
    sessionChannel?.postMessage('changed');
    leaveWorkspace();
  },
  'confirm-withdraw': id => {
    showDialog('Withdraw this application?', 'The recruiter will lose access to your application and resume.',
      '<div class="dialog-main"><p>You can submit a new application if the posting is still open.</p></div>',
      button('Keep application', 'candidate', '', 'secondary', id) + button('Withdraw application', 'withdraw', '', 'danger', id));
  },
  withdraw: async id => {
    if (!demo) {
      await finishMutation('/applications/' + id, { method: 'DELETE' }, 'Application withdrawn.', () => {
        dialog.close();
        go('applications');
      });
    } else if (state.candidates.some(candidate => candidate.id === id && candidate.mine)) {
      state.candidates = state.candidates.filter(candidate => candidate.id !== id);
      dialog.close();
      saveAndNotify('Application withdrawn.');
      go('applications');
    }
  },
  csv: () => exportCandidates('csv'),
  pdf: () => exportCandidates('pdf'),
  'clear-filters': () => { clearFilters(); render(); },
  'home-review': section => {
    const review = (demo ? demoReview : state.savedResume)?.review;
    privatePractice = false;
    go('resume');
    if (review?.processing === 'Ready' && (!sessionInfo.apiOnly || Number.isFinite(review.writingScore))) {
      // Start a single load when needed, then select the intended tab before rendering.
      if (privateResult?.id !== review.id) loadPrivateReview(review);
      privateResult.section = section;
    }
  },
  'pipeline-filter': filterPipeline,
  'activity-range': range => {
    const row = activityBuckets().find(b => b.from + '/' + b.to === range);
    if (!row) { drawChart(); return; }
    clearFilters();
    filters.from = row.from;
    filters.to = row.to;
    go('candidates');
  },
  'review-queue': () => { clearFilters(); filters.status = 'In review'; go('candidates'); },
  'job-candidates': id => { clearFilters(); filters.job = id; go('candidates'); },
  'confirm-delete': id => {
    showDialog('Delete this job posting?', 'This permanently removes the posting from your workspace.',
      '<div class="dialog-main"><p>The posting has no applications.</p></div>',
      button('Keep posting', 'edit-job', '', 'secondary', id) + button('Delete posting', 'delete-job', 'trash', 'danger', id));
  },
  'delete-job': async id => {
    if (countForJob(id)) return;
    if (!demo) {
      await finishMutation('/jobs/' + id, { method: 'DELETE' }, 'Job posting deleted.', () => {
        dialog.close();
        render();
      });
      return;
    }
    state.jobs = state.jobs.filter(job => job.id !== id);
    dialog.close();
    saveAndNotify('Job posting deleted.');
    render();
  },
};

const roleActions = {
  admin:new Set(),
  applicant: new Set(['home-review','reset-review','change-target','retry-private','practice-private','private-breakdown',
    'feedback-private','interview-private','apply', 'sample-resume', 'replace-resume', 'download-practice', 'retry-review',
    'rating-breakdown', 'confirm-withdraw', 'withdraw', 'save-file', 'remove-file', 'delete-file']),
  recruiter: new Set(['open-interview','export-interview','new-job', 'edit-job', 'job-view', 'confirm-archive', 'archive-job', 'restore-job',
    'csv', 'pdf', 'clear-filters', 'activity-range', 'pipeline-filter', 'review-queue', 'job-candidates', 'confirm-delete', 'delete-job']),
};
const sharedActions = new Set(['account', 'search', 'activity', 'candidate', 'close']);

function canUse(action) {
  if (leaving) return false;
  if(action==='close')return true;
  if (!sessionInfo.user && !demo) return ['recover', 'auth-toggle'].includes(action);
  if (action === 'sign-out') return !!sessionInfo.user;
  if (action === 'resend-verification') return sessionInfo.user && !sessionInfo.user.verified;
  if (!role) return false;
  return (demo && action === 'exit-demo') || sharedActions.has(action) || roleActions[role].has(action);
}

document.addEventListener('click', event => {
  if (event.target.closest('.skip-link')) {
    event.preventDefault();
    document.querySelector('#main')?.focus();
    return;
  }
  const control = event.target.closest('[data-action]');
  if (!control) return;
  event.preventDefault();
  const { action, id } = control.dataset;
  if (canUse(action)) Promise.resolve(actions[action](id)).catch(error => notify(error.message));
});
document.addEventListener('submit', event => {
  const form = event.target;
  if (['job-form', 'apply-form', 'replace-form', 'private-form', 'auth-form', 'recovery-form'].includes(form.id)) event.preventDefault();
  if (form.id === 'auth-form') submitAuth(form);
  if (role === 'applicant' && form.id === 'private-form') savePrivateFile(form, event.submitter);
  if (form.id === 'recovery-form') submitRecovery(form);
  if (role === 'recruiter' && form.id === 'job-form') submitJob(form);
  if (role === 'applicant' && ['apply-form', 'replace-form'].includes(form.id)) submitApplication(form);
});
document.addEventListener('input', event => {
  const control = event.target;
  if (control.id === 'quick-input') updateSearch(control.value);
  if (control.dataset.filter && role === 'recruiter') {
    filters[control.dataset.filter] = control.value;
    document.querySelector('[data-extra-count]').textContent = extraFilterCount() || '';
    document.querySelector('#filtered-list').innerHTML = candidateTable(visibleCandidates(), true);
  }
});
document.addEventListener('change', async event => {
  const control = event.target;
  if (role === 'applicant' && control.matches('[data-practiced]')) markPracticed(control);
  if (control.name === 'scope') {
    const fields = control.form.querySelector('.custom-target');
    fields.hidden = control.value !== 'custom';
    fields.querySelectorAll('input, textarea').forEach(input => {
      input.disabled = fields.hidden;
      input.required = !fields.hidden && input.name !== 'description' && (!sessionInfo.apiOnly || input.name !== 'skills');
    });
  }
  if (control.name === 'savedResume') {
    const group = control.closest('.resume-choice');
    group.querySelector('.resume-picker').hidden = !!control.value;
    group.querySelector('input[type="file"]').disabled = !!control.value;
    group.querySelector('.saved-choice').hidden = !control.value;
  }
  if (control.id === 'chart-period') {
    chartPeriod = Number(control.value);
    drawChart();
  }
  if (control.id === 'decision' && role === 'recruiter') {
    const id = control.dataset.id;
    const previous = getCandidate(id).status;
    if (!demo) {
      control.disabled = true;
      try {
        await finishMutation('/applications/' + id, {
          method: 'PATCH', body: { status: control.value, previous },
        }, 'Application status updated.', () => { render(); return candidateDialog(id); });
      } catch (error) {
        control.value = previous;
        notify(error.message);
      } finally {
        control.disabled = false;
      }
      return;
    }
    const candidate = getCandidate(id);
    if(control.value!=='Shortlisted')delete state.hub.meetings[id];
    const stamp = new Date().toISOString();
    const timeline = candidate.timeline || [{ label: 'Application submitted', occurred: candidate.applied }];
    timeline.push({ label: 'Status changed to ' + control.value.toLowerCase(), occurred: stamp });
    Object.assign(candidate, { status: control.value, updated: stamp, timeline });
    saveAndNotify('Application status updated.');
    render();
    candidateDialog(id);
  }
});
document.addEventListener('keydown', event => {
  if (role && (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    showSearch();
  }
});
dialog.addEventListener('close', () => {
  formVersion++;
  if (!dialog.open) {
    delete dialog.dataset.candidate;
    delete dialog.dataset.guide;
    interviewSheet = null;
    document.querySelector('#dialog-body').replaceChildren();
  }
});
window.addEventListener('hashchange',()=>{if(dialog.open)dialog.close();render();window.scrollTo(0,0)});
window.addEventListener('resize', drawChart);
document.fonts.ready.then(drawChart);
bootstrap();
