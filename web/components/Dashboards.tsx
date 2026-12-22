import {Icon} from './Access'
import type {Application,Job,WorkspaceState} from './contracts'

type SlotProps={html:string}
function FragmentSlot({html}:SlotProps){return html?<div style={{display:'contents'}} dangerouslySetInnerHTML={{__html:html}}/>:null}
function Tile({name,tone='purple'}:{name:string;tone?:string}){
  return <span className={'square-icon tone-'+tone}><Icon name={name}/></span>
}
type Meeting={stage:string;start_at:string}
type NextMeeting={candidate:Application;meeting:Meeting}
export type Board={
  applications:Application[];jobs:Job[];saved:string[]; meetings:Record<string,Meeting>
  schedule:NextMeeting[];today:string;starter:string;apiOnly:boolean
  spotlight:string;completed:number|null
  chartPeriod:number;activity:string;roles:string;skills:string;recent:string
}
function Day({value,clock=false}:{value:string;clock?:boolean}){
  const d=new Date(value)
  return <time dateTime={value}>{d.toLocaleString(undefined,{month:'short',day:'numeric',year:'numeric',
    timeZone:value.length===10?'UTC':undefined,...(clock?{hour:'numeric',minute:'2-digit'}:{})})}</time>
}
const destination=(c:Application)=>'#application/'+encodeURIComponent(c.id)
const status=(c:Application)=><span className={'status '+c.status.toLowerCase().replaceAll(' ','-')}>{c.status}</span>
const title=(c:Application,jobs:Job[])=>c.jobTitle||jobs.find(j=>j.id===c.jobId)?.title||'Application'
function Link({to,label}:{to:string;label:string}){
  return <a className="text-button" href={'#'+to}>{label}<Icon name="arrow-right"/></a>
}

function Submissions({applications,jobs,meetings}:Board){
  return <>
    <div className="page-heading"><div><h1>My applications</h1><p>Review your progress and prepare for each role.</p></div>
      <a href="#browse" className="btn primary">Browse jobs <Icon name="arrow-right"/></a></div>
    {applications.length===0?<section className="panel applicant-empty">
      <Tile name="file-earmark-plus"/><h2>Your applications will appear here</h2>
      <p>Choose an open role and submit your resume to get started.</p>
      <a href="#browse" className="btn primary">Find a role <Icon name="arrow-right"/></a></section>:
      <div className="application-list">{applications.map(c=>{
        const job=jobs.find(j=>j.id===c.jobId)
        const fileState=c.processing==='Ready'?'Received':c.processing==='Needs attention'?'Check file':'Processing'
        return <article className="application-card panel" key={c.id}>
          <div className="application-card-role"><Tile name={job?.icon||'briefcase'} tone={job?.tone}/>
            <div><h2><a href={destination(c)}>{title(c,jobs)}</a></h2><p>{job?.team&&job.team+' · '}Applied <Day value={c.applied}/></p></div></div>
          <div className="application-card-status">
            {meetings[c.id]&&<a className="text-button" href={destination(c)+'/details'}>{meetings[c.id].stage}</a>}
            {status(c)}<span>{c.score==null?fileState:c.score+'% role match'}</span>
          </div>
          <a className="btn secondary" href={destination(c)}>{c.score==null?'View application':'View resume review'} <Icon name="arrow-right"/></a>
        </article>})}</div>}
  </>
}

function Applicant({d,first}:{d:Board;first:string}){
  const {applications,completed,starter,schedule}=d
  const jobs=d.jobs.filter(j=>j.open)
  const applied=new Set(applications.map(c=>c.jobId))
  const available=jobs.filter(j=>!applied.has(j.id)).sort((a,b)=>
    (a.deadline||'9999').localeCompare(b.deadline||'9999')||Date.parse(b.created)-Date.parse(a.created))
  const next=schedule[0]
  const stats:[string,number,string,string,string][]=[
    ['Open roles',jobs.length,'briefcase','purple','#browse'],
    ['Saved jobs',jobs.filter(j=>d.saved.includes(j.id)).length,'bookmark','orange','#saved'],
    ['My applications',applications.length,'file-earmark-text','blue','#applications'],
    ['Upcoming interviews',schedule.length,'calendar3','mint',next?destination(next.candidate)+'/details':'#applications']
  ]
  return <div className="home-dashboard">
    <header className="home-heading"><h1><span>{first?'Welcome,':'My dashboard'}</span> <bdi translate="no">{first}</bdi></h1>
      <div><Icon name="calendar3"/> <Day value={d.today}/></div></header>
    <FragmentSlot html={starter}/>
    <div className="home-columns">
      <FragmentSlot html={d.spotlight}/>
      <section className="panel home-next">{next?<><span className="home-label"><Icon name="calendar3"/> Next interview</span>
        <h2 dir="auto" translate="no">{title(next.candidate,d.jobs)}</h2><p><Day value={next.meeting.start_at} clock/></p>
        <a className="text-button" href={destination(next.candidate)+'/details'}>View interview <Icon name="arrow-right"/></a></>:
        <><span className="home-label"><Icon name="mic"/> Interview practice</span><h2>Practice your answers</h2>
          <p>Rehearse a role-specific question and get feedback on your answer.</p><Link label="Start practice" to="mock"/></>}</section>
    </div>
    <nav className="home-stats" aria-label="Job search summary">{stats.map(([label,n,glyph,tone,href])=>
      <a key={label} className="panel" href={href}><Tile name={glyph} tone={tone}/><div><strong>{n}</strong><span>{label}</span></div><Icon name="chevron-right"/></a>)}</nav>
    <div className="home-columns home-lower">
      <div>
        <section className="panel home-list"><header><h2>Recent applications</h2><Link label="View all" to="applications"/></header>
          {!applications.length&&<p>Track each application here after you apply.</p>}
          {applications.slice(0,4).map(c=><a key={c.id} className="home-row" href={destination(c)}><Tile name="briefcase"/>
            <div><strong dir="auto" translate="no">{title(c,d.jobs)}</strong><small>Applied <Day value={c.applied}/></small></div>
            {status(c)}<Icon name="chevron-right"/></a>)}
        </section>
        <section className="panel home-list"><header><h2>Open roles</h2><Link label="Browse jobs" to="browse"/></header>
          {!available.length&&<p>{jobs.length?'You’ve applied to all current openings.':'There are no open roles today.'}</p>}
          {available.slice(0,3).map(j=><button className="home-row" key={j.id} data-action="apply" data-id={j.id}>
            <Tile name={j.icon||'briefcase'} tone={j.tone}/><div><strong dir="auto" translate="no">{j.title}</strong>
              <small>{j.team} · {j.mode}</small></div>{j.deadline&&<small>Closes <Day value={j.deadline}/> UTC</small>}
            <Icon name="arrow-up-right"/></button>)}
        </section>
      </div>
      <section className="panel home-list home-tools"><header><h2>Career tools</h2></header>
        {completed!==null&&Number.isFinite(completed)&&<a href="#resume" data-action="home-review" data-id="plan" className="home-progress">
          <strong>Action plan</strong><span dir="ltr">{completed} / 6</span><progress aria-label="Steps completed" value={completed} max={6}/></a>}
        {[['builder','Resume builder','pencil-square','blue'],['mock','Mock interview','mic','purple'],['career','Career plan','stars','mint']].map(([id,label,glyph,tone])=>
          <a className="home-row" href={'#'+id} key={id}><Tile name={glyph} tone={tone}/><strong>{label}</strong><Icon name="chevron-right"/></a>)}
      </section>
    </div>
  </div>
}

function Recruiter({d,s}:{d:Board;s:WorkspaceState}){
  const pending=s.reviewCount
  const open=d.jobs.filter(j=>j.open).length
  const next=d.schedule[0]
  const scored=d.applications.filter(c=>c.score!=null)
  const ready=d.applications.filter(c=>c.processing==='Ready'&&c.status==='In review'&&c.canDownload).length
  const stats:[string,string|number,string,string,string][]=[
    ['Open roles',open,'briefcase','purple','Across the workspace'],
    ['Applications',d.applications.length,'people','blue',pending+' awaiting review'],
    d.apiOnly?['Ready for review',ready,'file-earmark-text','orange','Readable files awaiting review']:
      ['Average match',scored.length?Math.round(scored.reduce((n,c)=>n+(c.score??0),0)/scored.length)+'%':'—','stars','orange',scored.length+' applications scored'],
    ['Shortlisted',d.applications.filter(c=>c.status==='Shortlisted').length,'person-check','mint','Ready for interview prep']
  ]
  const initial=!s.demo&&!d.applications.length
  return <>
    <div className="page-heading"><div><h1>Hiring overview</h1><p>Track open roles, review candidates, and prepare for interviews.</p></div>
      <button className="btn primary" data-action="new-job"><Icon name="plus-lg"/> Post a job</button></div>
    <FragmentSlot html={d.starter}/>
    <section className="hero"><div className="hero-copy">
      <span className="hero-label"><Icon name="briefcase"/> {initial?'Hiring workspace':'Application review'}</span>
      <h2>{initial?open?'Waiting for applications':'Start hiring':pending?pending+(pending===1?' application to review':' applications to review'):'You’re all caught up'}</h2>
      <p>{initial?open?'Your open roles are listed. New applications will appear here for review.':'Add the role, skills and closing date so applicants know what to expect.':'Check the resume evidence and decide who moves to the next stage.'}</p>
      <div className="hero-actions">{initial?<a className="btn" href="#jobs">Manage job postings</a>:
        <a className="btn" href="#candidates" data-action={pending?'review-queue':'pipeline-filter'}>{pending?'Review candidates':'View all candidates'} <Icon name="arrow-right"/></a>}</div>
    </div><div className="hero-art" aria-hidden><div className="orbit"/><div className="orbit two"/><div className="orbit three"/>
      <div className="hero-tile"><Icon name="file-earmark-person"/><span className="tile-line"/><span className="tile-line short"/></div>
      <i className="bi bi-stars hero-spark"/><i className="bi bi-check-lg hero-check"/></div></section>
    {next&&<section className="panel provider-link upcoming"><div><h2>Next interview</h2><p>{next.candidate.name} · <Day value={next.meeting.start_at} clock/></p></div>
      <button className="btn secondary" data-tool="workflow" data-key={next.candidate.id}>View interview</button></section>}
    <div className="metrics">{stats.map(([label,value,glyph,tone,note])=><section key={label} className="metric">
      <div className="metric-top"><Tile name={glyph} tone={tone}/><span>{label}</span></div>
      <div className="metric-value">{value}</div><p className="metric-note">{note}</p></section>)}</div>
    <FragmentSlot html={d.activity}/>
    <div className="chart-grid"><section className="panel"><div className="panel-head"><div><h2>Application activity</h2><p>New applications across all roles (UTC)</p></div>
      <select id="chart-period" aria-label="Application activity date range" defaultValue={String(d.chartPeriod)}>
        <option value="28">Last 4 weeks</option><option value="14">Last 2 weeks</option><option value="7">Last 7 days</option></select></div>
      <div className="chart-body"><canvas id="activity-chart" role="img" aria-label="Application activity"/></div>
      <details className="activity-data"><summary><span>View date breakdown</span> · <strong/> <span>total</span></summary>
        <table><thead><tr><th scope="col">Dates (UTC)</th><th scope="col">Count</th><th scope="col">Candidates</th></tr></thead><tbody/></table></details>
    </section>
      <section className="panel"><div className="panel-head"><div><h2>Top candidate skills</h2><p>Most common skills in reviewed files</p></div></div><FragmentSlot html={d.skills}/></section>
    </div>
    <div className="row dashboard-secondary">
      <div className="col-lg-8"><section className="panel table-panel"><div className="panel-head"><div><h2>Recent candidates</h2><p>Latest applications across your job postings</p></div>
        <Link label="View all candidates" to="candidates"/></div><FragmentSlot html={d.recent}/></section></div>
      <div className="col-lg-4"><section className="panel"><div className="panel-head"><div><h2>Applications per role</h2><p>Select a role to review its applications.</p></div></div>
        <FragmentSlot html={d.roles}/></section></div>
    </div>
  </>
}

export function Dashboards({state:s,board:d}:{state:WorkspaceState;board:Board}){
  if(s.page==='applications')return <Submissions {...d}/>
  if(s.role==='applicant')return <Applicant d={d} first={s.demo?'':s.user?.name.trim().split(/\s+/)[0]||''}/>
  return <Recruiter d={d} s={s}/>
}
