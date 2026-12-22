import {ArrowRight, Check, FileText, AudioLines, Sparkles, LockKeyhole, Mail, Layers} from 'lucide-react'
import type {AuthState} from './contracts'

export function Brand({href='/'}:{href?:string}){
  return <a className="brand new-brand" href={href} dir="ltr">
    <span><Layers size={22} strokeWidth={2.5}/></span>SmartHire</a>
}
export function Icon({name}:{name:string}){return <i className={'bi bi-'+name} aria-hidden/>}
export function Preferences({urdu}:{urdu:boolean}){
  return <div className="sh-prefs">
    <button type="button" className="icon-button" data-tool="theme" aria-label="Change theme" title="Change theme">
      <Icon name={typeof document!=='undefined'&&document.documentElement.dataset.theme==='night'?'sun':'moon-stars'}/></button>
    <button type="button" className="text-button" data-tool="language">{urdu?'EN':'اردو'}</button></div>
}

function Illustration(){
  return <section className="showcase" aria-hidden="true" dir="ltr">
    <svg className="silk" viewBox="0 0 700 900" preserveAspectRatio="none">
      {Array.from({length:56},(_,i)=><path key={i} fill="none" stroke="#faf7ff" opacity=".19"
        d={`M-80 ${545+i*7} C 240 ${-50+i*14}, 345 ${920+i*6}, 790 ${125+i*6}`}/>)}
    </svg>
    <div className="product-art" translate="no">
      <div className="paper">
        <div className="paper-top"><span><FileText size={22}/></span><div><b>Resume review</b><small>Product designer</small></div><Sparkles size={20}/></div>
        <div className="paper-score"><strong>86</strong><div><b>Writing score</b><small>Clear project examples</small></div></div>
        <div className="paper-list">{['Experience','Skills','Projects'].map((k,i)=><div key={k}><Check size={15}/><b>{k}</b><span><i style={{width:[84,96,70][i]+'%'}}/></span></div>)}</div>
      </div>
      <div className="floating tip"><Sparkles size={18}/> AI feedback</div>
      <div className="floating prep"><span><AudioLines size={22}/></span><div>Interview practice<small>Behavioral questions</small></div></div>
    </div>
    <div className="pitch"><h2>From resume<br/>to interview.</h2>
      <p>Find your next role or your next teammate. Review the evidence and prepare for the conversation.</p></div>
  </section>
}

export function Access({session:s,signUp:join,error,steps,urdu,promoCode}:AuthState){
  const mailOff=join&&s.signupOtp&&!s.recoveryEnabled
  return <main id="main" tabIndex={-1} className="entry">
    <section className="entry-main">
      <header><Brand/><Preferences urdu={urdu}/></header>
      <div className="access-content">
        {steps&&<div dangerouslySetInnerHTML={{__html:steps}}/>}
        <h1>{join?'Create your account':'Welcome back'}</h1>
        <p>{join?'Choose the workspace you’ll use with this email.':'Sign in to your SmartHire workspace.'}</p>
        <form id="auth-form">
          {join&&s.recruiterSignup&&<fieldset className="account-types"><legend>Account type</legend>
            <label><input type="radio" name="role" value="applicant" defaultChecked/><span><Icon name="mortarboard"/> Applicant</span></label>
            <label><input type="radio" name="role" value="recruiter"/><span><Icon name="briefcase"/> Recruiter</span></label>
          </fieldset>}
          {join&&<label className="field">Full name<input name="name" autoComplete="name" maxLength={100} required/></label>}
          <div className="field"><label htmlFor="auth-email">Email address</label>
            <div className="entry-input"><Mail size={18}/><input id="auth-email" name="email" type="email" dir="ltr" placeholder="you@example.com" autoComplete="email" required maxLength={254}/></div>
          </div>
          <div className="field"><div className="auth-label"><label htmlFor="auth-password">Password</label>
            {!join&&<button type="button" className="text-button recover-link" data-action="recover">Forgot password?</button>}</div>
            <div className="entry-input"><LockKeyhole size={18}/>
              <input id="auth-password" type="password" name="password" dir="ltr" required maxLength={128}
                autoComplete={join?'new-password':'current-password'} minLength={join?12:undefined} placeholder={join?'At least 12 characters':'Enter your password'}/>
              <button type="button" className="eye-control" aria-label="Show password" aria-pressed="false" aria-controls="auth-password"><Icon name="eye"/></button>
            </div>
            {join&&<small id="password-hint">Use at least 12 characters.</small>}
          </div>
          {join&&<label className="field" id="invite-field">Referral code (optional)
            <input name="invite" dir="ltr" autoComplete="off" spellCheck={false} defaultValue={promoCode} maxLength={180} placeholder="SH-…"/>
          </label>}
          <p role="alert" className="form-error" hidden={!error}>{error}</p>
          {mailOff?<><p role="status" className="mail-off">Sign-up email is temporarily unavailable. Please try again later.</p>
            {s.canRetryMail&&<button id="retry-delivery" type="button" className="btn secondary">Check again</button>}</>:
            <button type="submit" className="btn primary">{join?s.signupOtp?'Send verification code':'Create account':'Sign in'}<ArrowRight size={18}/></button>}
        </form>
        {!join&&s.googleEnabled&&<a className="btn secondary" href="/auth/google">Sign in with Google</a>}
        <p className="auth-switch">{join?'Already registered?':'New to SmartHire?'} <button type="button" className="text-button" data-action="auth-toggle">{join?'Sign in':'Create an account'}</button></p>
        {!join&&s.demoEnabled&&<section className="sample-picker"><h3>Explore with sample data</h3><div>
          {['Applicant','Recruiter','Administrator'].map(role=><a className="btn secondary" key={role}
            href={'/demo?role='+(role==='Administrator'?'admin':role.toLowerCase())}>{role} demo</a>)}
        </div></section>}
        {!join&&s.sourceAvailable&&<a className="text-button" href="/downloads/SmartHire.zip">Download application source</a>}
      </div>
      <footer><span><LockKeyhole size={13}/> Secure access</span><button type="button" data-tool="legal" className="text-button">Privacy &amp; terms</button></footer>
    </section>
    <Illustration/>
  </main>
}
