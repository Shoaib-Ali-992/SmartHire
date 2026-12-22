'use client'
import {useEffect,useState,type ReactNode} from 'react'
import {flushSync} from 'react-dom'
import {requestApi} from '../components/contracts'
import {Workspace} from '../components/Workspace'
import {Access,Brand} from '../components/Access'

export default function Home(){
  const [screen,setScreen]=useState<ReactNode>(null)
  useEffect(()=>{
    let disposed=false
    let generation=0
    const change=(content:ReactNode)=>{
      if(!disposed)flushSync(()=>setScreen(<div key={++generation} className="view-root">{content}</div>))
    }
    import('../generated/controllers').then(({start})=>{
      if(disposed)return
      start({
        auth:state=>change(<Access {...state}/>),
        workspace:state=>change(<Workspace {...state}/>),
        content:html=>change(<div dangerouslySetInnerHTML={{__html:html}}/>)
      },requestApi)
    }).catch(()=>change(<main className="startup-error"><h1>Unable to open SmartHire</h1>
      <a className="btn primary" href="/">Reload</a></main>))
    return ()=>{disposed=true}
  },[])
  return <div id="app">{screen??<div role="status" className="boot"><Brand/>Opening workspace…</div>}</div>
}
