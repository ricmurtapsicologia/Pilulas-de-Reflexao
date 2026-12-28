import {chromium} from 'playwright';
import AxeBuilder from '@axe-core/playwright';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {spawn} from 'node:child_process';
const items=JSON.parse(await readFile('data/pilulas.json','utf8')).items;
const audio=JSON.parse(await readFile('data/audio-v4.json','utf8')).items;
const explicit=process.argv[2]||process.env.PILULAS_URL;
const base=new URL(explicit||'http://127.0.0.1:8769/');
if(!['127.0.0.1','localhost'].includes(base.hostname))throw Error('Execute exclusivamente em servidor local.');
let server;
if(!explicit){
 server=spawn('python',['-m','http.server','8769','--bind','127.0.0.1'],{stdio:'ignore'});
 for(let i=0;i<30;i++){try{if((await fetch(base)).ok)break}catch{}await new Promise(r=>setTimeout(r,250));}
}
let browser;
try{
 browser=await chromium.launch({headless:true,args:['--no-sandbox']});
 const results=[];
 const origin=base.origin;
 for(const width of [320,390,768,1280]){
  const context=await browser.newContext({viewport:{width,height:850},reducedMotion:'reduce'}); const page=await context.newPage();
  const errors=[],external=[];
  page.on('pageerror',e=>errors.push(String(e)));
  await page.route('**/*',r=>{const u=new URL(r.request().url());if(u.origin!==origin){external.push(u.origin);return r.abort()}return r.continue()});
  await page.goto(base.href);
  await page.locator('.pill-card').first().waitFor();
  assert.equal(await page.locator('.pill-card').count(),40);
  async function audit(state){
   const overflow=await page.evaluate(()=>Math.max(document.documentElement.scrollWidth,document.body.scrollWidth)-innerWidth);
   const axe=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
   const bad=axe.violations.filter(v=>['critical','serious'].includes(v.impact)).map(v=>({id:v.id,nodes:v.nodes.length}));
   results.push({width,state,overflow,bad});
  }
  await audit('home');
  await page.locator('#biblioteca').scrollIntoViewIfNeeded();await audit('library');
  const first=page.locator('.pill-card [data-open]').first();await first.focus();await page.keyboard.press('Enter');
  await page.locator('#pill-dialog[open]').waitFor();
  assert.equal(await page.locator('#pill-title').count(),1);
  await audit('details');
  await page.keyboard.press('Escape');await page.locator('#pill-dialog[open]').waitFor({state:'hidden'});
  assert.equal(external.length,0,'External resource requests must not occur.');assert.deepEqual(errors,[]);
  await context.close();
 }
 console.log('PILULAS_BROWSER_RESULTS '+JSON.stringify(results));
 const context=await browser.newContext({viewport:{width:390,height:844},reducedMotion:'reduce'}); const page=await context.newPage();
 await page.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
 await page.goto(base.href);await page.locator('.pill-card').first().waitFor();
 assert.equal(items.length,40);assert.equal(new Set(items.map(i=>i.slug)).size,40);
 for(const item of items){
   await page.evaluate(slug=>location.hash='pilula='+encodeURIComponent(slug),item.slug);
   await page.locator('#pill-dialog[open]').waitFor();
   await page.locator('#pill-title').waitFor();
   assert.equal(await page.locator('#pill-title').textContent(),item.title);
   await page.locator('#dialog-close').click();await page.locator('#pill-dialog[open]').waitFor({state:'hidden'});
 }
 const firstAudio=items.find(i=>audio[i.id]?.url);assert(firstAudio,'At least one actual N3 required');
 await page.evaluate(slug=>location.hash='pilula='+encodeURIComponent(slug),firstAudio.slug);
 await page.locator('#dialog-play').waitFor();
 assert.equal(await page.locator('.audio-transcript summary').count(),1);
 await page.locator('#dialog-play').click();
 await page.locator('#player.is-visible').waitFor();
 await page.waitForFunction(()=>document.querySelector('#global-audio').readyState>=1&&Number.isFinite(document.querySelector('#global-audio').duration));
 await page.locator('#speed').selectOption('1.5');
 assert.equal(await page.locator('#global-audio').evaluate(el=>el.playbackRate),1.5);
 await page.waitForFunction(()=>{const a=document.querySelector('#global-audio');return a.readyState>=2&&a.seekable.length>0&&a.seekable.end(0)>10;},null,{timeout:15000});
 await page.locator('#forward-10').click();
 await page.waitForFunction(()=>{const a=document.querySelector('#global-audio');return !a.seeking&&a.currentTime>5;},null,{timeout:15000});
 if(!(await page.locator('#global-audio').evaluate(el=>el.paused)))await page.locator('#play-pause').click();
 await page.evaluate(()=>localStorage.setItem('unrelated-test','preserve'));
 page.once('dialog',d=>d.accept());await page.locator('#clear-history').click();
 assert.equal(await page.evaluate(()=>localStorage.getItem('unrelated-test')),'preserve');
 for(const key of ['pr_completed','pr_practice_completed_v2','pr_positions','pr_listened','pr_speed'])assert.equal(await page.evaluate(k=>localStorage.getItem(k),key),null);
 await context.close();
 console.log('PILULAS_BROWSER_RESULTS '+JSON.stringify(results));
 const violations=results.filter(r=>r.overflow>1||r.bad.length);
 assert.equal(violations.length,0,'Overflow or serious/critical WCAG violations: '+JSON.stringify(violations));
 console.log('PASS: 12 viewport/state combinations, axe, keyboard dialog, all 40 deep links, N3 metadata/speed/seek, explicit local privacy.');
}finally{await browser?.close();server?.kill();}
