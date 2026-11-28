"""One-time download of N's voice models into ./models. Needs internet; N itself never downloads anything.

Run:  python download_voice_models.py      (safe to run again: finished files are skipped)
"""
import urllib.request
from pathlib import Path

from faster_whisper import download_model

MODELS = Path(__file__).parent / "models"
KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"

MODELS.mkdir(exist_ok=True)
# live words (processor), final words on the graphics card, final words while a game has the card
for name, size in (("tiny.en", "~75 MB"), ("large-v3-turbo", "~1.6 GB"), ("base.en", "~145 MB")):
    print(f"Whisper {name} ({size})...")
    download_model(name, output_dir=str(MODELS / f"whisper-{name}"))

for name in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
    dest = MODELS / name
    if dest.exists():
        print(f"{name}: already here")
        continue
    print(f"{name}...")
    tmp = dest.with_suffix(".part")
    urllib.request.urlretrieve(KOKORO + name, tmp)
    tmp.replace(dest)  # only a finished download gets the real name

for p in sorted(MODELS.rglob("*")):
    if p.is_file():
        print(f"  {p.relative_to(MODELS)}  {p.stat().st_size / 1e6:.0f} MB")
print("done")
