import {chromium} from 'playwright';
import AxeBuilder from '@axe-core/playwright';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createServer} from 'node:http';
import {resolve,extname,sep} from 'node:path';
const items=JSON.parse(await readFile('data/pilulas.json','utf8')).items;
const manifest=JSON.parse(await readFile('data/audio-v5-feminina.json','utf8'));
const audio=manifest.items;assert.equal(Object.keys(audio).length,40);for(const item of items){const rec=audio[item.id];assert(rec?.url?.split('?')[0]==='./audio/n3f/'+item.id+'.mp3');assert.equal(rec.voice||manifest.voice,'pt-BR-FranciscaNeural');}
const explicit=process.argv[2]||process.env.PILULAS_URL;
let base=explicit?new URL(explicit):null;
if(base&&!['127.0.0.1','localhost'].includes(base.hostname))throw Error('Execute exclusivamente em servidor local.');
let server;
// GitHub Pages supports byte ranges; Python's basic fixture does not.
// Test seek against a loopback fixture with real MP3 and HTTP 206 support.
const rangeProbe=async()=>{if(!base)return false;try{const r=await fetch(new URL('audio/n3f/pr-001.mp3',base),{headers:{Range:'bytes=0-15'}});await r.body?.cancel();return r.status===206;}catch{return false;}};
if(!(await rangeProbe())){
 const root=resolve('.');
 const types={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.json':'application/json','.webmanifest':'application/manifest+json','.webp':'image/webp','.svg':'image/svg+xml','.mp3':'audio/mpeg','.png':'image/png','.jpg':'image/jpeg'};
 server=createServer(async(req,res)=>{try{
  const path=decodeURIComponent(new URL(req.url,'http://localhost').pathname);
  const file=resolve(root,'.'+(path.endsWith('/')?path+'index.html':path));
  if(!file.startsWith(root+sep)){res.writeHead(403);res.end();return;}
  const body=await readFile(file); const type=types[extname(file)]||'application/octet-stream';
  const m=/^bytes=(\d+)-(\d*)$/.exec(req.headers.range||'');
  if(m){const a=Number(m[1]),b=Math.min(m[2]?Number(m[2]):body.length-1,body.length-1);
   if(a>=body.length||b<a){res.writeHead(416,{'Content-Range':'bytes */'+body.length});res.end();return;}
   res.writeHead(206,{'Content-Type':type,'Accept-Ranges':'bytes','Content-Range':`bytes ${a}-${b}/${body.length}`,'Content-Length':b-a+1});
   res.end(req.method==='HEAD'?undefined:body.subarray(a,b+1));return;
  }
  res.writeHead(200,{'Content-Type':type,'Accept-Ranges':'bytes','Content-Length':body.length});res.end(req.method==='HEAD'?undefined:body);
 }catch{res.writeHead(404);res.end();}});
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 base=new URL('http://127.0.0.1:'+server.address().port+'/');
 assert(await rangeProbe(),'Fixture must serve actual N3 audio using HTTP 206');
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
  await page.locator('.hero-picture img').waitFor();
  await page.waitForFunction(()=>{const x=document.querySelector('.hero-picture img');return x.complete&&x.naturalWidth>0;});
  assert.equal(await page.locator('.hero-actions a').count(),1);
  assert.equal(await page.locator('.hero h1').textContent(),'Pílulas de Reflexão');
  assert.equal(await page.locator('.track-card img').count(),0);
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
 const photoIds=await page.locator('.pill-card .photo-frame').evaluateAll(nodes=>nodes.map(n=>n.dataset.photoId));
 assert.deepEqual(photoIds,items.map(i=>i.id));
 const photoSources=await page.locator('.pill-card .pill-photo').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('src')));
 assert.equal(new Set(photoSources).size,40);
 await page.locator('.pill-card .pill-photo').evaluateAll(nodes=>nodes.forEach(n=>n.loading='eager'));
 await page.waitForFunction(()=>{const nodes=[...document.querySelectorAll('.pill-card .pill-photo')];return nodes.length===40&&nodes.every(n=>n.complete&&n.naturalWidth>0);},null,{timeout:25000});
 const recId=await page.locator('#recommendation-card [data-open]').getAttribute('data-open');
 assert.equal(await page.locator('#recommendation-card .photo-frame').getAttribute('data-photo-id'),recId);
 for(const item of items){
   await page.evaluate(slug=>location.hash='pilula='+encodeURIComponent(slug),item.slug);
   await page.locator('#pill-dialog[open]').waitFor();
   await page.locator('#pill-title').waitFor();
   assert.equal(await page.locator('#pill-title').textContent(),item.title);
   assert.equal(await page.locator('#dialog-content .photo-frame').getAttribute('data-photo-id'),item.id);
   await page.waitForFunction(()=>{const x=document.querySelector('#dialog-content .pill-photo');return x&&x.complete&&x.naturalWidth>0;});
   await page.locator('#dialog-close').click();await page.locator('#pill-dialog[open]').waitFor({state:'hidden'});
 }
 const firstAudio=items.find(i=>audio[i.id]?.url);assert(firstAudio,'At least one actual female N3-F required');
 await page.evaluate(slug=>location.hash='pilula='+encodeURIComponent(slug),firstAudio.slug);
 await page.locator('#dialog-play').waitFor();
 assert.equal(await page.locator('.audio-transcript summary').count(),1);
 await page.locator('#dialog-play').click();
 await page.locator('#player.is-visible').waitFor();
 assert((await page.locator('#global-audio').evaluate(el=>el.src)).includes('/audio/n3f/'+firstAudio.id+'.mp3'),'Player must load actual female path');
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
 console.log('PASS: 12 viewport/state combinations, axe, hero and 40 unique photos, keyboard dialog, all 40 deep links, N3-F feminina metadata/speed/seek, explicit local privacy.');
}finally{await browser?.close();server?.close();}
