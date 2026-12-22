import type {Metadata} from 'next'
import type {ReactNode} from 'react'
export const metadata:Metadata={
  title:'SmartHire', description:'Review resumes, find jobs and prepare for interviews.',
  icons:{icon:'/static/assets/favicon.png'}
}
const styles=['assets/icons','assets/bootstrap-grid.min','styles','applicant','suite','integrations','feedback','workspace','studio','product']
export default function Layout({children}:{children:ReactNode}) {
  return <html lang="en"><head>
    {styles.map(s=><link rel="stylesheet" href={'/static/'+s+'.css?v=2.0'} key={s}/>)}
  </head><body>
    <a className="skip-link" href="#main">Skip to content</a>
    {children}
    <dialog id="dialog" aria-labelledby="dialog-title"><div id="dialog-body"/></dialog>
    <div id="toast" role="status" aria-live="polite"/>
  </body></html>
}
