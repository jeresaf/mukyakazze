import {test,expect,type Page} from '@playwright/test';

// This case creates a real issue. Never run it against an ordinary staff database.
test.skip(process.env.GITHUB_ACTIONS!=='true'||process.env.COMPOSE_PROJECT_NAME!=='mukyakazze-ci-e2e',
  'Requires the disposable hosted browser environment');

const number='650';
const start='2027-02-04'; // Thursday; independent of runner clock.
async function directory(page:Page){
  await page.getByRole('navigation',{name:'Admin navigation'}).getByRole('button',{name:'Weekly issues & picks',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Issue directory'})).toBeVisible();
}
async function openIssue(page:Page){
  await page.getByRole('row').filter({has:page.getByRole('cell',{name:number,exact:true})}).getByRole('button',{name:'Open issue',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Issue '+number,exact:true})).toBeVisible();
}

test('persisted issue settings survive reload and stale browser edits are rejected',async({page,context})=>{
  const email=process.env.E2E_EMAIL,password=process.env.E2E_PASSWORD;
  if(!email||!password)throw Error('Set isolated E2E credentials');
  await page.goto('/');
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button',{name:'Sign in'}).click();
  await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
  await directory(page);
  await page.getByLabel('Issue number').fill(number);
  await page.getByLabel('Week start (Thursday)').fill(start);
  await page.getByRole('button',{name:'Create issue',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Issue '+number,exact:true})).toBeVisible();
  await page.getByLabel('Byline').fill('Persisted browser curator');
  await page.getByLabel('Curator introduction').fill('First saved introduction');
  await page.getByRole('button',{name:'Save settings'}).click();
  await expect(page.getByText('Issue settings saved. Save the event selection separately.')).toBeVisible();
  await page.reload();
  await directory(page); await openIssue(page);
  await expect(page.getByLabel('Byline')).toHaveValue('Persisted browser curator');
  await expect(page.getByLabel('Curator introduction')).toHaveValue('First saved introduction');
  const stale=await context.newPage();
  try{
    await stale.goto('/'); await directory(stale); await openIssue(stale);
    await expect(stale.getByLabel('Curator introduction')).toHaveValue('First saved introduction');
    await page.getByLabel('Curator introduction').fill('Current saved introduction');
    await page.getByRole('button',{name:'Save settings'}).click();
    await expect(page.getByText('Issue settings saved. Save the event selection separately.')).toBeVisible();
    await stale.getByLabel('Curator introduction').fill('Rejected stale introduction');
    const conflict=stale.waitForResponse(r=>r.request().method()==='PATCH'&&/\/api\/v1\/admin\/issues\/[^/]+\/$/.test(new URL(r.url()).pathname));
    await stale.getByRole('button',{name:'Save settings'}).click();
    expect((await conflict).status()).toBe(409);
    await expect(stale.getByRole('alert')).toBeVisible();
  }finally{await stale.close();}
  await page.reload(); await directory(page); await openIssue(page);
  await expect(page.getByLabel('Curator introduction')).toHaveValue('Current saved introduction');
  await page.getByRole('navigation',{name:'Issue sections'}).getByRole('button',{name:'Approval',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Editorial readiness & approval'})).toBeVisible();
  await expect(page.getByRole('row').filter({hasText:'Seven ranked picks'})).toContainText('Blocked');
  await expect(page.getByRole('button',{name:'Record editorial decision'})).toHaveCount(0);
});
