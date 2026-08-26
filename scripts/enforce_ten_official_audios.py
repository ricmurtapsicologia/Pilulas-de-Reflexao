from __future__ import annotations

import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CATALOG=ROOT/'data/pilulas.json'
AUDIO=ROOT/'data/audio-v3.json'

catalog=json.loads(CATALOG.read_text(encoding='utf-8'))
manifest=json.loads(AUDIO.read_text(encoding='utf-8'))
items=manifest.get('items',{})
expected=[f'pr-{i:03d}' for i in range(1,11)]
if sorted(items)!=expected:
    raise SystemExit(f'Manifesto precisa conter exatamente PR-001..PR-010; encontrado {sorted(items)}')

catalog_items=catalog.get('items',[])
if not isinstance(catalog_items,list):
    raise SystemExit('data/pilulas.json não contém uma lista válida em items')

changed=0
for item in catalog_items:
    if not isinstance(item,dict):
        continue
    if 'audioUrl' in item:
        item.pop('audioUrl',None)
        changed+=1
    item.pop('audioVersion',None)

CATALOG.write_text(json.dumps(catalog,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(f'Removidas {changed} referências legadas. Os 10 áudios oficiais vêm exclusivamente de data/audio-v3.json.')
