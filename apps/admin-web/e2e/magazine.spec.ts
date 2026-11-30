import {test,expect,type Page} from '@playwright/test';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';

// Real login; synthetic responses test the browser contract. The backend suite
// independently proves actual approved PostgreSQL bundle/HTML generation.
const id='00000000-0000-4000-8000-000000000101';
const decision='00000000-0000-4000-8000-000000000102';
const fingerprint='a'.repeat(64), snapshotHash='b'.repeat(64);
const issue={id,number:701,week_start:'2026-12-10',week_end:'2026-12-16',grid_day:'2026-12-11',version:3,picks_title:"BUGY'S PICKS",picks_byline:'Curator',picks_intro:'',status:'DRAFT',entries:[]};
const events=Array.from({length:7},(_,i)=>({occurrence_id:`event-${i+1}`,rank:i+1,title:`Magazine event ${i+1}`,why_go:'Synthetic recommendation',editorial_date:'2026-12-11',venue:{name:'Venue'},curator_playing:i===0,paid_feature:i===1}));
const doc={schema:'mukyakazze.magazine.snapshot/1',purpose:'INTERNAL_EDITORIAL_PREVIEW',issue,approval:{fingerprint,decision_id:decision},cover:{name:'Synthetic cover'},picks:{title:"BUGY'S PICKS",byline:'Curator',intro:'Editorial introduction',occurrence_ids:events.map(e=>e.occurrence_id)},events,night_grid:{day:issue.grid_day,placements:[{}]},feature:{title:'Feature'},coming_up:[{}],media:[{},{}]};
const snapshot={sha256:snapshotHash,snapshot:doc};
const payloads={html:Buffer.from('<!doctype html><title>Internal preview</title>'),bundle:Buffer.from('synthetic binary download fixture')};
const digest=(data:Buffer)=>createHash('sha256').update(data).digest('hex');
const renderId='00000000-0000-4000-8000-000000000103';
const renderFiles={
 'magazine.pdf':{mime:'application/pdf',bytes:Buffer.from('%PDF-synthetic browser fixture')},
 'page-01.png':{mime:'image/png',bytes:Buffer.from('synthetic PNG browser fixture')},
 'caption.txt':{mime:'text/plain',bytes:Buffer.from('Internal preview synthetic caption')},
};
type Mode='ok'|'bad-hash'|'stale';
async function setup(page:Page){
 let state='DRAFT', mode:Mode='ok', requests=0;
 let jobState:'QUEUED'|'RUNNING'|'SUCCEEDED'|null=null;
 let custodyState:'AVAILABLE'|'WITHDRAWN'|'DELETE_PENDING'='AVAILABLE',held=false,lifecycleRevision=1;
 const custody=()=>({job_id:renderId,version_id:'00000000-0000-4000-8000-000000000104',issue_version:3,state:custodyState,
  expires_at:'2026-12-11T08:00:00Z',expired:true,held,revision:lifecycleRevision,bytes:1234,count:7,
  delete_blockers:custodyState==='AVAILABLE'?['Withdraw downloads first.']:held?['An active retention hold protects these files.']:[]});
 const job=()=>({id:renderId,issue_version:3,decision_id:decision,fingerprint,snapshot_sha256:snapshotHash,
  state:jobState,created_at:'2026-12-10T08:00:00Z',failure_message:'',page_count:jobState==='SUCCEEDED'?5:null,
  artifacts:jobState==='SUCCEEDED'?Object.entries(renderFiles).map(([name,file])=>({name,mime:file.mime,size:file.bytes.length,sha256:digest(file.bytes)})):[]});
 // Finish real authentication before installing any synthetic issue routes.
 const email=process.env.E2E_MAGAZINE_EMAIL||process.env.E2E_EMAIL,password=process.env.E2E_PASSWORD;if(!email||!password)throw Error('Set isolated E2E credentials');
 await page.goto('/');await page.getByLabel('Email address').fill(email);await page.getByLabel('Password').fill(password);
 const login=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/v1/admin/auth/login/'&&r.request().method()==='POST');
 await page.getByRole('button',{name:'Sign in'}).click();
 expect((await login).status(),'Real staff login HTTP status').toBe(200);
 await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
 await page.route('**/api/v1/admin/artifact-custody/usage/',route=>route.fulfill({json:{stored_bytes:1234,free_bytes:10000,limit_bytes:10000,orphan_count:0,missing_count:0}}));
 await page.route('**/api/v1/admin/issues/**',async route=>{
  const path=new URL(route.request().url()).pathname;
  if(path.endsWith('/artifact-custody/'))return route.fulfill({json:{count:1,next:null,previous:null,results:[custody()]}});
  if(path.endsWith(`/render-jobs/${renderId}/custody/`)){
   expect(route.request().method()).toBe('POST');expect(route.request().headers()['x-csrftoken']).toBeTruthy();
   const body=route.request().postDataJSON();expect(body).toMatchObject({revision:lifecycleRevision,confirmed:true,
    reason:'Synthetic policy review',request_id:expect.stringMatching(/^[0-9a-f-]{36}$/)});
   if(body.operation==='hold')held=true;
   if(body.operation==='release')held=false;
   if(body.operation==='withdraw')custodyState='WITHDRAWN';
   if(body.operation==='schedule_delete')custodyState='DELETE_PENDING';
   lifecycleRevision++;return route.fulfill({json:custody()});
  }
  if(path.endsWith('/render-jobs/')){
   if(route.request().method()==='POST'){
    expect(route.request().headers()['x-csrftoken']).toBeTruthy();
    expect(route.request().postDataJSON()).toMatchObject({expected_version:3,fingerprint,decision_id:decision,request_id:expect.stringMatching(/^[0-9a-f-]{36}$/)});
    jobState='QUEUED';return route.fulfill({status:202,json:job()});
   }
   return route.fulfill({json:{count:jobState?1:0,next:null,previous:null,results:jobState?[job()]:[]}});
  }
  if(path.includes(`/render-jobs/${renderId}/artifacts/`)){
   const name=path.split('/').at(-2) as keyof typeof renderFiles;
   const file=renderFiles[name];expect(file).toBeTruthy();
   if(mode==='stale')return route.fulfill({status:409,json:{message:'Stale approval'}});
   return route.fulfill({body:mode==='bad-hash'?Buffer.alloc(file.bytes.length):file.bytes,contentType:file.mime,
    headers:{'X-Snapshot-SHA256':snapshotHash,'X-Artifact-SHA256':digest(file.bytes)}});
  }
  if(path.endsWith('/compile/')){
   requests++;
   expect(route.request().method()).toBe('POST');expect(route.request().headers()['x-csrftoken']).toBeTruthy();
   const body=route.request().postDataJSON();expect(body).toMatchObject({expected_version:3,fingerprint,decision_id:decision});
   if(mode==='stale')return route.fulfill({status:409,json:{message:'Stale approval'}});
   if(body.format==='snapshot')return route.fulfill({json:snapshot});
   if(body.format!=='html'&&body.format!=='bundle')throw Error('Unexpected format');
   const format=body.format as 'html'|'bundle',data=payloads[format];
   return route.fulfill({body:data,contentType:format==='html'?'text/html; charset=utf-8':'application/zip',headers:{'X-Snapshot-SHA256':snapshotHash,[format==='html'?'X-HTML-SHA256':'X-Bundle-SHA256']:mode==='bad-hash'?'0'.repeat(64):digest(data)}});
  }
  if(path.endsWith('/review/'))return route.fulfill({json:{version:3,state,ready:state==='APPROVED',fingerprint,decision_id:state==='APPROVED'?decision:null}});
  if(path.endsWith('/issues/'))return route.fulfill({json:{count:1,next:null,previous:null,results:[issue]}});
  if(path.endsWith('/candidates/'))return route.fulfill({json:{count:0,next:null,previous:null,results:[]}});
  if(path.endsWith('/'+id+'/'))return route.fulfill({json:issue});
  return route.fulfill({status:404,json:{message:'Unknown fixture path'}});
 });
 await page.getByRole('navigation',{name:'Admin navigation'}).getByRole('button',{name:'Weekly issues & picks',exact:true}).click();
 await page.getByRole('button',{name:'Open issue',exact:true}).click();
 await page.getByRole('navigation',{name:'Issue sections'}).getByRole('button',{name:'Magazine',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Magazine preview & exports'})).toBeVisible();
 return {approve:()=>{state='APPROVED';},mode:(m:Mode)=>{mode=m;},requests:()=>requests,
  render:(state:'RUNNING'|'SUCCEEDED')=>{jobState=state;}};
}
async function compile(page:Page){
 await page.getByRole('button',{name:'Check current approval'}).click();
 await page.getByRole('button',{name:'Compile approved preview'}).click();
 await expect(page.getByRole('heading',{name:'Compiled edition 701'})).toBeVisible();
}

test('magazine workspace gates compilation and verifies HTML and bundle downloads',async({page})=>{
 const fixture=await setup(page);
 await page.getByRole('button',{name:'Check current approval'}).click();
 await expect(page.getByText('DRAFT · Revision 3')).toBeVisible();
 await expect(page.getByRole('button',{name:'Compile approved preview'})).toBeDisabled();expect(fixture.requests()).toBe(0);
 fixture.approve();await compile(page);
 await expect(page.getByText('1. Magazine event 1')).toBeVisible();
 await expect(page.getByText('Curator involved.')).toBeVisible();await expect(page.getByText('Paid feature.',{exact:true})).toBeVisible();
 for(const format of ['html','bundle'] as const){
  const pending=page.waitForEvent('download');
  await page.getByRole('button',{name:format==='html'?'Download HTML preview':'Download verified ZIP bundle'}).click();
  const download=await pending;
  expect(download.suggestedFilename()).toBe(`mukyakazze-701-v3-internal.${format==='html'?'html':'zip'}`);
  expect(await readFile((await download.path())!)).toEqual(payloads[format]);
 }
 await expect(page.getByRole('heading',{name:'Bundle integrity receipt'})).toBeVisible();
 const pending=page.waitForEvent('download');await page.getByRole('button',{name:'Download integrity receipt'}).click();
 const receipt=await pending;expect(JSON.parse(await readFile((await receipt.path())!,'utf8'))).toMatchObject({sha256:digest(payloads.bundle),snapshot_sha256:snapshotHash,purpose:'INTERNAL_EDITORIAL_PREVIEW'});
});

test('magazine workspace refuses corrupt bytes and stale approval',async({page})=>{
 const fixture=await setup(page);fixture.approve();await compile(page);
 let downloads=0;page.on('download',()=>downloads++);
 fixture.mode('bad-hash');await page.getByRole('button',{name:'Download verified ZIP bundle'}).click();
 await expect(page.getByRole('alert')).toContainText('integrity check failed');
 await expect(page.getByRole('button',{name:'Compile approved preview'})).toBeDisabled();
 expect(downloads).toBe(0);
 fixture.mode('ok');await compile(page);
 fixture.mode('stale');await page.getByRole('button',{name:'Download HTML preview'}).click();
 await expect(page.getByRole('alert')).toContainText('Refresh approval');
 await expect(page.getByRole('button',{name:'Compile approved preview'})).toBeDisabled();expect(downloads).toBe(0);
});

test('render request polls through completion and verifies private PDF, PNG and caption',async({page})=>{
 const fixture=await setup(page);
 const jobs=page.getByRole('region',{name:'Rendering jobs'});
 const request=jobs.getByRole('button',{name:'Request PDF, PNG and caption'});
 await expect(request).toBeDisabled();
 fixture.approve();await page.getByRole('button',{name:'Check current approval'}).click();
 await request.click();
 await expect(jobs.getByText('Queued',{exact:true})).toBeVisible();
 fixture.render('RUNNING');
 await expect(jobs.getByText('Rendering',{exact:true})).toBeVisible({timeout:9000});
 fixture.render('SUCCEEDED');
 await expect(jobs.getByText('Ready',{exact:true})).toBeVisible({timeout:9000});
 for(const [name,file] of Object.entries(renderFiles)){
  const pending=page.waitForEvent('download');
  await jobs.getByRole('button',{name:`Download ${name}`,exact:true}).click();
  const download=await pending;
  expect(download.suggestedFilename()).toBe(name);
  expect(await readFile((await download.path())!)).toEqual(file.bytes);
 }
 let unexpected=0;page.on('download',()=>unexpected++);
 fixture.mode('bad-hash');await jobs.getByRole('button',{name:'Download magazine.pdf'}).click();
 await expect(jobs.getByRole('alert')).toContainText('integrity check failed');
 fixture.mode('stale');await jobs.getByRole('button',{name:'Download magazine.pdf'}).click();
 await expect(jobs.getByRole('alert')).toContainText('Approval changed');
 expect(unexpected).toBe(0);
});

test('custody lifecycle requires an impact preview and explicit confirmation',async({page})=>{
 await setup(page);
 const custody=page.getByRole('region',{name:'Artifact custody'});
 await custody.getByRole('button',{name:'Check storage usage'}).click();
 await expect(custody.getByText(/bytes stored/)).toContainText('1,234');
 await custody.getByRole('button',{name:'Show custody records'}).click();
 const form=custody.getByRole('form',{name:'Confirm custody operation'});
 async function apply(label:string){
  await custody.getByRole('button',{name:label,exact:true}).click();
  await expect(form.getByText(/affects 7 files/)).toBeVisible();
  await expect(form.getByRole('button',{name:'Confirm operation'})).toBeDisabled();
  await form.getByLabel('Reason').fill('Synthetic policy review');
  await form.getByRole('button',{name:'Confirm operation'}).click();
  await expect(form).toBeHidden();
 }
 await apply('Place retention hold');
 await expect(custody.getByText(/7 files.*Held/)).toBeVisible();
 await apply('Withdraw downloads');
 await expect(custody.getByText('An active retention hold protects these files.')).toBeVisible();
 await apply('Release retention hold');
 await apply('Request physical deletion');
 await expect(custody.getByText('delete pending',{exact:true})).toBeVisible();
});
