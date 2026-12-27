"""Complete missing Russian recordings locally with Piper. No voice model enters the AAB."""
from pathlib import Path
import tempfile
import time

import lameenc
from piper_tts import PiperVoice
from piper_tts.download_voices import download_voice
from generate_audio import AUDIO_ROOT, load_catalog

MODEL = "ru_RU-denis-medium"


def render(voice, text, path):
    encoder = lameenc.Encoder()
    encoder.set_bit_rate(80)
    encoder.set_channels(1)
    encoder.set_in_sample_rate(voice.config.sample_rate)
    encoder.set_quality(2)
    pcm = b"".join(chunk.audio_int16_bytes for chunk in voice.synthesize(text))
    if len(pcm) < 2048:
        raise ValueError(f"Empty synthesis for {path}")
    mp3 = encoder.encode(pcm) + encoder.flush()
    temp = path.with_suffix(".part")
    temp.write_bytes(mp3)
    temp.replace(path)


def main():
    directory = AUDIO_ROOT / "ru"
    directory.mkdir(exist_ok=True, parents=True)
    missing = [(directory / (entry["id"] + ".mp3"), entry["t"]["ru"])
               for entry in load_catalog()
               if not (directory / (entry["id"] + ".mp3")).is_file()]
    if not missing:
        return
    print(f"Rendering {len(missing)} missing Russian clips with {MODEL}")
    with tempfile.TemporaryDirectory() as temp:
        for attempt in range(3):
            try:
                download_voice(MODEL, Path(temp))
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(4)
        voice = PiperVoice.load(Path(temp) / (MODEL + ".onnx"))
        for path, text in missing:
            render(voice, text, path)


if __name__ == "__main__":
    main()
