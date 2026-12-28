"""Read-only photo gate: unique licensed source and local bytes for every reflection."""
from pathlib import Path
import hashlib, json, re
R=Path(__file__).resolve().parents[1]
photos=R/'assets/photos'
catalog=json.loads((R/'data/pilulas.json').read_text(encoding='utf-8'))
items=json.loads((photos/'credits-v411.json').read_text(encoding='utf-8'))
expected={i['id'] for i in catalog['items']}|{'hero'}
assert len(expected)==41 and set(items)==expected
ids=set(); hashes=set()
for k,v in items.items():
    assert v['photo_id'] not in ids, 'duplicate licensed photo source: '+k
    ids.add(v['photo_id'])
    assert v['source'].startswith('https://www.pexels.com/photo/')
    assert re.search(r'-'+str(v['photo_id'])+r'/?$',v['source'])
    assert v['license']=='https://www.pexels.com/license/' and v['alt']
    p=photos/(k+'.webp'); data=p.read_bytes()
    assert data[:4]==b'RIFF' and data[8:12]==b'WEBP', 'invalid image '+k
    h=hashlib.sha256(data).hexdigest()
    assert h not in hashes, 'duplicate bytes '+k
    assert h==v['sha256'] and len(data)==v['bytes']
    assert len(data)<= (180000 if k=='hero' else 125000), 'oversized '+k
    hashes.add(h)
assert (photos/'hero-480.webp').is_file()
print(f'PASS: {len(ids)}/41 distinct licensed Pexels photo IDs, distinct WebP hashes, local paths and size limits.')
