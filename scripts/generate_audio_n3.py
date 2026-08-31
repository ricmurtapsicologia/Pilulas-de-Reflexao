from __future__ import annotations

import asyncio, hashlib, json, re, shutil
from pathlib import Path
import edge_tts
from pydub import AudioSegment, effects

ROOT=Path(__file__).resolve().parents[1]
SCRIPT_FILES=[ROOT/'content/audio/scripts/pr-001-pr-005.md',ROOT/'content/audio/scripts/pr-006-pr-010.md']
OUT=ROOT/'audio/n3';TMP=ROOT/'.tmp_audio_n3';MANIFEST=ROOT/'data/audio-v4.json';SPEC=OUT/'audio-spec.json'
VOICE='pt-BR-AntonioNeural';VERSION='n3-20260831';TARGET=-18.0
SOFT={'mas','porém','porem','contudo','entretanto','porque','quando','enquanto','então','entao','assim','agora','portanto','se','como','além','alem','ainda','depois','antes','embora'}
INSTR=('observe','imagine','pense','perceba','note','considere','guarde','experimente','faça','faca','tente')
REFL=('talvez','por enquanto','agora','às vezes','as vezes','vale lembrar','repare','uma possibilidade','isso pode')
CONC=('em resumo','para concluir','por fim','em síntese','em sintese','o ponto principal','leve com você','leve com voce')
PRON={r'\bTCC-I\b':'T C C I',r'\bTCC\b':'T C C',r'\bRPD\b':'R P D',r'\bPSP\b':'P S P',r'\bATS\b':'A T S',r'\bCBMMG\b':'C B M M G',r'\bOMS\b':'O M S',r'\bACT\b':'A C T'}

def norm(t):return re.sub(r'\s+',' ',t or '').strip()
def tok(t):return re.findall(r'[\wÀ-ÿ]+',t.lower(),flags=re.UNICODE)
def speakable(t):
 out=t
 for pat,repl in PRON.items():out=re.sub(pat,repl,out,flags=re.I)
 return norm(out)
def stable(t,lo,hi,s):
 h=hashlib.sha256((s+'|'+norm(t)).encode()).digest();u=int.from_bytes(h[:4],'big')/0xffffffff;return lo+int(round(u*(hi-lo)))
def intent(t):
 x=norm(t);l=x.lower()
 if x.endswith('?'):return 'question'
 if l.startswith(INSTR):return 'instruction'
 if l.startswith(REFL):return 'reflective'
 if l.startswith(CONC):return 'conclusion'
 if x.endswith('!'):return 'emphasis'
 return 'explain'
def units(text):
 text=norm(text);out=[]
 for sent in [s.strip() for s in re.split(r'(?<=[.!?…])\s+',text) if s.strip()]:
  w=sent.split()
  if len(w)<=20:out.append(sent);continue
  start=0
  while len(w)-start>20:
   lo=start+9;hi=min(start+20,len(w));target=min(start+14,hi);cand=[]
   for i in range(lo,hi):
    ww=re.sub(r'^[^\wÀ-ÿ]+|[^\wÀ-ÿ]+$','',w[i].lower())
    if ww in SOFT:cand.append(i)
   cut=min(cand,key=lambda i:abs(i-target)) if cand else target;u=' '.join(w[start:cut]).strip()
   if u and not u.endswith((',', ';', ':', '.', '?', '!', '…')):u+=','
   out.append(u);start=cut
  if start<len(w):out.append(' '.join(w[start:]).strip())
 if tok(' '.join(out))!=tok(text):raise RuntimeError('Gate lexical N3 falhou')
 return out
def prosody(text):
 i=intent(text);rate=-4+{'explain':0,'question':1,'instruction':-3,'reflective':-3,'conclusion':-2,'emphasis':1}[i];pitch=-1+{'explain':0,'question':2,'instruction':-1,'reflective':-1,'conclusion':-1,'emphasis':1}[i]
 rate+=stable(text,-1,1,'rate');pitch+=stable(text,-1,1,'pitch');ranges={'explain':(390,650),'question':(480,760),'instruction':(760,1250),'reflective':(720,1200),'conclusion':(650,1050),'emphasis':(390,650)};lo,hi=ranges[i]
 return i,f'{max(-12,min(4,rate)):+d}%',f'{max(-5,min(5,pitch)):+d}Hz',stable(text,lo,hi,'pause')

def extract_scripts():
 combined='\n\n---\n\n'.join(p.read_text(encoding='utf-8') for p in SCRIPT_FILES);pattern=re.compile(r'^## (PR-\d{3}) — (.+?)\n(?P<body>.*?)(?=^---\s*$|\Z)',re.M|re.S);items=[]
 for m in pattern.finditer(combined):
  pid=m.group(1).lower();number=int(pid.split('-')[1])
  if not 1<=number<=10:continue
  sm=re.search(r'^### Script\s*\n(?P<script>.*)$',m.group('body'),re.M|re.S)
  if not sm:raise RuntimeError(f'Script não encontrado: {pid}')
  items.append({'id':pid,'title':norm(m.group(2)),'script':sm.group('script').strip()})
 items.sort(key=lambda x:x['id']);expected=[f'pr-{i:03d}' for i in range(1,11)]
 if [x['id'] for x in items]!=expected:raise RuntimeError('Inventário das 10 pílulas inválido')
 return items

def build_tokens(script):
 script=re.sub(r'\[pausa curta\]','\n[[PAUSE:520]]\n',script,flags=re.I);script=re.sub(r'\[pausa\]','\n[[PAUSE:950]]\n',script,flags=re.I);script=re.sub(r'\[[^\]]+\]',' ',script);chunks=re.split(r'(\[\[PAUSE:\d+\]\])',script);out=[]
 for c in chunks:
  c=c.strip()
  if not c:continue
  m=re.fullmatch(r'\[\[PAUSE:(\d+)\]\]',c)
  if m:out.append(('pause',int(m.group(1))));continue
  for u in units(c):out.append(('text',u))
 return out
async def synth(text,rate,pitch,path,sem):
 async with sem:
  for attempt in range(1,4):
   try:
    c=edge_tts.Communicate(text=speakable(text),voice=VOICE,rate=rate,pitch=pitch,volume='+0%');await asyncio.wait_for(c.save(str(path)),timeout=55);return
   except Exception:
    if attempt==3:raise
    await asyncio.sleep(.9*attempt)
async def render(item,sem):
 aid=item['id'];tokens_=build_tokens(item['script']);work=TMP/aid;work.mkdir(parents=True,exist_ok=True);tasks=[];seq=[];idx=0;intents=[]
 for kind,val in tokens_:
  if kind=='pause':seq.append(('pause',int(val),0));continue
  it,rate,pitch,pause=prosody(str(val));part=work/f'{idx:03d}.mp3';seq.append(('audio',part,pause));tasks.append(synth(str(val),rate,pitch,part,sem));intents.append(it);idx+=1
 await asyncio.gather(*tasks);a=AudioSegment.silent(duration=150)
 for kind,val,pause in seq:
  if kind=='pause':a+=AudioSegment.silent(duration=int(val))
  else:
   a+=AudioSegment.from_file(val,format='mp3')
   if pause:a+=AudioSegment.silent(duration=pause)
 a+=AudioSegment.silent(duration=280);a=effects.compress_dynamic_range(a,threshold=-20.0,ratio=2.0,attack=8.0,release=70.0)
 if a.dBFS!=float('-inf'):a=a.apply_gain(TARGET-a.dBFS)
 if a.max_dBFS>-1.2:a=a.apply_gain(-1.2-a.max_dBFS)
 OUT.mkdir(parents=True,exist_ok=True);target=OUT/f'{aid}.mp3';a.export(target,format='mp3',bitrate='128k',parameters=['-ac','1','-ar','44100']);seconds=round(len(a)/1000,1)
 return {'id':aid,'title':item['title'],'url':f'./audio/n3/{aid}.mp3?v={VERSION}','duration':f'{round(seconds/60,1)} min','duration_seconds':seconds,'voice':VOICE,'profile':'N3-C Natural','version':VERSION,'pronunciation_dictionary':True,'intents':sorted(set(intents))}
async def main():
 OUT.mkdir(parents=True,exist_ok=True);TMP.mkdir(parents=True,exist_ok=True);items=extract_scripts();sem=asyncio.Semaphore(4);rows=[]
 for item in items:rows.append(await render(item,sem))
 manifest={'version':VERSION,'provider':'edge-tts','voice':VOICE,'profile':'N3-C Natural — Pílulas','pronunciation_dictionary':True,'items':{r['id']:{k:r[k] for k in ('url','duration','duration_seconds','voice','profile','version')} for r in rows}}
 MANIFEST.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');SPEC.write_text(json.dumps({'version':VERSION,'voice':VOICE,'profile':'N3-C Natural','pronunciation_dictionary':True,'ambient_audio':False,'explicit_pause_policy':'[pausa curta]=520ms; [pausa]=950ms','prosody':'semantic-intent + respiratory-units + deterministic-content-jitter','target_dbfs':TARGET,'peak_ceiling_dbfs':-1.2,'format':'MP3 128 kbps, mono, 44.1 kHz','tracks':rows},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 if sorted(p.stem for p in OUT.glob('pr-*.mp3'))!=[f'pr-{i:03d}' for i in range(1,11)]:raise RuntimeError('Arquivos N3 finais inválidos')
 shutil.rmtree(TMP,ignore_errors=True);print('Concluído: 10/10 Pílulas N3-C.')
if __name__=='__main__':asyncio.run(main())
