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
type Mode='ok'|'bad-hash'|'stale';
async function setup(page:Page){
 let state='DRAFT', mode:Mode='ok', requests=0;
 // Finish real authentication before installing any synthetic issue routes.
 const email=process.env.E2E_EMAIL,password=process.env.E2E_PASSWORD;if(!email||!password)throw Error('Set isolated E2E credentials');
 await page.goto('/');await page.getByLabel('Email address').fill(email);await page.getByLabel('Password').fill(password);
 const login=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/v1/admin/auth/login/'&&r.request().method()==='POST');
 await page.getByRole('button',{name:'Sign in'}).click();
 expect((await login).status(),'Real staff login HTTP status').toBe(200);
 await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
 await page.route('**/api/v1/admin/issues/**',async route=>{
  const path=new URL(route.request().url()).pathname;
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
 return {approve:()=>{state='APPROVED';},mode:(m:Mode)=>{mode=m;},requests:()=>requests};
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
