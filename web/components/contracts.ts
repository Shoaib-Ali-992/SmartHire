import type {Board} from './Dashboards'
export type Role = 'applicant' | 'recruiter' | 'admin'
export type User = { role:Role; name:string; email:string; verified:boolean }
export type Session = {
  csrf:string; user:User|null; signupOtp:boolean; recruiterSignup:boolean; demoEnabled:boolean
  recoveryEnabled:boolean; googleEnabled:boolean; sourceAvailable:boolean; canRetryMail:boolean
}
export type Job = {
  id:string; title:string; type:string; mode:string; team:string; description:string
  skills:string[]; experience:number; created:string; deadline?:string; open:boolean
  archived?:string|null; tone:string; icon:string
}
export type Application = {
  id:string; jobId:string; mine:boolean; jobTitle:string; applied:string; updated:string
  status:string; processing:string; canDownload:boolean; score:number|null; name:string; evidenceReviewed?:boolean
}
export type Openings = {
  jobs:Job[]; submissions:Application[]; saved:string[]; blocked:string[]
  companies:Record<string,{company:string;logo?:string;approved:boolean}>
  hasFile:boolean; reviewed:boolean; query:string; archived:boolean
}
export type NavItem = [id:string,label:string,icon:string]
export type WorkspaceState = {
  page:string; title:string; group:string; primary:NavItem[]; secondary:NavItem[]
  sections?:[string,string][]; reviewCount:number; role:Role; demo:boolean; user:User|null
  urdu:boolean; alerts:boolean; blind:boolean; home:NavItem; openings:Openings|null; board:Board|null; content:string
}
export type AuthState = {
  signUp:boolean;session:Session;urdu:boolean;error:string;promoCode:string;steps:string
}
export type Views = {
  auth:(props:AuthState)=>void;workspace:(props:WorkspaceState)=>void;content:(html:string)=>void
}
export type ApiOptions=Omit<RequestInit,'body'> & {body?:FormData|Blob|object}
export class ApiError extends Error {
  constructor(public code:number,message:string){super(message)}
}
export async function requestApi<T>(path:string, options:ApiOptions, session:Session, logout:()=>void):Promise<T>{
  const {body,...init}=options
  const headers=new Headers(init.headers)
  if(path!=='/session')headers.set('X-CSRF-Token',session.csrf)
  const encode=!!body && !(body instanceof FormData || body instanceof Blob)
  if(encode)headers.set('Content-Type','application/json')
  const response=await fetch('/api'+path,{...init,credentials:'same-origin',cache:'no-store',headers,
    body:encode?JSON.stringify(body):body as BodyInit|undefined})
  const data=await response.json().catch(()=>null)
  if(!response.ok || !data){
    if(response.status===401 && session.user)logout()
    throw new ApiError(response.status,data?.error || 'The request could not be completed. Please try again.')
  }
  return data as T
}
