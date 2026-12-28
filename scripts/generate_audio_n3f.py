"""N3F conversational Francisca Neural: new isolated masters from approved scripts.
No edits to masculine audio/n3, data/audio-v4.json or editorial scripts.
On partial commit, masters with matching voice, version, source and media SHA are reused after independent QC.
"""
from __future__ import annotations
import argparse, asyncio, hashlib, json, re, ssl, subprocess, tempfile, os, math, shutil
from pathlib import Path
from array import array
import edge_tts
import edge_tts.communicate
from pydub import AudioSegment
import generate_audio_n3 as n3

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'audio/n3f';MAN=ROOT/'data/audio-v5-feminina.json';SPEC=OUT/'audio-spec.json'
SCRIPTS=ROOT/'content/audio/roteiros-n3-v4.json'
VERSION='n3f-20261228';VOICE='pt-BR-FranciscaNeural';PROFILE='N3-F Natural Feminina Conversacional'
EXPECTED={f'pr-{n:03d}' for n in range(1,41)}
TARGET=-18.0; TARGET_TP=-1.5
MALE_BASELINE={'audio/n3/pr-001.mp3': 'a90e0981a6fcaff87be0c596943034a5bede0ce5d185e64106a1d2b6f215ba88', 'audio/n3/pr-002.mp3': '81726f7d84dba4396cd27001c5c70e5ee0e3c1fea55252f977bde9fd647d9fb3', 'audio/n3/pr-003.mp3': '3b1ef94ec7c42c45aba6bc670a2c7e00fa75ff7b612254aca341007732df0bf9', 'audio/n3/pr-004.mp3': 'e98b6ec9d2b0532d1a518bfc38cab449b5b357775ca0763e6bb47af5fbd63794', 'audio/n3/pr-005.mp3': 'd1c6db100b1ba371914aa234ec8481a2d80c7d14733dcbac8ed9a307adc5a14e', 'audio/n3/pr-006.mp3': 'bb6c5cf535fa1625d23ca7abe4d79c64b2e17188b7c6fc91cf0948b41b29058f', 'audio/n3/pr-007.mp3': 'a9b597f57c7f15b8de34313d17fcf28ecb5b1347919e4847b78cf24173137ace', 'audio/n3/pr-008.mp3': '4830c8b9f315228f7788b8d6f9d5fa655c61feb860fab24b8ccf77882ab8a0fc', 'audio/n3/pr-009.mp3': '0de96e33e1cfe3345d11d6abe3971b773fb53dea6c37f877b336142c34088d66', 'audio/n3/pr-010.mp3': 'd007f6febafa63f44672e1f715ff12593c34294283ddaee1315e83fb3b140b93', 'audio/n3/pr-011.mp3': '1bc3c2e4d65da7d2943954cf55d4b3446c9823b82162faf7ebd9f71989c98a20', 'audio/n3/pr-012.mp3': '08d4bb1669fa251711be05dc81fe49ba60f6a95e1a9fd5aab43bf7dc2eea983e', 'audio/n3/pr-013.mp3': 'cd14f18ee14fb9e2c110770c35e32e454ca5810c8246491e96257f53d7aad267', 'audio/n3/pr-014.mp3': 'ae605846fe8941f13508df7acb4a1efc902ca128f4200d423b42dcdec4142bd4', 'audio/n3/pr-015.mp3': 'bea0155fc6e598ad556dc217b7759cb69c61d39fd20588ef9445776b76b1bf3f', 'audio/n3/pr-016.mp3': '9e16e84dec08b3e8a7906486bfb7354bc4df9d696e3750c280bcc65b40e6d724', 'audio/n3/pr-017.mp3': '85c1b3581258eca4175e1f1c9f0a7beadc65e60fa33ab59e41f06cfe04238a52', 'audio/n3/pr-018.mp3': '9d8ffc66d2182c6af6b8a6127086b71bd4637e39be12f54741464b536831524e', 'audio/n3/pr-019.mp3': '7784f2cfe687dac19f56f71af21a00360f3d5a70b49f4147fcc420cb5f5e3e3f', 'audio/n3/pr-020.mp3': '88558f74fea688dfd030a7d0fed17a08ec621e7a631cd59b4d5000db81594bb1', 'audio/n3/pr-021.mp3': '086ee5227a420f7294d58a2634b02e6ba218f050a8f444a2795b406d9bb47f16', 'audio/n3/pr-022.mp3': '6ffa0aab9f85526e380a2254a8288d5d07d08b55e90c8d7f08cfde35e8096088', 'audio/n3/pr-023.mp3': 'e9190888ee0a3c8e3aba328faf66a7e96735814d5d4c7147611bc4936f8343f4', 'audio/n3/pr-024.mp3': 'fe7e30de8a268da40ef5f88342358543bbe57878ccc8ff41c7a0e6a3353072d0', 'audio/n3/pr-025.mp3': 'a53f91ef9ac9b8c78384b66d55de1b3518363366e4a6510c0a7bffa5b150aa16', 'audio/n3/pr-026.mp3': '15ed95d66f7f23300c0ad576de8b663bad2bc1ed5ebd5bf42267bfc08a0b6ecb', 'audio/n3/pr-027.mp3': 'b14a09556ee17863e8058c0c186754e592e9fb834fd5f730ee996ff1eb3cc6db', 'audio/n3/pr-028.mp3': 'b4c571ff18bac0e38cb0727c666e4e177bed5be06ecaa747fdc9127b160d9a71', 'audio/n3/pr-029.mp3': 'eb41e3413800ff84180dc0114008a6e0068bcc4a80d6370af267d3442920e1a5', 'audio/n3/pr-030.mp3': 'd4d256a52e8192e66bd7a3f0dfc2f498e0c84a1eafea53bc114cc13f843651ed', 'audio/n3/pr-031.mp3': '8793d20e861ff99919166f314fa19fd0cfe934188d062b23e6720542b5197a12', 'audio/n3/pr-032.mp3': '09a8139b2481b643bbb4f8f115f7e48fd1a291a539316a7feebe2570072d80dd', 'audio/n3/pr-033.mp3': '22f5e320fcf1515c3bfacbb108f78d1d07703ec9789d9eccc89fa087ed7278d8', 'audio/n3/pr-034.mp3': '66137a2f38680087cd739aa9c043cff797fd43c7afced172c0fbebf1110136ab', 'audio/n3/pr-035.mp3': '73d519544287f085af8664b2baad5138f914c1cf956c4f219661e256ca47109e', 'audio/n3/pr-036.mp3': 'edef53712b2bd8dba47ed2a85ec9c0c57ef2522fdc53d0ff85da47a6119e6b67', 'audio/n3/pr-037.mp3': 'ecbdb7db96d51e5dd23f722e2d1942d5642ca2b4fb53e7913763098e0cb99403', 'audio/n3/pr-038.mp3': '8f40460d4b3d307c0731137094c03064b7c7501eada756fabc5ef7415e772b66', 'audio/n3/pr-039.mp3': 'dfaf3be112678007d0d55121f01694b07125ac317048d0eae9e9b19d1675767b', 'audio/n3/pr-040.mp3': '42af2265504832eae6341d14bb213d440450b33ecd5a194a5063a8e869fda6fe', 'data/audio-v4.json': 'd9570e21204c8317e70127acf90af19e7e342c25a9120084cd2d85d7f02dc72c', 'audio/n3/audio-spec.json': '32312b11f911bcb745492ec6ea64830c785e3afc5b33f5733e9ab4df9048edb5'}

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
            tokens.append(('pause',round(pause*0.88)))
        else: tokens.extend(('text',u) for u in n3.units(c))
    stripped=re.sub(r'\[(?:pausa curta|pausa)\]',' ',script,flags=re.I)
    if n3.tok(' '.join(str(v) for k,v in tokens if k=='text'))!=n3.tok(stripped):raise ValueError('Divergência lexical nos tokens')
    return tokens

def prosody(text):
    intent,rate,pitch,pause=n3.prosody(text)
    return intent,f'{int(rate[:-1])+4:+d}%',f'{int(pitch[:-2])+2:+d}Hz',round(pause*0.88)

def measure_loudness(path):
    p=subprocess.run(['ffmpeg','-hide_banner','-nostdin','-i',str(path),'-af',f'loudnorm=I={TARGET}:TP={TARGET_TP}:LRA=7:print_format=json','-f','null','-'],capture_output=True,text=True,check=True)
    return json.loads(re.search(r'\{\s*"input_i".*?\}',p.stderr,re.S).group(0))

def qc(path,enforce_levels=True):
    stream=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=codec_name,channels,sample_rate,duration,bit_rate','-of','json',str(path)]))['streams'][0]
    data=subprocess.check_output(['ffmpeg','-v','error','-i',str(path),'-f','f32le','-c:a','pcm_f32le','pipe:1'])
    samples=array('f');samples.frombytes(data); clips=sum(abs(x)>=1 for x in samples);peak=max(map(abs,samples),default=0)
    peak_db=20*math.log10(max(peak,1e-12)); rms_db=10*math.log10(max(sum(x*x for x in samples)/len(samples),1e-24))
    loud=measure_loudness(path); lufs=float(loud['input_i']);tp=float(loud['input_tp']);lra=float(loud['input_lra'])
    if stream['codec_name']!='mp3' or int(stream['sample_rate'])!=44100 or stream['channels']!=1 or int(stream['bit_rate'])!=128000 or float(stream['duration'])<=0 or (enforce_levels and (clips or peak_db>-1.2 or tp>-1.2 or abs(lufs-TARGET)>1)):
        raise ValueError(f'QC falhou {path.name}: peak={peak_db:.2f}, TP={tp}, LUFS={lufs}, clips={clips}, {stream}')
    return dict(duration_seconds=round(float(stream['duration']),3),sample_rate=44100,channels=1,bit_rate=128000,codec='mp3',peak_dbfs=round(peak_db,3),rms_dbfs=round(rms_db,3),integrated_lufs=lufs,true_peak_dbtp=tp,lra=lra,clip_samples=clips,sha256=sha(path.read_bytes()))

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
        tokens=tokenize(text);intents=sorted(set(prosody(v)[0] for k,v in tokens if k=='text'))
        row=dict(id=aid,title=item['title'],url=f'./audio/n3f/{aid}.mp3?v={VERSION}',duration=f"{round(info['duration_seconds']/60,1)} min",voice=VOICE,profile=PROFILE,version=VERSION,pronunciation_dictionary=True,intents=intents,script_sha256=digest,human_validation='PENDING_HUMAN',**info)
        if spec_item and 'extra_headroom_db' in spec_item:row['extra_headroom_db']=spec_item['extra_headroom_db']
        atomic_json(cp,row); staged.unlink(missing_ok=True)
        print(f'REUSE verified master {aid}',flush=True);return row
    if manifest_item is not None or spec_item is not None:
        raise RuntimeError(f'Manifesto referencia master ausente, não regravar automaticamente: {aid}')
    if cp.exists():raise RuntimeError(f'Checkpoint final sem master, intervenção explícita necessária: {aid}')
    tokens=tokenize(text); tasks={}; seq=[]; intents=[]
    for kind,value in tokens:
        if kind=='pause':seq.append(('pause',value,0));continue
        it,rate,pitch,pause=prosody(value); intents.append(it)
        h=sha((digest+'|'+VOICE+'|'+VERSION+'|'+rate+'|'+pitch+'|'+value).encode())[:20]; path=ck/(h+'.mp3')
        if path not in tasks:tasks[path]=part(value,rate,pitch,path,sem)
        seq.append(('audio',path,pause))
    await asyncio.gather(*tasks.values())
    def master():
        # No music; no text changes; approved conversational direction only.
        a=AudioSegment.silent(150,frame_rate=24000)
        for kind,value,pause in seq:
            if kind=='pause':a+=AudioSegment.silent(value,frame_rate=24000)
            else:
                a+=AudioSegment.from_file(value,format='mp3')
                if pause:a+=AudioSegment.silent(pause,frame_rate=24000)
        a+=AudioSegment.silent(280,frame_rate=24000)
        pcm=ck/'assembled.wav';a.export(pcm,format='wav').close()
        filt=f'loudnorm=I={TARGET:g}:TP={TARGET_TP}:LRA=7'
        tmp=ck/(aid+'-master.mp3')
        def encode(filter_):
            subprocess.run(['ffmpeg','-v','error','-y','-i',str(pcm),'-af',filter_,'-ac','1','-ar','44100','-c:a','libmp3lame','-b:a','128k',str(tmp)],check=True)
        encode(filt)
        first=qc(tmp,enforce_levels=False);headroom=0.0
        peak=max(first['peak_dbfs'],first['true_peak_dbtp'])
        if peak>-1.2 or first['clip_samples']:
            # One correction, from pre-encoded PCM; never re-synthesize or transcode MP3.
            headroom=min(0.0,round(-1.5-peak-0.05,3))
            encode(f'{filt},volume={headroom}dB')
            print(f'HEADROOM CORRECTION {aid}: {headroom:.3f} dB',flush=True)
        info=qc(tmp);info['extra_headroom_db']=headroom
        row=dict(id=aid,title=item['title'],url=f'./audio/n3f/{aid}.mp3?v={VERSION}',duration=f"{round(info['duration_seconds']/60,1)} min",voice=VOICE,profile=PROFILE,version=VERSION,pronunciation_dictionary=True,intents=sorted(set(intents)),script_sha256=digest,human_validation='PENDING_HUMAN',**info)
        atomic_json(staged,row)
        # Copy across filesystem boundary, then atomic rename inside output directory.
        fd,name=tempfile.mkstemp(dir=OUT,prefix='.'+aid+'-',suffix='.tmp');os.close(fd)
        try:
            shutil.copyfile(tmp,name)
            if sha(Path(name).read_bytes())!=info['sha256']:raise RuntimeError('Cópia divergente')
            os.replace(name,target)
        finally:Path(name).unlink(missing_ok=True)
        atomic_json(cp,row);staged.unlink(missing_ok=True);pcm.unlink(missing_ok=True);tmp.unlink(missing_ok=True)
        return row
    return await asyncio.to_thread(master)

def verify_male():
    paths={str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in sorted((ROOT/'audio/n3').glob('pr-*.mp3'))}
    for rel in ('data/audio-v4.json','audio/n3/audio-spec.json'):paths[rel]=sha((ROOT/rel).read_bytes())
    if paths!=MALE_BASELINE:raise RuntimeError('Masters ou manifesto masculinos diferem do baseline auditado; não prosseguir')

def load_scripts(path=SCRIPTS):
    src=json.loads(path.read_text(encoding='utf-8'));extra=src['items'] if isinstance(src,dict) else src
    items=n3.extract_scripts()+extra
    if len(items)!=40 or set(x['id'] for x in items)!=EXPECTED:raise ValueError('Roteiros devem conter exatamente PR-001..040')
    for x in items:
        if not x.get('script','').strip() or not x.get('title','').strip():raise ValueError(f'Roteiro/título vazio {x["id"]}')
        tokenize(x['script'])
    return sorted(items,key=lambda x:x['id'])

async def main(args):
    verify_male(); items=load_scripts(args.scripts); OUT.mkdir(parents=True,exist_ok=True)
    old=json.loads(MAN.read_text()) if MAN.exists() else dict(version=VERSION,provider='edge-tts',voice=VOICE,profile=PROFILE,pronunciation_dictionary=True,items={})
    oldspec=json.loads(SPEC.read_text()) if SPEC.exists() else dict(version=VERSION,voice=VOICE,profile=PROFILE,pronunciation_dictionary=True,ambient_audio=False,explicit_pause_policy='[pausa curta]=458ms; [pausa]=836ms',prosody='N3 semantic-intent + rate+4pp + pitch+2Hz + all pauses ×0.88',target_lufs=TARGET,target_true_peak_dbtp=TARGET_TP,target_lra=7,format='MP3 128 kbps, mono, 44.1 kHz',tracks=[])
    if old.get('version')!=VERSION or old.get('voice')!=VOICE or oldspec.get('version')!=VERSION or oldspec.get('voice')!=VOICE:raise ValueError('Manifesto/especificação incompatível')
    canonical={r['id']:r for r in oldspec['tracks']}
    if not set(old['items'])<=EXPECTED or not set(canonical)<=EXPECTED:raise ValueError('IDs estranhos no manifesto')
    work=args.checkpoints.resolve();work.mkdir(parents=True,exist_ok=True)
    if args.system_ca:edge_tts.communicate.SSL_CTX=ssl.create_default_context(cafile=str(args.system_ca))
    sem=asyncio.Semaphore(min(4,max(1,args.concurrency)));rows=[];new_count=0
    try:
        for item in items:
            aid=item['id'];had=(OUT/(aid+'.mp3')).exists()
            if not had and args.limit and new_count>=args.limit:break
            row=await render(item,work,sem,old['items'].get(aid),canonical.get(aid));rows.append(row)
            if not had:new_count+=1
            print(f"QC PASS {aid} {row['duration_seconds']:.1f}s peak={row['peak_dbfs']:.2f}dBFS TP={row['true_peak_dbtp']:.2f}dBTP LUFS={row['integrated_lufs']:.2f}",flush=True)
            manifest={**old,'items':{**old['items'],**{r['id']:{k:r[k] for k in ('url','duration','duration_seconds','voice','profile','version','script_sha256','sha256','human_validation')} for r in rows}}}
            atomic_json(MAN,manifest);canonical.update({r['id']:r for r in rows});atomic_json(SPEC,{**oldspec,'tracks':[canonical[i] for i in sorted(canonical)]})
        count=len(json.loads(MAN.read_text())['items']);print(f'PASS técnico parcial: {count}/40; gerados {new_count}; revisão humana PENDENTE.')
        if not args.limit and count!=40:raise RuntimeError('Lote incompleto')
    finally:verify_male()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--scripts',type=Path,default=SCRIPTS);p.add_argument('--checkpoints',type=Path,required=True);p.add_argument('--concurrency',type=int,default=4);p.add_argument('--system-ca',type=Path);p.add_argument('--limit',type=int,default=0,help='No máximo N novos arquivos; zero = 40 completos.');asyncio.run(main(p.parse_args()))
