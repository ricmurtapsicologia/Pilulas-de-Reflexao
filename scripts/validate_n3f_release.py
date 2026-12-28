"""Read-only integrity and provenance gate for the female voice release."""
from pathlib import Path
import hashlib,json,re,subprocess,math
from array import array
R=Path(__file__).resolve().parents[1]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
baseline=json.loads((R/'audio/n3-baseline-sha256-v412.json').read_text())
assert len(baseline)==42
assert all(sha(R/k)==v for k,v in baseline.items()),'male N3 baseline changed'
catalog=json.loads((R/'data/pilulas.json').read_text())
ids={x['id'] for x in catalog['items']}
assert len(ids)==40
mf=json.loads((R/'data/audio-v5-feminina.json').read_text());entries=mf['items']
assert set(entries)==ids
spec=json.loads((R/'audio/n3f/audio-spec.json').read_text());tracks={x['id']:x for x in spec['tracks']}
assert set(tracks)==ids and len(spec['tracks'])==40
# The first ten retain the historical narration scripts; the other 30 use approved editorial scripts.
combined='\n\n---\n\n'.join((R/'content/audio/scripts'/f).read_text(encoding='utf-8') for f in ['pr-001-pr-005.md','pr-006-pr-010.md'])
old={}
for m in re.finditer(r'^## (PR-\d{3}) — (.+?)\n(?P<body>.*?)(?=^---\s*$|\Z)',combined,re.M|re.S):
 s=re.search(r'^### Script\s*\n(?P<script>.*)$',m.group('body'),re.M|re.S)
 assert s
 old[m.group(1).lower()]=s.group('script').strip()
new={x['id']:x['script'] for x in json.loads((R/'content/audio/roteiros-n3-v4.json').read_text())}
scripts={**old,**new}
assert set(scripts)==ids and len(old)==10 and len(new)==30
hashes=set()
for id,m in entries.items():
 assert m['voice']=='pt-BR-FranciscaNeural'
 assert m['url'].split('?')[0].removeprefix('./')==f'audio/n3f/{id}.mp3'
 assert m['script_sha256']==hashlib.sha256(scripts[id].encode()).hexdigest(),f'script changed {id}'
 f=R/f'audio/n3f/{id}.mp3';h=sha(f)
 assert h==m['sha256'] and h not in hashes and h!=baseline[f'audio/n3/{id}.mp3']
 qc=tracks[id]
 assert qc['sha256']==h and qc['script_sha256']==m['script_sha256'] and qc['voice']==m['voice']
 assert abs(qc['integrated_lufs']+18)<=1 and qc['true_peak_dbtp']<=-1.2 and qc['clip_samples']==0
 hashes.add(h)
 info=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=codec_name,sample_rate,channels,bit_rate,duration','-of','json',str(f)]))['streams'][0]
 assert info['codec_name']=='mp3' and info['channels']==1 and int(info['sample_rate'])==44100 and int(info['bit_rate'])==128000
 assert abs(float(info['duration'])-float(m['duration_seconds']))<.15
 samples=array('f');samples.frombytes(subprocess.check_output(['ffmpeg','-v','error','-xerror','-i',str(f),'-f','f32le','-c:a','pcm_f32le','pipe:1']))
 peak=max(map(abs,samples));assert peak<1 and 20*math.log10(peak)<=-1.2,f'peak {id}'
print('PASS: 40/40 new female masters, voice/profile, script SHA, audio SHA, decode, duration, format and peak; 40/40 male masters and manifests unchanged.')
