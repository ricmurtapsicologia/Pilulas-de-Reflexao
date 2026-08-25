from __future__ import annotations

import asyncio
import json
import re
import shutil
from pathlib import Path

import edge_tts
from pydub import AudioSegment, effects

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_FILES = [
    ROOT / 'content/audio/scripts/pr-001-pr-005.md',
    ROOT / 'content/audio/scripts/pr-006-pr-010.md',
]
OUT = ROOT / 'audio/n2'
TMP = ROOT / '.tmp_audio_n2'
MANIFEST = ROOT / 'data/audio-v3.json'
SPEC = OUT / 'audio-spec.json'

VOICE = 'pt-BR-AntonioNeural'
OPENING_SILENCE_MS = 130
ENDING_SILENCE_MS = 240
TARGET_DBFS = -18.0
MAX_TURN_CHARS = 560
MAX_CONCURRENT_SYNTH = 4
SYNTH_TIMEOUT_SECONDS = 55
VERSION = 'n2-20260825'


def normalize_text(text: str) -> str:
    return re.sub(r'\s+', ' ', text or '').strip()


def split_turns(text: str) -> list[str]:
    text = normalize_text(text)
    sentences = re.findall(r'[^.!?]+[.!?]+|[^.!?]+$', text)
    turns: list[str] = []
    current = ''
    for sentence in (normalize_text(s) for s in sentences):
        if not sentence:
            continue
        candidate = f'{current} {sentence}'.strip()
        if current and len(candidate) > MAX_TURN_CHARS:
            turns.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        turns.append(current)
    return turns or ([text] if text else [])


def extract_scripts() -> list[dict]:
    combined = '\n\n---\n\n'.join(p.read_text(encoding='utf-8') for p in SCRIPT_FILES)
    pattern = re.compile(
        r'^## (PR-\d{3}) — (.+?)\n(?P<body>.*?)(?=^---\s*$|\Z)',
        re.M | re.S,
    )
    items = []
    for match in pattern.finditer(combined):
        pid = match.group(1).lower()
        number = int(pid.split('-')[1])
        if not 1 <= number <= 10:
            continue
        title = normalize_text(match.group(2))
        body = match.group('body')
        script_match = re.search(r'^### Script\s*\n(?P<script>.*)$', body, re.M | re.S)
        if not script_match:
            raise RuntimeError(f'Script não encontrado para {pid}')
        script = script_match.group('script').strip()
        items.append({'id': pid, 'title': title, 'script': script})
    items.sort(key=lambda x: x['id'])
    ids = [x['id'] for x in items]
    expected = [f'pr-{i:03d}' for i in range(1, 11)]
    if ids != expected:
        raise RuntimeError(f'Esperados PR-001..PR-010; encontrados: {ids}')
    return items


def build_tokens(script: str) -> list[tuple[str, str | int]]:
    # Direções editoriais não são narradas. As pausas explícitas viram silêncio real.
    script = re.sub(r'\[pausa curta\]', '\n[[PAUSE:430]]\n', script, flags=re.I)
    script = re.sub(r'\[pausa\]', '\n[[PAUSE:680]]\n', script, flags=re.I)
    script = re.sub(r'\[[^\]]+\]', ' ', script)
    chunks = re.split(r'(\[\[PAUSE:\d+\]\])', script)
    tokens: list[tuple[str, str | int]] = []
    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk:
            continue
        pause = re.fullmatch(r'\[\[PAUSE:(\d+)\]\]', chunk)
        if pause:
            tokens.append(('pause', int(pause.group(1))))
            continue
        for turn in split_turns(chunk):
            tokens.append(('text', turn))
    return tokens


def prosody(text: str, index: int) -> tuple[str, str, int]:
    rate = -4
    pitch = -1
    normalized = text.strip().lower()
    if text.rstrip().endswith('?'):
        rate += 2
        pitch += 2
    if normalized.startswith(('guarde', 'em resumo', 'pense', 'imagine', 'observe', 'por enquanto', 'agora', 'o ponto')):
        rate -= 2
    rate += (-1, 0, 1, 0)[index % 4]
    rate = max(-10, min(4, rate))
    pitch = max(-4, min(4, pitch))
    if text.rstrip().endswith('?'):
        pause = 560
    elif text.rstrip().endswith('!'):
        pause = 500
    else:
        pause = 520
    return f'{rate:+d}%', f'{pitch:+d}Hz', pause


async def synthesize(text: str, rate: str, pitch: str, output: Path, sem: asyncio.Semaphore) -> None:
    async with sem:
        for attempt in range(1, 4):
            try:
                communicate = edge_tts.Communicate(
                    text=text,
                    voice=VOICE,
                    rate=rate,
                    pitch=pitch,
                    volume='+0%',
                )
                await asyncio.wait_for(communicate.save(str(output)), timeout=SYNTH_TIMEOUT_SECONDS)
                return
            except Exception:
                if attempt == 3:
                    raise
                await asyncio.sleep(0.9 * attempt)


async def render(item: dict, sem: asyncio.Semaphore) -> dict:
    audio_id = item['id']
    tokens = build_tokens(item['script'])
    work = TMP / audio_id
    work.mkdir(parents=True, exist_ok=True)

    tasks = []
    sequence = []
    turn_index = 0
    for token_type, value in tokens:
        if token_type == 'pause':
            sequence.append(('pause', int(value), 0))
            continue
        text = str(value)
        rate, pitch, pause_ms = prosody(text, turn_index)
        part = work / f'{turn_index:03d}.mp3'
        sequence.append(('audio', part, pause_ms))
        tasks.append(synthesize(text, rate, pitch, part, sem))
        turn_index += 1

    await asyncio.gather(*tasks)

    merged = AudioSegment.silent(duration=OPENING_SILENCE_MS)
    for kind, value, pause_ms in sequence:
        if kind == 'pause':
            merged += AudioSegment.silent(duration=int(value))
        else:
            merged += AudioSegment.from_file(value, format='mp3')
            if pause_ms:
                merged += AudioSegment.silent(duration=pause_ms)
    merged += AudioSegment.silent(duration=ENDING_SILENCE_MS)

    merged = effects.compress_dynamic_range(
        merged,
        threshold=-20.0,
        ratio=2.0,
        attack=8.0,
        release=70.0,
    )
    if merged.dBFS != float('-inf'):
        merged = merged.apply_gain(TARGET_DBFS - merged.dBFS)
    if merged.max_dBFS > -1.2:
        merged = merged.apply_gain(-1.2 - merged.max_dBFS)

    target = OUT / f'{audio_id}.mp3'
    merged.export(target, format='mp3', bitrate='128k', parameters=['-ac', '1', '-ar', '44100'])
    seconds = round(len(merged) / 1000, 1)
    print(f'gerado: {target.relative_to(ROOT)} ({seconds}s)')
    return {
        'id': audio_id,
        'title': item['title'],
        'url': f'./audio/n2/{audio_id}.mp3?v={VERSION}',
        'duration': f'{round(seconds / 60, 1)} min',
        'duration_seconds': seconds,
        'voice': VOICE,
        'profile': 'Sono em Dia / Ampulheta N2',
        'version': VERSION,
    }


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    items = extract_scripts()
    sem = asyncio.Semaphore(MAX_CONCURRENT_SYNTH)
    rendered = []
    for item in items:
        rendered.append(await render(item, sem))

    if len(rendered) != 10:
        raise RuntimeError(f'Quantidade inválida: {len(rendered)}; esperado 10')

    manifest = {
        'version': VERSION,
        'provider': 'edge-tts',
        'voice': VOICE,
        'profile': 'Padrão Sonoro Clínico Richelmy Murta — Sono em Dia / Ampulheta N2',
        'items': {
            row['id']: {
                'url': row['url'],
                'duration': row['duration'],
                'duration_seconds': row['duration_seconds'],
                'voice': row['voice'],
                'profile': row['profile'],
                'version': row['version'],
            }
            for row in rendered
        },
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    SPEC.write_text(json.dumps({
        'voice': VOICE,
        'profile': 'Sono em Dia / Ampulheta N2',
        'opening_silence_ms': OPENING_SILENCE_MS,
        'ending_silence_ms': ENDING_SILENCE_MS,
        'target_dbfs': TARGET_DBFS,
        'peak_ceiling_dbfs': -1.2,
        'compression': {'threshold_db': -20.0, 'ratio': 2.0, 'attack_ms': 8.0, 'release_ms': 70.0},
        'format': 'MP3 128 kbps, mono, 44.1 kHz',
        'tracks': rendered,
    }, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    produced = sorted(p.stem for p in OUT.glob('pr-*.mp3'))
    expected = [f'pr-{i:03d}' for i in range(1, 11)]
    if produced != expected:
        raise RuntimeError(f'Arquivos finais inválidos: {produced}')

    shutil.rmtree(TMP, ignore_errors=True)
    print('Concluído: 10/10 áudios oficiais no perfil N2.')


if __name__ == '__main__':
    asyncio.run(main())
