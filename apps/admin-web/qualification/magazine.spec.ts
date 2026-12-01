import {expect,test,type Browser,type Page,type APIResponse} from '@playwright/test';
import {createHash,createHmac,randomUUID} from 'node:crypto';
import {readFile,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import AxeBuilder from '@axe-core/playwright';
import {duplicateHtmlIds} from '../staff-qualification/staff';

const base='/api/v1/admin/';
const reason='Synthetic Phase 06G acceptance';
const receiptPath='/api/v1/magazine-receipts/';
const root=process.env.MUK_06G_FIXTURES!;
const securityScans: unknown[] = [];
let stepUpScanned = false;
type Row = {id:string;version:number};
type Review = {state:string;version:number;fingerprint:string;decision_id:string|null;ready:boolean};

async function body<T>(response:APIResponse,status=200):Promise<T>{
  expect(response.status()).toBe(status);
  return await response.json();
}
function authenticatorCode(seed:string,step:number){
  const alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  const bits=[...seed].map(character=>alphabet.indexOf(character).toString(2).padStart(5,'0')).join('');
  const key=Buffer.from(bits.match(/.{8}/g)!.map(octet=>Number.parseInt(octet,2)));
  const counter=Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(step));
  const mac=createHmac('sha1',key).update(counter).digest();
  return String((mac.readUInt32BE(mac[19]&15)&0x7fffffff)%1_000_000).padStart(6,'0');
}

async function scanAuthentication(page: Page, state: string) {
  const result = await new AxeBuilder({page}).analyze();
  const findings = result.violations.map(rule => ({
    id: rule.id, impact: rule.impact, targets: rule.nodes.map(node => node.target),
  }));
  const duplicateIds = await duplicateHtmlIds(page);
  securityScans.push({state, checksPassed: result.passes.length, review: result.incomplete.map(rule => rule.id), findings, duplicateIds});
  await writeFile(join(root, 'accessibility.json'), JSON.stringify(securityScans));
  expect(findings, state).toEqual([]);
  expect(duplicateIds, state + ' duplicate IDs').toEqual([]);
}

async function actor(browser:Browser,role:string,authorization?:string){
  const context=await browser.newContext({baseURL:'http://127.0.0.1:8080',viewport:{width:980,height:820}});
  const page=await context.newPage();
  const password=process.env.MUK_06G_PASSWORD!;
  let seed='', lastStep=-1;
  const freshCode=()=>{
    lastStep=Math.max(Math.floor(Date.now()/30000),lastStep+1);
    return authenticatorCode(seed,lastStep);
  };
  const passwordSignIn=async()=>{
    await page.getByLabel('Email address').fill(role+'@magazine.example.test');
    await page.getByLabel('Password',{exact:true}).fill(password);
    await page.getByRole('button',{name:'Sign in',exact:true}).click();
  };
  await page.goto('/');
  await passwordSignIn();
  if(authorization){
    await expect(page.getByLabel('Enrollment authorization')).toBeVisible();
    if(role==='approver')await scanAuthentication(page, 'Authenticator enrollment');
    await page.getByLabel('Enrollment authorization').fill(authorization);
    await page.getByRole('button',{name:'Set up authenticator',exact:true}).click();
    seed=(await page.getByLabel('Authenticator setup key').textContent())!.trim();
    await page.getByLabel('Authenticator code',{exact:true}).fill(freshCode());
    await page.getByRole('button',{name:'Verify and save',exact:true}).click();
    await expect(page.getByRole('heading',{name:'Save your recovery codes'})).toBeVisible();
    await expect(page.locator('main li')).toHaveCount(8);
    await page.getByRole('button',{name:'Done',exact:true}).click();
  }
  await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
  if(role==='approver'){
    await page.getByRole('button',{name:'Sign out',exact:true}).click();
    await passwordSignIn();
    await expect(page.getByRole('button',{name:'Verify and sign in',exact:true})).toBeVisible();
    await scanAuthentication(page, 'Authenticator challenge');
    expect((await page.request.get(base+'issues/')).status()).toBe(403);
    await page.getByLabel('Authenticator code',{exact:true}).fill(freshCode());
    await page.getByRole('button',{name:'Verify and sign in',exact:true}).click();
    await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
  }
  const session=()=>page.request.get(base+'auth/session/').then(res=>body<{csrf_token:string;user:unknown;security:{step_up:boolean}}>(res));
  const headers={'X-CSRFToken':(await session()).csrf_token};
  return {
    page,
    get:(url:string)=>page.request.get(url),
    stepUp:async()=>{
      if((await session()).security.step_up)return;
      await nav(page,'Account security').click();
      if(!stepUpScanned){
        await expect(page.getByRole('heading',{name:'Account security',exact:true})).toBeVisible();
        await scanAuthentication(page, 'Sensitive-action verification');
        stepUpScanned = true;
      }
      await page.getByLabel('Password',{exact:true}).fill(password);
      await page.getByLabel('Authenticator code',{exact:true}).fill(freshCode());
      await page.getByRole('button',{name:'Verify',exact:true}).click();
      await expect(page.getByText('Verification active.',{exact:true})).toBeVisible();
      headers['X-CSRFToken']=(await session()).csrf_token;
    },
    send:(method:string,url:string,data:unknown)=>page.request.fetch(url,{method,data,headers}),
    upload:(url:string,multipart:Record<string,string|{name:string;mimeType:string;buffer:Buffer}>)=>
      page.request.post(url,{multipart,headers}),
  };
}
type Actor=Awaited<ReturnType<typeof actor>>;
const nav=(page:Page,name:string)=>page.getByRole('navigation',{name:'Admin navigation'}).getByRole('button',{name,exact:true});
const digest=(bytes:Buffer)=>createHash('sha256').update(bytes).digest('hex');

async function approve(editor:Actor,approver:Actor,issue:string){
  const path=issue+'review/';
  const verb=(action:string,review:Review)=>({action,expected_version:review.version,fingerprint:review.fingerprint,
    decision_id:review.decision_id,reason,acknowledge_warnings:true, ...(action==='approve'?{review_teasers:true}:{})});
  const draft=await body<Review>(await editor.get(path));
  expect(draft.ready).toBe(true);
  const submitted=await body<Review>(await editor.send('POST',path,verb('submit',draft)));
  expect(submitted.state).toBe('SUBMITTED');
  expect((await editor.send('POST',path,verb('approve',submitted))).status()).toBe(403);
  const current=await body<Review>(await approver.get(path));
  const approved=await body<Review>(await approver.send('POST',path,verb('approve',current)));
  expect(approved.state).toBe('APPROVED');
  return {expected_version:approved.version,fingerprint:approved.fingerprint,decision_id:approved.decision_id};
}

async function magazine(page:Page,number:number){
  await nav(page,'Weekly issues & picks').click();
  await page.getByRole('button',{name:'Open issue',exact:true}).click();
  await page.getByRole('navigation',{name:'Issue sections'}).getByRole('button',{name:'Magazine',exact:true}).click();
  await page.getByRole('button',{name:'Check current approval'}).click();
  await page.getByRole('button',{name:'Compile approved preview'}).click();
  await expect(page.getByRole('heading',{name:'Compiled edition '+number,exact:true})).toBeVisible();
}

test('committed workbook to corrected, independently released magazine through isolated renderer',async({browser})=>{
  const fixtures=JSON.parse(await readFile(join(root,'fixture.json'),'utf8'));
  const auth=JSON.parse(await readFile(process.env.MUK_06G_MFA_FIXTURES!,'utf8')) as Record<string,string>;
  const admin=await actor(browser,'admin',auth.admin), editor=await actor(browser,'editor',auth.editor);
  const approver=await actor(browser,'approver',auth.approver), publisher=await actor(browser,'publisher',auth.publisher);
  const recipient=await actor(browser,'recipient'), outsider=await actor(browser,'outsider');
  const city=(await body<{results:{id:string;name:string}[]}>(await admin.get(base+'cities/'))).results.find(row=>row.name==='Kampala')!;
  const area=await body<Row>(await admin.send('POST',base+'areas/',{name:'06G Market',city_id:city.id}),201);
  await body<Row>(await admin.send('POST',base+'venues/',{name:'06G Assembly Hall',area_id:area.id}),201);
  await nav(admin.page,'Excel import & export').click();
  await admin.page.getByLabel('Workbook',{exact:true}).setInputFiles(join(root,'magazine-input.xlsx'));
  await admin.page.getByRole('button',{name:'Preview workbook'}).click();
  await expect(admin.page.getByText('11 of 11 rows ready.')).toBeVisible();
  await admin.page.getByRole('checkbox').check();
  const commit=admin.page.waitForResponse(r=>r.url().endsWith('/workbook/import/')&&r.request().method()==='POST');
  await admin.page.getByRole('button',{name:'Import 11 drafts'}).click();
  expect((await commit).status()).toBe(201);
  await expect(admin.page.getByText('11 event drafts imported.')).toBeVisible();
  const events=(await body<{results:(Row&{title:string})[]}>(await admin.get(base+'events/?search=06G'))).results;
  expect(events).toHaveLength(11);
  const verified=[];
  for(const event of events.sort((a,b)=>a.title.localeCompare(b.title))){
    const path=base+'events/'+event.id+'/actions/';
    const submitted=await body<Row>(await admin.send('POST',path,{action:'submit',expected_version:event.version}));
    const reviewed=await body<Row>(await approver.send('POST',path,{action:'review',expected_version:submitted.version,reason}));
    verified.push(await body<Row>(await approver.send('POST',path,{action:'verify',expected_version:reviewed.version,reason,method:'Synthetic call',evidence:'06G source register'})));
  }
  const number=607, record=await body<Row>(await editor.send('POST',base+'issues/',{number,week_start:'2026-12-10'}),201);
  const issue=base+'issues/'+record.id+'/';
  let state=await body<Row>(await editor.send('PUT',issue+'roster/',{expected_version:record.version,
    entries:verified.map((row,index)=>({occurrence_id:row.id,occurrence_version:row.version,
      ...(index<7?{rank:index+1,why_go:index%2?'Café, musique et communauté':'A short synthetic recommendation.'}:{}),
      ...(index===0?{curator_playing:true}:index===1?{paid_feature:true}:{})}))}));
  state=await body<Row>(await editor.send('PATCH',issue,{expected_version:state.version,picks_byline:'Curator — 06G',picks_intro:'Programme, musique et communauté'}));
  const images:Record<string,string>={};
  for(const kind of ['cover','photo']){
    const name=kind+'.png';
    const asset=await body<Row>(await editor.upload(base+'media/',{kind,name:'06G '+kind,alt_text:'Synthetic colour shapes',
      file:{name,mimeType:'image/png',buffer:await readFile(join(root,name))}}),201);
    images[kind]=asset.id;
  }
  state=await body<Row>(await editor.send('PUT',issue+'cover/',{expected_version:state.version,accent:'#FFD400',
    name:'Nuit du Café — édition de décembre',subtitle:'Portrait et musique',
    lines:['Musique','Théâtre','Séries'].map(title=>({title,body:'Synthetic seasonal programme'})),
    photo_id:images.cover,headshot_id:images.photo}));
  state=await body<Row>(await editor.send('PUT',issue+'feature/',{expected_version:state.version,feature_title:'Carnet du week-end',
    feature_subtitle:'A synthetic guide',feature_kicker:'Feature',feature_tips:[{title:'À lire',body:'Plan ahead.'}],
    sponsor_id:null,sponsor_logo_id:null,website_label:'example.test',whatsapp_label:'Public label',submission_contact:'Public submissions'}));
  state=await body<Row>(await editor.send('PUT',issue+'teasers/',{expected_version:state.version,
    entries:[{date:'2026-12-18',name:'Concert après minuit',place:'Assembly Hall',source:'06G synthetic source',category_id:fixtures.category}]}));
  const editions=[];
  let originalReceipt='';
  for(let pass=0;pass<2;pass++){
    const binding=await approve(editor,approver,issue);
    expect(binding.expected_version).toBe(state.version);
    if(pass)expect(binding.decision_id).not.toBe(editions[0].decision);
    if(pass===0){
      await magazine(editor.page,number);
    }else{
      await editor.page.reload();
      await expect(editor.page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
      await magazine(editor.page,number);
    }
    const panel=editor.page.getByRole('region',{name:'Magazine publication'});
    const frozen=await editor.send('POST',issue+'compile/',{...binding,format:'bundle'});
    expect(frozen.status()).toBe(200);
    const bundle=await frozen.body();
    const bundleDigest=digest(bundle);
    expect(frozen.headers()['x-bundle-sha256']).toBe(bundleDigest);
    await writeFile(join(root,'dispatcher-input.zip'),bundle);
    await writeFile(join(root,'dispatcher-input.sha256'),bundleDigest+'\n');
    const queued=editor.page.waitForResponse(r=>r.url().endsWith('/publications/renders/')&&r.request().method()==='POST');
    await panel.getByRole('button',{name:'Render publication candidate'}).press('Enter');
    const enqueue=await queued;
    expect(enqueue.status()).toBe(202);
    const requested=await enqueue.json();
    expect(requested.decision_id).toBe(binding.decision_id);
    const replay={...binding,request_id:enqueue.request().postDataJSON().request_id};
    const repeated=await body<{id:string}>(await editor.send('POST',issue+'publications/renders/',replay),202);
    expect(repeated.id).toBe(requested.id);
    const jobs=async()=> (await body<{results:any[]}>(await editor.get(issue+'publications/renders/'))).results;
    let finished:{state:string;failure_message:string}|undefined;
    await expect.poll(async()=>{
      finished=(await jobs()).find(row=>row.id===requested.id);
      return finished?.state==='SUCCEEDED'||finished?.state==='FAILED';
    },{timeout:100_000}).toBe(true);
    expect(finished?.state,finished?.failure_message).toBe('SUCCEEDED');
    const job=(await jobs()).find(row=>row.id===requested.id);
    expect(job.issue_version).toBe(binding.expected_version);
    await panel.getByRole('button',{name:'Refresh publication renders'}).click();
    const row=panel.locator('[data-render-job="'+job.id+'"]');
    await expect(row.getByText(new RegExp('Candidate render.*Revision '+binding.expected_version+' .*Rendered'))).toBeVisible();
    if(pass){
      const prior=panel.locator('[data-render-job="'+editions[0].job+'"]');
      await expect(prior.getByRole('button',{name:'Select render for publication'})).toHaveCount(0);
    }
    await row.getByRole('button',{name:'Select render for publication'}).click();
    const form=panel.getByRole('form',{name:'Confirm publication operation'});
    await expect(form.getByLabel('Reason')).toBeFocused();
    if(!pass){
      await editor.page.keyboard.press('Escape');
      await expect(form).toBeHidden();
      const choose=row.getByRole('button',{name:'Select render for publication'});
      await expect(choose).toBeFocused();
      await choose.press('Enter');
    }
    await form.getByLabel('Reason').fill(reason);
    const preparation=editor.page.waitForResponse(res=>res.url().endsWith(issue+'publications/')&&res.request().method()==='POST');
    await form.getByRole('button',{name:'Confirm publication operation'}).press('Enter');
    const registered=await preparation;
    expect(registered.request().postDataJSON().custody_id).toBe(job.custody.version_id);
    expect(registered.status(),await registered.text()).toBe(201);
    await expect(form).toBeHidden();
    await panel.getByRole('button',{name:'Request authorization'}).click();
    for(const label of ['Media rights reference','Privacy review reference','Audience scope reference','Release evidence reference']){
      await form.getByLabel(label).fill('Synthetic register '+label);
    }
    await form.getByLabel('Reason').fill(reason);
    await form.getByRole('button',{name:'Confirm publication operation'}).click();
    await expect(form).toBeHidden();
    const editionsPath=issue+'publications/';
    const version=(await body<{results:any[]}>(await publisher.get(editionsPath))).results[0];
    const path=editionsPath+version.id+'/';
    const op=(action:string,extra:object={})=>({action,reason,confirmed:true,request_id:randomUUID(),...extra});
    expect((await editor.send('POST',path,op('authorize'))).status()).toBe(403);
    expect((await admin.send('POST',path,op('release'))).status()).toBe(403);
    expect((await publisher.page.request.post(path,{data:op('authorize')})).status()).toBe(403);
    expect((await publisher.get(base+'issues/'+randomUUID()+'/publications/'+version.id+'/')).status()).toBe(404);
    const readiness=await body<{current_approval:boolean}>(await publisher.get(path+'readiness/'));
    expect(readiness.current_approval).toBe(true);
    if(!pass){
      const denied=await body<{code:string}>(await publisher.send('POST',path,op('authorize')),403);
      expect(denied.code).toBe('step_up_required');
    }
    await publisher.stepUp();
    const authorized=await body<{state:string}>(await publisher.send('POST',path,op('authorize')));
    expect(authorized.state).toBe('AUTHORIZED');
    expect((await recipient.get(receiptPath)).status()).toBe(200);
    await body(await publisher.send('POST',path,op('release')));
    const grant=await body<{id:string}>(await publisher.send('POST',path+'recipients/',op('grant',{account_id:fixtures.actors.recipient,days:7})));
    const downloadPath=receiptPath+grant.id+'/artifacts/';
    expect((await outsider.get(downloadPath+'magazine.pdf/')).status()).toBe(404);
    expect((await recipient.get(downloadPath+'caption.txt/')).status()).toBe(404);
    expect((await recipient.get(downloadPath+'%2e%2e%2fmagazine.pdf/')).status()).toBe(404);
    if(pass)expect((await recipient.get(originalReceipt)).status()).toBe(404);
    if(!pass)originalReceipt=downloadPath+'magazine.pdf/';
    await recipient.page.setViewportSize({width:390,height:800});
    const menu=recipient.page.getByRole('button',{name:'Menu',exact:true});
    if(await menu.isVisible()) await menu.press('Enter');
    await nav(recipient.page,'Received editions').press('Enter');
    const check=recipient.page.getByRole('button',{name:'Check received editions'});
    await expect(check).toBeEnabled();
    const listing=recipient.page.waitForResponse(res=>new URL(res.url()).pathname===receiptPath,{timeout:10_000});
    await check.press('Enter');
    expect((await listing).status()).toBe(200);
    const receipt=recipient.page.getByRole('article').filter({
      has:recipient.page.getByRole('heading',{name:'Issue '+number+' · Revision '+binding.expected_version,exact:true}),
    });
    await expect(receipt).toBeVisible();
    await expect.poll(()=>recipient.page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    const downloads:Record<string,string>={};
    for(const name of ['magazine.pdf','page-01.png']){
      const download=receipt.getByRole('button',{name:'Download '+name,exact:true});
      await expect(download).toBeEnabled();
      const [downloaded,response]=await Promise.all([
        recipient.page.waitForEvent('download',{timeout:15_000}),
        recipient.page.waitForResponse(res=>res.url().endsWith(downloadPath+name+'/'),{timeout:10_000}),
        download.press('Enter'),
      ]);
      expect(response.headers()['cache-control']).toBe('private, no-store');
      const dest=join(root,binding.expected_version+'-'+name);
      await downloaded.saveAs(dest);
      const bytes=await readFile(dest);
      expect(bytes.subarray(0,name.endsWith('.pdf')?5:4)).toEqual(name.endsWith('.pdf')?Buffer.from('%PDF-'):Buffer.from([137,80,78,71]));
      downloads[name]=digest(bytes);
    }
    editions.push({id:version.id,job:job.id,custody:job.custody.version_id,decision:binding.decision_id,
      revision:binding.expected_version,snapshot:job.snapshot_sha256,manifest:version.manifest_sha256,downloads});
    if(!pass){
      state=await body<Row>(await editor.send('PATCH',issue,{expected_version:binding.expected_version,picks_intro:'Une édition corrigée.'}));
      expect((await recipient.get(originalReceipt)).status()).toBe(404);
      expect((await editor.send('POST',issue+'compile/',{...binding,format:'snapshot'})).status()).toBe(409);
    }
  }
  const custody=(await body<{results:any[]}>(await admin.get(issue+'artifact-custody/'))).results;
  expect(custody).toHaveLength(2);
  const prior=custody.find(row=>row.job_id===editions[0].job);
  const custodyUrl=issue+'render-jobs/'+prior.job_id+'/custody/';
  const holdInput={operation:'hold',revision:prior.revision,request_id:randomUUID(),reason,confirmed:true};
  const denied=await body<{code:string}>(await admin.send('POST',custodyUrl,holdInput),403);
  expect(denied.code).toBe('step_up_required');
  const outsiderPath=base+'users/'+fixtures.actors.outsider+'/';
  const outsiderVersion=(await body<{session_version:number}>(await admin.get(outsiderPath))).session_version;
  const promotion={expected_version:outsiderVersion,roles:['Collector']};
  expect((await body<{code:string}>(await admin.send('PATCH',outsiderPath,promotion),403)).code).toBe('step_up_required');
  await admin.stepUp();
  expect((await publisher.send('POST',custodyUrl,holdInput)).status()).toBe(403);
  const hold=await body<{revision:number}>(await admin.send('POST',custodyUrl,holdInput));
  const withdrawn=await body<{revision:number}>(await admin.send('POST',custodyUrl,
    {operation:'withdraw',revision:hold.revision,request_id:randomUUID(),reason,confirmed:true}));
  expect((await admin.send('POST',custodyUrl,{operation:'schedule_delete',revision:withdrawn.revision,
    request_id:randomUUID(),reason,confirmed:true})).status()).toBe(409);
  await body(await admin.send('PATCH',outsiderPath,promotion));
  expect((await body<{user:unknown}>(await outsider.get(base+'auth/session/'))).user).toBeNull();
  await writeFile(join(root,'browser.json'),JSON.stringify({issue:record.id,editions}));
});
