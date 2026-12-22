import {Icon,Brand,Preferences} from './Access'
import {Dashboards} from './Dashboards'
import {JobBoard} from './JobBoard'
import type {WorkspaceState, NavItem} from './contracts'

const titles={admin:'Administrator',applicant:'Applicant',recruiter:'Recruiter'}
export function Workspace(s: WorkspaceState){
  const {role,group,page,primary,demo,user}=s
  const roleName=titles[role]
  const name=demo?roleName+' demo':user?.name||roleName
  const initials=name.split(/\s+/).map(x=>x.charAt(0)).slice(0,2).join('').toUpperCase()
  const applicant=role==='applicant'
  const links=(items:NavItem[])=>items.map(([id,label,icon])=>
    <a key={id} href={'#'+id} className={'nav-link'+(id===group?' active':'')} aria-current={id===group?'page':undefined}>
      <Icon name={icon}/><span>{label}</span>{id==='candidates'&&s.reviewCount>0&&<span className="nav-count">{s.reviewCount}</span>}
    </a>)
  return <>
    <aside className="sidebar">
      <Brand href={'#'+s.home[0]}/>
      <p className="nav-label">{roleName} workspace</p>
      <nav className="nav-group" aria-label="Workspace">
        {applicant&&links([s.home])}{links(primary)}{links(s.secondary)}
      </nav>
      <div className="side-footer">
        {applicant&&links([['settings','Settings','gear']])}
        <button type="button" className="role-button" data-action="account">
          <span className="role-icon"><Icon name={applicant?'mortarboard':'briefcase'}/></span>
          <span><strong>{name}</strong><small>{demo?'Sample workspace':roleName+' account'}</small></span>
          <Icon name="chevron-expand"/>
        </button>
      </div>
    </aside>
    <div className="shell">
      <header className="topbar">
        <button type="button" className="icon-button sh-menu" data-tool="navigation" aria-label="All workspace pages"><Icon name="list"/></button>
        {applicant&&<a className="icon-button home-link" href="#home" aria-label="Home" aria-current={page==='home'?'page':undefined}><Icon name="house-door"/></a>}
        <div className="breadcrumb"><span>{roleName} workspace</span><Icon name="chevron-right"/><strong>{s.title}</strong></div>
        <div className="top-actions">
          {!demo&&<a className="key-access" href="#api-key" aria-current={page==='api-key'?'page':undefined}><Icon name="key"/> API Key <span data-key-state=""/></a>}
          <Preferences urdu={s.urdu}/>
          <button className="quick-search" type="button" data-action="search" aria-label="Quick search"><Icon name="search"/><span>Quick search</span><kbd>Ctrl K</kbd></button>
          <button className="icon-button" type="button" data-action="activity" aria-label="Recent activity"><Icon name="bell"/>{s.alerts&&<b className="dot"/>}</button>
          <button className="top-role" type="button" data-action="account" aria-label="Account menu"><span className="avatar purple">{initials}</span></button>
        </div>
      </header>
      <nav className="mobile-nav main-links" aria-label="Workspace">{links(primary)}</nav>
      <main id="main" tabIndex={-1} className="main">
        {demo&&<div className="sample-banner">
          <span className="sample-caption"><Icon name="play-circle"/> <strong>{roleName} demo</strong> · Sample data</span>
          <button type="button" className="text-button" data-action="exit-demo">Exit demo <Icon name="box-arrow-right"/></button>
        </div>}
        {s.blind&&<div className="sample-banner">Blind screening is on. Identifying details are hidden. <a href="#settings">Settings</a></div>}
        {s.sections&&<nav className="context-nav" aria-label="Related pages">
          {s.sections.map(([id,label])=><a href={'#'+id} key={id} aria-current={page===id?'page':undefined}>{label}</a>)}
        </nav>}
        {s.board?<Dashboards state={s} board={s.board}/>:s.openings?<JobBoard data={s.openings} page={page} applicant={applicant}/>:
          <div className="feature-content" dangerouslySetInnerHTML={{__html:s.content}}/>}
      </main>
    </div>
  </>
}
