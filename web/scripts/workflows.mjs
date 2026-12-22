// The feature controllers share private state, including the active resume and form drafts.
// Link inside one closure so no account information or event handlers escape to window.
import {readFile, writeFile, mkdir} from 'node:fs/promises';
import {transform} from 'esbuild';

const order = ['data','applicant','interviewer','suite','feedback','integrations','coach',
  'model-catalog','personal-ai','review-chat','release','workspace-ai','dashboard','studio','onboarding','app'];
const parts = await Promise.all(order.map(async name=>await readFile('workflows/'+name+'.ts','utf8')));
const signature="export function start(views: Views,apiRequest: typeof requestApi): void";
const result=await transform(signature+'{\n'+parts.join('\n;\n')+'\n}',{
  loader:'ts',target:'es2022',format:'esm',sourcefile:'workflows.ts'
});
await mkdir('generated',{recursive:true});
await writeFile('generated/controllers.js',result.code);
await writeFile('generated/controllers.d.ts',
  'import {Views,requestApi} from "../components/contracts";\n'+signature+';\n');
