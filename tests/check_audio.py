"""Check offline catalog coverage and verify the signed bundle contains identical MP3s."""
from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from generate_audio import AUDIO_ROOT, VOICES, load_catalog

entries = load_catalog()
files = [AUDIO_ROOT / lang / (entry['id'] + '.mp3') for lang in VOICES for entry in entries]
missing = [str(p) for p in files if not p.exists() or p.stat().st_size < 256]
if missing:
    raise SystemExit(f'Missing or empty audio ({len(missing)}): {missing[:8]}')
if len(sys.argv) > 1:
    with zipfile.ZipFile(sys.argv[1]) as bundle:
        for p in files:
            if bundle.read('base/assets/public/audio/' + p.relative_to(AUDIO_ROOT).as_posix()) != p.read_bytes():
                raise SystemExit(f'Audio mismatch: {p.name}')
print(f'PASS — all {len(files)} offline recordings present')
