import {Icon} from './Access'
import type {Openings} from './contracts'

function date(value:string){
  return new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date(value))
}
export function JobBoard({data:d,page,applicant}:{data:Openings;page:string;applicant:boolean}){
  const savedPage=page==='saved'
  const jobs=d.jobs.filter(j=>applicant?j.open&&(!savedPage||d.saved.includes(j.id)):!!j.archived===d.archived)
  return <>
    <div className="page-heading">
      <div><h1>{savedPage?'Saved jobs':applicant?'Browse jobs':'Job postings'}</h1>
        <p>{savedPage?'Open roles you bookmarked for later.':applicant?'Find a role that fits your skills and save it for later.':'Create, close, and manage active or archived postings.'}</p>
      </div>
      {!applicant&&<button className="btn primary" data-action="new-job"><Icon name="plus-lg"/> Post a job</button>}
      {savedPage&&<a href="#browse" className="text-button">Browse jobs</a>}
    </div>
    {!applicant?<div className="role-tabs job-tabs" role="group" aria-label="Job list">
      <button data-action="job-view" data-id="current" aria-pressed={!d.archived}>Current postings</button>
      <button data-action="job-view" data-id="archived" aria-pressed={d.archived}>Archived</button>
    </div>:!savedPage&&<div className="apply-banner applicant-banner"><span className="square-icon tone-purple"><Icon name="file-earmark-person"/></span>
      <div><h2>Get a private resume review</h2><p>Identify evidence gaps and practice interview questions before you apply.</p></div>
      <a className="btn primary" href="#resume"><Icon name="stars"/>{d.reviewed?'View my review':'Review my resume'}</a>
    </div>}
    {d.query&&<div dangerouslySetInnerHTML={{__html:d.query}}/>}
    {!jobs.length&&<div className="panel board-empty"><Icon name="briefcase"/><h2>{savedPage?'No saved openings':d.archived?'No archived postings':'No job postings'}</h2>
      <p>{savedPage?'Use Save on a job to keep it here.':applicant?'Check back for open roles.':'Post a job to start accepting applications.'}</p></div>}
    <div className="jobs-grid">{jobs.map(j=>{
      const status=j.archived?'Archived':j.open?'Open':'Closed'
      const applications=d.submissions.filter(c=>c.jobId===j.id)
      const current=applications.find(c=>c.mine)
      const co=d.companies[j.id], saved=d.saved.includes(j.id)
      return <article key={j.id} className="job-card" data-opening={j.id}>
        <div className="job-top"><span className={'square-icon tone-'+j.tone}><Icon name={j.icon||'briefcase'}/></span>
          <span className={'status '+status.toLowerCase()}>{status}</span></div>
        <div><h2>{j.title}</h2><p>{j.team} · {j.type} · {j.mode}</p></div>
        <div className="job-dates"><span><Icon name="calendar3"/> Posted {date(j.created)}</span>
          {j.deadline&&<span><Icon name="clock"/> Closes {date(j.deadline)} UTC</span>}</div>
        <p className="job-description" dir="auto">{j.description}</p>
        <div className="tags">{j.skills.map(k=><span className="tag" key={k}>{k}</span>)}</div>
        {applicant?<div className="sh-company">
          {co&&<button className="text-button" data-tool="company" data-key={j.id}>{co.logo&&<img alt="" src={co.logo}/>}{co.company} {co.approved&&<Icon name="patch-check-fill"/>}</button>}
          <button className="text-button" data-tool="save-job" data-key={j.id}><Icon name={saved?'bookmark-fill':'bookmark'}/>{saved?'Saved':'Save'}</button>
          <button className="text-button" data-tool="report-job" data-key={j.id}><Icon name="flag"/>Report</button>
        </div>:d.blocked.includes(j.id)&&<strong>Hidden by administrator</strong>}
        <div className="job-bottom">
          {applicant?<><span>{j.experience?j.experience+'+ years experience':'Entry level'}</span>
            {current?<button className="btn secondary" data-action="candidate" data-id={current.id}>View application</button>:
              <button className="btn primary" data-action="apply" data-id={j.id}>{d.hasFile?'Apply now':'Upload resume'}</button>}</>:
            <><button className="text-button" data-action="job-candidates" data-id={j.id}>{applications.length} {applications.length===1?'application':'applications'}<Icon name="arrow-right"/></button>
              <button className="btn secondary" data-action={j.archived?'restore-job':'edit-job'} data-id={j.id}>{j.archived?'Restore posting':'Manage'}</button></>}
        </div>
      </article>
    })}</div>
  </>
}
