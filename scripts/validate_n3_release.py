"""Read-only integrity gate for versioned narration, never synthesises or pushes."""
import argparse, json, subprocess, pathlib, hashlib, re
root=pathlib.Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser()
p.add_argument('--require-complete',action='store_true')
args=p.parse_args()
catalog=json.loads((root/'data/pilulas.json').read_text())
manifest=json.loads((root/'data/audio-v4.json').read_text())
ids={i['id'] for i in catalog['items']}
entries=manifest['items']
assert set(entries) <= ids, 'unknown audio IDs'
assert {f'pr-{i:03d}' for i in range(1,11)} <= set(entries), 'missing baseline masters'
if args.require_complete:
    assert len(ids)==40 and set(entries)==ids, 'incomplete release: need 40 audios'
hashes=set()
for id,m in entries.items():
    assert re.fullmatch(r'pr-\d{3}',id)
    expected='audio/n3/'+id+'.mp3'
    assert m['url'].split('?')[0].removeprefix('./')==expected
    assert m['voice']=='pt-BR-AntonioNeural'
    f=root/expected
    b=f.read_bytes()
    sha=hashlib.sha256(b).hexdigest()
    assert sha not in hashes, 'duplicate master '+id
    hashes.add(sha)
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=channels,sample_rate,codec_name,duration','-of','json',str(f)],text=True))['streams'][0]
    assert info['codec_name']=='mp3' and info['channels']==1 and info['sample_rate']=='44100'
    assert abs(float(info['duration'])-float(m['duration_seconds']))<2, 'duration mismatch '+id
    subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(f),'-f','null','-'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
print(f'PASS: {len(entries)}/{len(ids)} masters N3 unique, decode, duration and format verified.')
