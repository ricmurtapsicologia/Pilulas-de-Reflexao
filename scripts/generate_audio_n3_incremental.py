"""Render only new approved editorial scripts, PR-011..040. No production/CI writes.
Input JSON list [{id,title,script}]. Use existing N3 prosody and voice.
Per-part and per-track checkpoints preserve previous work; immutable baseline 001..010.
"""
from __future__ import annotations
import argparse, asyncio, hashlib, json, re, ssl, subprocess, tempfile, os
from pathlib import Path
from array import array
import edge_tts
import edge_tts.communicate
from pydub import AudioSegment
import generate_audio_n3 as n3

ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'audio/n3'; MAN=ROOT/'data/audio-v4.json'; SPEC=OUT/'audio-spec.json'; VERSION='n3-20261228'; VOICE=n3.VOICE
EXPECTED={f'pr-{n:03d}' for n in range(11,41)}
BASE_IDS={f'pr-{n:03d}' for n in range(1,11)}
BASE_HASHES={'pr-001': 'a90e0981a6fcaff87be0c596943034a5bede0ce5d185e64106a1d2b6f215ba88', 'pr-002': '81726f7d84dba4396cd27001c5c70e5ee0e3c1fea55252f977bde9fd647d9fb3', 'pr-003': '3b1ef94ec7c42c45aba6bc670a2c7e00fa75ff7b612254aca341007732df0bf9', 'pr-004': 'e98b6ec9d2b0532d1a518bfc38cab449b5b357775ca0763e6bb47af5fbd63794', 'pr-005': 'd1c6db100b1ba371914aa234ec8481a2d80c7d14733dcbac8ed9a307adc5a14e', 'pr-006': 'bb6c5cf535fa1625d23ca7abe4d79c64b2e17188b7c6fc91cf0948b41b29058f', 'pr-007': 'a9b597f57c7f15b8de34313d17fcf28ecb5b1347919e4847b78cf24173137ace', 'pr-008': '4830c8b9f315228f7788b8d6f9d5fa655c61feb860fab24b8ccf77882ab8a0fc', 'pr-009': '0de96e33e1cfe3345d11d6abe3971b773fb53dea6c37f877b336142c34088d66', 'pr-010': 'd007f6febafa63f44672e1f715ff12593c34294283ddaee1315e83fb3b140b93'}

def sha(data):return hashlib.sha256(data).hexdigest()
def atomic_json(path,obj):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.'+path.name)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(obj,f,indent=2,ensure_ascii=False);f.write('\n');f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def tokenize(script):
    """Read only explicit directions; reject unknown brackets rather than silently lose text."""
    tokens=[]
    for c in re.split(r'(\[[^\]]+\])',script):
        c=c.strip()
        if not c: continue
        if c.startswith('['):
            pause={'[pausa curta]':520,'[pausa]':950}.get(c.lower())
            if pause is None: raise ValueError(f'Marcação não reconhecida: {c}')
            tokens.append(('pause',pause))
        else: tokens.extend(('text',u) for u in n3.units(c))
    stripped=re.sub(r'\[(?:pausa curta|pausa)\]',' ',script,flags=re.I)
    if n3.tok(' '.join(str(v) for k,v in tokens if k=='text'))!=n3.tok(stripped):raise ValueError('Divergência lexical nos tokens')
    return tokens

def qc(path):
    stream=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=codec_name,channels,sample_rate,duration,bit_rate','-of','json',str(path)]))['streams'][0]
    data=subprocess.check_output(['ffmpeg','-v','error','-i',str(path),'-f','f32le','-c:a','pcm_f32le','pipe:1'])
    samples=array('f');samples.frombytes(data); clips=sum(abs(x)>=1 for x in samples);peak=max(map(abs,samples),default=0)
    import math
    peak_db=20*math.log10(max(peak,1e-12)); rms_db=10*math.log10(max(sum(x*x for x in samples)/len(samples),1e-24))
    if stream['codec_name']!='mp3' or int(stream['sample_rate'])!=44100 or stream['channels']!=1 or int(stream['bit_rate'])!=128000 or float(stream['duration'])<=0 or clips or peak_db>-1.2:raise ValueError(f'QC falhou {path.name}: {stream}, peak={peak_db:.2f}, clips={clips}')
    return dict(duration_seconds=round(float(stream['duration']),3),sample_rate=44100,channels=1,bit_rate=128000,codec='mp3',peak_dbfs=round(peak_db,3),rms_dbfs=round(rms_db,3),clip_samples=clips,sha256=sha(path.read_bytes()))

async def part(text,rate,pitch,path,sem):
    if path.is_file() and path.stat().st_size>1000:return
    tmp=path.with_suffix('.part')
    async with sem:
        for attempt in range(3):
            try:
                await asyncio.wait_for(edge_tts.Communicate(n3.speakable(text),voice=VOICE,rate=rate,pitch=pitch,volume='+0%').save(str(tmp)),55)
                if tmp.stat().st_size<1000:raise ValueError('arquivo de síntese vazio')
                os.replace(tmp,path);return
            except Exception as e:
                tmp.unlink(missing_ok=True)
                if attempt==2:raise RuntimeError(f'síntese falhou em {path.name}: {type(e).__name__}: {e}') from e
                await asyncio.sleep((attempt+1)*2)

async def render(item,work,sem,manifest_item=None,spec_item=None):
    aid=item['id']; text=item['script']; digest=sha(text.encode()); target=OUT/(aid+'.mp3'); ck=work/aid; ck.mkdir(parents=True,exist_ok=True); cp=ck/'track.json'; staged=ck/'track-staged.json'
    if target.exists():
        checks=[]
        if manifest_item is not None:checks.append(manifest_item)
        if spec_item is not None:checks.append(spec_item)
        if cp.exists():checks.append(json.loads(cp.read_text()))
        if staged.exists():checks.append(json.loads(staged.read_text()))
        if not checks:raise RuntimeError(f'Master candidato sem metadados autenticáveis, não sobrescrever: {aid}')
        info=qc(target)
        for row in checks:
            if row.get('script_sha256')!=digest or row.get('sha256')!=info['sha256'] or row.get('voice')!=VOICE or row.get('version')!=VERSION:
                raise RuntimeError(f'Checkpoint/manifesto divergente; não sobrescrever: {aid}')
        tokens=tokenize(text);intents=sorted(set(n3.prosody(v)[0] for k,v in tokens if k=='text'))
        row=dict(id=aid,title=item['title'],url=f'./audio/n3/{aid}.mp3?v={VERSION}',duration=f"{round(info['duration_seconds']/60,1)} min",voice=VOICE,profile='N3-C Natural',version=VERSION,pronunciation_dictionary=True,intents=intents,script_sha256=digest,human_validation='PENDING_HUMAN',**info)
        atomic_json(cp,row); staged.unlink(missing_ok=True)
        print(f'REUSE verified master {aid}',flush=True);return row
    if manifest_item is not None or spec_item is not None:
        raise RuntimeError(f'Manifesto referencia master ausente, não regravar automaticamente: {aid}')
    if cp.exists():raise RuntimeError(f'Checkpoint final sem master, intervenção explícita necessária: {aid}')
    tokens=tokenize(text); tasks={}; seq=[]; intents=[]
    for kind,value in tokens:
        if kind=='pause':seq.append(('pause',value,0));continue
        it,rate,pitch,pause=n3.prosody(value); intents.append(it)
        h=sha((digest+'|'+rate+'|'+pitch+'|'+value).encode())[:20]; path=ck/(h+'.mp3')
        if path not in tasks:tasks[path]=part(value,rate,pitch,path,sem)
        seq.append(('audio',path,pause))
    await asyncio.gather(*tasks.values())
    def master():
        # Preserve N3 semantics; no music, no artificially extended duration.
        a=AudioSegment.silent(150,frame_rate=24000)
        for kind,value,pause in seq:
            if kind=='pause':a+=AudioSegment.silent(value,frame_rate=24000)
            else:
                a+=AudioSegment.from_file(value,format='mp3')
                if pause:a+=AudioSegment.silent(pause,frame_rate=24000)
        a+=AudioSegment.silent(280,frame_rate=24000)
        pcm=ck/'assembled.wav'; compressed=ck/'compressed.wav'
        a.export(pcm,format='wav').close()
        subprocess.run(['ffmpeg','-v','error','-y','-i',str(pcm),'-af','acompressor=threshold=0.1:ratio=2:attack=8:release=70','-c:a','pcm_s24le',str(compressed)],check=True)
        a=AudioSegment.from_file(compressed);a=a.apply_gain(n3.TARGET-a.dBFS)
        # 0.3dB cushion for MP3 encode; true master peak verified after final encoding.
        if a.max_dBFS>-1.5:a=a.apply_gain(-1.5-a.max_dBFS)
        tmp=ck/(aid+'-master.mp3');a.export(tmp,format='mp3',bitrate='128k',parameters=['-ac','1','-ar','44100']).close()
        info=qc(tmp); row=dict(id=aid,title=item['title'],url=f'./audio/n3/{aid}.mp3?v={VERSION}',duration=f"{round(info['duration_seconds']/60,1)} min",voice=VOICE,profile='N3-C Natural',version=VERSION,pronunciation_dictionary=True,intents=sorted(set(intents)),script_sha256=digest,human_validation='PENDING_HUMAN',**info)
        atomic_json(staged,row);os.replace(tmp,target);atomic_json(cp,row);staged.unlink(missing_ok=True);pcm.unlink(missing_ok=True);compressed.unlink(missing_ok=True)
        return row
    return await asyncio.to_thread(master)

async def main(args):
    src=json.loads(args.scripts.read_text(encoding='utf-8')); items=src['items'] if isinstance(src,dict) else src
    if len(items)!=30 or set(x['id'] for x in items)!=EXPECTED:raise ValueError('Roteiros finais devem conter exatamente PR-011..040')
    if any(not x.get('script','').strip() or not x.get('title','').strip() for x in items):raise ValueError('Roteiro ou título vazio')
    old=json.loads(MAN.read_text()); oldspec=json.loads(SPEC.read_text()); base={i:sha((OUT/(i+'.mp3')).read_bytes()) for i in BASE_IDS}
    if not BASE_IDS<=set(old['items']):raise ValueError('Manifesto baseline incompleto')
    if base!=BASE_HASHES:raise RuntimeError('Um ou mais masters históricos diferem do baseline auditado')
    canonical={r['id']:r for r in oldspec['tracks']}
    work=args.checkpoints.resolve();work.mkdir(parents=True,exist_ok=True); baseline=work/'baseline.json'
    if baseline.exists() and json.loads(baseline.read_text())!=base:raise RuntimeError('Masters baseline divergentes')
    if not baseline.exists():atomic_json(baseline,base)
    if args.system_ca:edge_tts.communicate.SSL_CTX=ssl.create_default_context(cafile=str(args.system_ca))
    sem=asyncio.Semaphore(min(4,max(1,args.concurrency))); rows=[]
    for item in sorted(items,key=lambda x:x['id']):
        row=await render(item,work,sem,old['items'].get(item['id']),canonical.get(item['id']));rows.append(row);print(f"QC PASS {row['id']} {row['duration_seconds']:.1f}s peak={row['peak_dbfs']:.2f}dBFS",flush=True)
        # Manifest checkpoints are whole-file atomic; published baseline rows kept unchanged.
        manifest={**old,'version':VERSION,'items':{**old['items'],**{r['id']:{k:r[k] for k in ('url','duration','duration_seconds','voice','profile','version','script_sha256','sha256','human_validation')} for r in rows}}}
        atomic_json(MAN,manifest)
        canonical.update({r['id']:r for r in rows});atomic_json(SPEC,{**oldspec,'version':VERSION,'tracks':[canonical[i] for i in sorted(canonical)]})
    if base!={i:sha((OUT/(i+'.mp3')).read_bytes()) for i in BASE_IDS}:raise RuntimeError('Masters baseline alterados')
    print('PASS técnico: 40/40 masters, 10/10 baseline byte-idêntico; escuta humana PENDENTE.')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('scripts',type=Path);p.add_argument('--checkpoints',type=Path,required=True);p.add_argument('--concurrency',type=int,default=4);p.add_argument('--system-ca',type=Path);asyncio.run(main(p.parse_args()))
