#!/usr/bin/env python3
"""Generate ClinicBridge phrase and patient-response MP3s from www/index.html.

Install with: python -m pip install edge-tts
"""
import asyncio
import json
import re
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / "www" / "index.html"
AUDIO_ROOT = ROOT / "www" / "audio"
VOICES = {
    "es": "es-US-PalomaNeural",
    "zh": "zh-CN-XiaoxiaoNeural",
    "vi": "vi-VN-HoaiMyNeural",
    "ar": "ar-SA-ZariyahNeural",
    "tl": "fil-PH-BlessicaNeural",
    "fr": "fr-FR-DeniseNeural",
    "pt": "pt-BR-FranciscaNeural",
    "ru": "ru-RU-SvetlanaNeural",
    "ko": "ko-KR-SunHiNeural",
    "hi": "hi-IN-SwaraNeural",
}


RUSSIAN_NUMBERS = ("ноль", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять", "десять")
RUSSIAN_BACKUP = "ru-RU-DmitryNeural"


def pain_text(data, lang, number):
    label = data["pain"][lang][number]
    if lang == "ru":
        amount = RUSSIAN_NUMBERS[number].capitalize()
        description = label if label.endswith(" боль") else label + " боль"
        return f"{amount}. Боли нет." if not number else f"{amount}. {description}."
    return f"{number}, {label}"


def load_catalog():
    html = INDEX.read_text(encoding="utf-8")
    match = re.search(
        r'<script\s+type="application/json"\s+id="phrase-data">\s*(.*?)\s*</script>',
        html,
        re.DOTALL,
    )
    if not match:
        raise RuntimeError("Could not find #phrase-data JSON in www/index.html")
    data = json.loads(match.group(1))
    if data.get("languages") != list(VOICES):
        raise ValueError("PHRASE_DATA language list does not match VOICES in generate_audio.py")
    entries = data.get("phrases", []) + data.get("responses", [])
    for number in range(11):
        entries.append({"id": f"pain_{number}", "en": str(number),
                        "t": {lang: pain_text(data, lang, number) for lang in VOICES}})
    for name, labels in data["body"].items():
        entries.append({"id": "body_" + name.replace(" ", "_"), "en": name, "t": labels})
    if len(entries) != 42:
        raise ValueError("Expected 42 audio clips per language")
    ids = [item.get("id") for item in entries]
    if any(not item_id for item_id in ids) or len(ids) != len(set(ids)):
        raise ValueError("Phrase IDs must be present and unique")
    for item in entries:
        if not item.get("en") or any(not item.get("t", {}).get(code) for code in VOICES):
            raise ValueError(f"Missing English or translation for {item.get('id')}")
    return entries


async def generate_one(path: Path, text: str, voice: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    last_error = None
    for attempt in range(1, 4):  # initial try plus two retries
        try:
            communicate = edge_tts.Communicate(
                text=text, voice=voice, rate="-3%", volume="+0%", pitch="+0Hz"
            )
            partial = path.with_suffix(".part")
            await asyncio.wait_for(communicate.save(str(partial)), timeout=20)
            if partial.stat().st_size < 256:
                raise ValueError("Empty recording")
            partial.replace(path)
            return True
        except Exception as exc:
            last_error = exc
            print(f"  Attempt {attempt}/3 failed for {path.name}: {exc}", flush=True)
            path.with_suffix(".part").unlink(missing_ok=True)
            # Keep the same locale and the same words if the primary voice disconnects.
            if voice == RUSSIAN_BACKUP:
                break
            if voice == VOICES["ru"]:
                voice = RUSSIAN_BACKUP
                print(f"  Retrying in Russian with {voice}", flush=True)
            if attempt < 3:
                await asyncio.sleep(attempt * 2)
    print(
        f"  WARNING: audio unavailable for {path}; fallback required: {last_error}",
        flush=True,
    )
    return False


async def main():
    entries = load_catalog()
    total = len(entries) * len(VOICES)
    completed = skipped = failed = 0

    async def language(code, voice):
        nonlocal completed, skipped, failed
        local_russian = False
        for item in entries:
            path = AUDIO_ROOT / code / f"{item['id']}.mp3"
            if path.is_file() and path.stat().st_size > 0:
                skipped += 1
                print(f"[{completed + skipped + failed}/{total}] SKIP {code}/{path.name}", flush=True)
                continue
            if local_russian:
                skipped += 1
                continue
            done = completed + skipped + failed + 1
            print(f"[{done}/{total}] Creating {code}/{path.name} ({voice})", flush=True)
            if await generate_one(path, item["t"][code], voice):
                completed += 1
            else:
                failed += 1
                if code == "ru":
                    print("Both cloud voices unavailable. Deferring remaining Russian clips to Piper.")
                    local_russian = True

    # Limit parallelism to avoid overwhelming the speech service.
    semaphore = asyncio.Semaphore(3)

    async def render(code, voice):
        async with semaphore:
            await language(code, voice)

    await asyncio.gather(*(render(code, voice) for code, voice in VOICES.items()))
    print(
        f"Audio generation finished: {completed} created, {skipped} skipped, {failed} unavailable.",
        flush=True,
    )


if __name__ == "__main__":
    asyncio.run(main())
