// Internal offline worker. Invoke through backend/export_magazine.py, not an HTTP service.
import { chromium } from 'playwright';
import { readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';

const [directory, ...extra] = process.argv.slice(2);
if (!directory || extra.length) throw new Error('Expected one private staging directory');
const html = await readFile(join(directory, 'magazine.html'), 'utf8');
const browser = await chromium.launch({headless: true, ...(process.env.MUK_RENDER_CHROMIUM ? {executablePath:process.env.MUK_RENDER_CHROMIUM} : {})});
try {
  const context = await browser.newContext({ viewport: {width:1080,height:1350},
    deviceScaleFactor:1, offline:true, javaScriptEnabled:false, serviceWorkers:'block' });
  let requests = 0, errors = 0;
  await context.route('**/*', async route => { requests++; await route.abort(); });
  const page = await context.newPage();
  page.on('pageerror', () => errors++);
  page.setDefaultTimeout(30000);
  await page.emulateMedia({media:'print'});
  await page.setContent(html, {waitUntil:'load',timeout:30000});
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all(Array.from(document.images, img => img.decode()));
  });
  const geometry = await page.evaluate(() => {
    const pages = [...document.querySelectorAll('body > section.page')];
    return pages.map((section,index) => {
      const rect=section.getBoundingClientRect();
      const outside = r => r.width>0 && r.height>0 && (r.left<rect.left-0.5 || r.right>rect.right+0.5 || r.top<rect.top-0.5 || r.bottom>rect.bottom+0.5);
      const walker=document.createTreeWalker(section,NodeFilter.SHOW_TEXT);
      let textOverflow=false;
      while(walker.nextNode()) {
        const range=document.createRange(); range.selectNodeContents(walker.currentNode);
        if([...range.getClientRects()].some(outside)) {textOverflow=true;break;}
      }
      return {page:index+1,width:rect.width,height:rect.height,scrollWidth:section.scrollWidth,
        scrollHeight:section.scrollHeight,overflow:textOverflow || [...section.querySelectorAll('*')].some(el=>outside(el.getBoundingClientRect()))};
    });
  });
  if(geometry.length<5 || geometry.length>60) throw new Error('Invalid page count');
  for(const g of geometry) {
    if(g.width!==1080 || g.height!==1350 || g.scrollWidth>1080 || g.scrollHeight>1350 || g.overflow) {
      throw new Error(`Page-fit gate failed: page ${g.page}, ${g.width}x${g.height}; revise content or layout`);
    }
  }
  const sections=page.locator('body > section.page');
  for(let i=0;i<geometry.length;i++) {
    await sections.nth(i).screenshot({path:join(directory,`page-${String(i+1).padStart(2,'0')}.png`),animations:'disabled',timeout:30000});
  }
  await page.pdf({path:join(directory,'magazine.pdf'),preferCSSPageSize:true,printBackground:true,displayHeaderFooter:false,scale:1});
  if(requests || errors) throw new Error('Browser attempted external resource access or raised an error');
  await writeFile(join(directory,'geometry.json'),JSON.stringify({browser:browser.version(),requests,errors,pages:geometry},null,2)+'\n',{flag:'wx',mode:0o600});
} finally {
  await browser.close();
}
