#!/usr/bin/env node
import { readFile, access, readdir } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';

const fail = (message) => { console.error(`FAIL: ${message}`); process.exitCode = 1; };
const ok = (message) => console.log(`OK: ${message}`);

const catalog = JSON.parse(await readFile('data/pilulas.json', 'utf8'));
const extra = JSON.parse(await readFile('data/pilulas-v3-extra.json', 'utf8'));
const audio = JSON.parse(await readFile('data/audio-v5-feminina.json', 'utf8'));
const index = await readFile('index.html', 'utf8');

if ((catalog.items || []).length !== 40) fail('catálogo precisa conter 40 pílulas'); else ok('40 pílulas no catálogo');
const ids = new Set((catalog.items || []).map((item) => item.id));
if (ids.size !== 40) fail('IDs duplicados no catálogo'); else ok('IDs únicos');

for (const id of ids) {
  const base=(catalog.items||[]).find(item=>item.id===id);
  const entry = base?.practice && base.takeaway && base.example ? base : extra.items?.[id];
  if (!entry) { fail(`${id}: complemento V3 ausente`); continue; }
  if (!entry.takeaway || !entry.example) fail(`${id}: síntese ou exemplo ausente`);
  if (!entry.practice?.title || !Array.isArray(entry.practice?.steps) || entry.practice.steps.length < 3) fail(`${id}: prática precisa ter ao menos 3 passos`);
}
ok('complementos editoriais verificados no catálogo ou extra');

const scriptFiles = (await readdir('content/audio/scripts')).filter(name=>name.endsWith('.md'));
let historical='';
for (const file of scriptFiles) historical += await readFile('content/audio/scripts/'+file,'utf8');
const scripts=JSON.parse(await readFile('content/audio/roteiros-n3-v4.json','utf8'));
const transcript=JSON.parse(await readFile('data/transcripts.json','utf8'));
if(Object.keys(transcript.items||{}).length!==40)fail('transcrições precisam conter 40 registros');
for(const id of ids){
 const record=transcript.items?.[id];
 if(typeof record?.text!=='string'||!record.text.trim()||typeof record?.source!=='string'||!record.source.trim())fail(id+': transcrição/source ausente');
 const historicalFound=historical.includes('## '+id.toUpperCase()+' ')||historical.includes('## '+id.toUpperCase()+' —');
 const newFound=Array.isArray(scripts)&&scripts.some(x=>x.id===id&&typeof x.script==='string'&&x.script.trim());
 if(!historicalFound&&!newFound)fail(id+': roteiro ausente');
}
ok('40 referências de roteiro/transcrição verificadas');

if(Object.keys(audio.items||{}).length!==40)fail('manifesto feminino deve conter exatamente 40 áudios');
for(const id of ids)if(!audio.items?.[id])fail(id+': áudio feminino ausente');
for (const [id, item] of Object.entries(audio.items || {})) {
  if ((item.voice||audio.voice)!=='pt-BR-FranciscaNeural')fail(id+': voz feminina divergente');
  if (!(item.profile||audio.profile||'').startsWith('N3-F'))fail(id+': perfil N3-F ausente');
  if(!Number.isFinite(Number(item.duration_seconds))||Number(item.duration_seconds)<=0)fail(id+': duração inválida');
  if (!ids.has(id)) fail(`${id}: áudio fora do catálogo`);
  if (item.url?.split('?')[0]!==('./audio/n3f/'+id+'.mp3')) fail(`${id}: URL feminina N3-F inválida`);
  if (item.url) {
    try { await access(item.url.replace(/^\.\//, '').split('?')[0]); } catch { fail(`${id}: manifesto aponta para arquivo inexistente`); }
  }
}
ok('manifesto de áudio sem links fictícios');

for (const required of ['./assets/css/v3.css?v=4.1.2','./assets/js/app.js?v=4.1.2']) if (!index.includes(required)) fail(`index não referencia ${required}`);
ok('assets com cache busting');

if(index.includes('ric-analytics.js'))fail('analytics externo detectado');
if((index.match(/<footer class="site-footer">[\s\S]*?<\/footer>/)||[''])[0].match(/<svg/g)?.length!==4)fail('rodapé precisa conter quatro ícones');
if(!index.includes('clear-history'))fail('controle de privacidade ausente');
for(const target of ['agora','recomendacao','biblioteca'])if(!index.includes('id="'+target+'"'))fail('entrada de navegação ausente '+target);
const hero=index.match(/<section class="hero"[\s\S]*?<\/section>/)?.[0]||'';
if((hero.match(/class="primary-button"/g)||[]).length!==1||!hero.includes('Encontre sua reflexão')||!hero.includes('Pílulas de Reflexão'))fail('hero fora do mockup');
const visualHashes=new Set();
for(const id of ids){try{const buffer=await readFile('assets/photos/'+id+'.webp');if(buffer.length<1024||buffer.toString('ascii',0,4)!=='RIFF'||buffer.toString('ascii',8,12)!=='WEBP')fail(id+': WebP inválido');const hash=createHash('sha256').update(buffer).digest('hex');if(visualHashes.has(hash))fail(id+': imagem duplicada');visualHashes.add(hash);}catch{fail(id+': imagem individual ausente');}}
for(const name of ['hero.webp','hero-480.webp']){try{const buffer=await readFile('assets/photos/'+name);if(buffer.length<1024||buffer.toString('ascii',8,12)!=='WEBP')fail(name+': WebP inválido');}catch{fail(name+': imagem ausente');}}
if(visualHashes.size===40)ok('40 WebP individuais distintos e mapeamento por ID');
const behavior = spawnSync(process.execPath,['tests/player-privacy.mjs'],{encoding:'utf8'});
if(behavior.status!==0)fail('regressão player/privacidade: '+behavior.stderr);else ok(behavior.stdout.trim());
const jsCheck = spawnSync(process.execPath, ['--check', 'assets/js/app.js'], { encoding: 'utf8' });
if (jsCheck.status !== 0) fail(`app.js inválido: ${jsCheck.stderr}`); else ok('sintaxe JavaScript válida');

if (process.exitCode) process.exit(process.exitCode);
console.log('Catálogo 40 validado estruturalmente.');
