"""Voice, fully offline.

listen(): speech -> text with faster-whisper.
  - final text: "large-v3-turbo" on the graphics card (~0.5 s, good with accents and slang, ~830 MB of
    graphics memory next to N's brain). While a game needs the card, it falls back to "base.en" on the processor.
  - live words while you talk: "tiny.en" on the processor (rough, ~0.3 s).
speak(): text -> WAV with Kokoro-82M on the processor.
wake(): splits "Hey N, play Believer" into the wake word and the command, for hands-free use.
Get the models once:  python download_voice_models.py
"""
import gc
import io
import os
import re
import threading
import wave
from pathlib import Path

import numpy as np

MODELS = Path(__file__).parent / "models"
LIVE_DIR = MODELS / "whisper-tiny.en"  # live words while you talk (processor)
GPU_DIR = MODELS / "whisper-large-v3-turbo"  # final words (graphics card)
CPU_DIR = MODELS / "whisper-base.en"  # final words while a game has the graphics card
KOKORO_MODEL = MODELS / "kokoro-v1.0.onnx"
KOKORO_VOICES = MODELS / "voices-v1.0.bin"
VOICE = "am_onyx"  # the deepest Kokoro voice (~89 Hz); the page turns it into the devil robot. Others: af_heart, bm_lewis
SPEAK_CHARS = 1500  # per request; the page sends one sentence at a time, so long replies are read in full

# "Hey N" as Whisper may write it: "Hey N,", "hey, en", "Hei En", "HeyN", "Hey and", "Okay N"...
WAKE = re.compile(r"^\W*(?:hey|hei|hay|hi|hello|ok|okay|yo)\W*(?:n|en|enn|and|an|ann|anne|in|end|ian|em|m)\b\W*",
                  re.I)
WAKE_HINT = "Hey N,"  # given to Whisper as the start of the text: it then spells the wake word the same way

_ears = {}  # model folder -> (WhisperModel, its lock)
_ears_lock, _mouth_lock = threading.Lock(), threading.Lock()
_mouth = None
gpu_allowed = True  # server.py turns this off while a game needs the graphics card


def _add_nvidia_dlls():
    """pip's NVIDIA packages keep their DLLs in site-packages/nvidia/*/bin; Windows must be told where."""
    try:
        import nvidia
    except ImportError:
        return False
    found = False
    for sub in ("cublas", "cudnn", "cuda_nvrtc"):
        d = Path(nvidia.__path__[0]) / sub / "bin"
        if d.exists():
            os.add_dll_directory(str(d))
            os.environ["PATH"] = str(d) + os.pathsep + os.environ["PATH"]
            found = True
    return found


HAS_GPU_LIBS = _add_nvidia_dlls()


def check_models():
    missing = [p.name for p in (LIVE_DIR, CPU_DIR, KOKORO_MODEL, KOKORO_VOICES) if not p.exists()]
    if missing:
        raise RuntimeError(f"voice models missing ({', '.join(missing)}): run  python download_voice_models.py")


def decode(audio):
    """Any audio file (webm/opus from the browser, wav...) -> 16 kHz mono floats, what Whisper expects.
    Done here because faster-whisper 1.2.1's own decoder passes an option PyAV 19 no longer accepts."""
    import av

    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    chunks = []
    with av.open(io.BytesIO(audio)) as container:
        for frame in container.decode(audio=0):
            chunks += [f.to_ndarray() for f in resampler.resample(frame)]
        chunks += [f.to_ndarray() for f in resampler.resample(None)]  # flush the last bit
    if not chunks:
        return np.zeros(0, np.float32)
    return np.concatenate(chunks, axis=1).flatten().astype(np.float32) / 32768


def ear(folder, gpu=False):
    with _ears_lock:
        if folder not in _ears:
            from faster_whisper import WhisperModel
            model = (WhisperModel(str(folder), device="cuda", compute_type="int8_float16") if gpu else
                     WhisperModel(str(folder), device="cpu", compute_type="int8", cpu_threads=4))
            _ears[folder] = (model, threading.Lock())
        return _ears[folder]


def final_ear():
    """The big model on the graphics card when allowed and installed, else the processor model."""
    if gpu_allowed and HAS_GPU_LIBS and GPU_DIR.exists():
        try:
            return ear(GPU_DIR, gpu=True)
        except Exception as e:  # e.g. out of graphics memory: keep working on the processor
            print("big Whisper on the graphics card failed, using the processor model:", e)
    return ear(CPU_DIR)


def release_gpu():
    """Free the graphics card for a game; the processor model takes over until use_gpu() again."""
    global gpu_allowed
    gpu_allowed = False
    with _ears_lock:
        entry = _ears.pop(GPU_DIR, None)
    if entry:
        with entry[1]:  # wait for a transcription in progress
            del entry
        gc.collect()


def use_gpu():
    global gpu_allowed
    gpu_allowed = True


def _hear(samples, live=False, hint=None, english=False):
    if samples.size < 1600:  # under 0.1 s: nothing to hear
        return ""
    model, lock = ear(LIVE_DIR) if live else final_ear()
    with lock:
        # vad_filter skips silence; the final pass searches harder (beam 5), the live one goes for speed.
        # english: skip language guessing (it heard a short "Hey N" as Portuguese "Tchau, tchau")
        segments, _ = model.transcribe(samples, beam_size=1 if live else 5, vad_filter=True,
                                       condition_on_previous_text=False, initial_prompt=hint,
                                       language="en" if english else None)
        return " ".join(s.text.strip() for s in segments).strip()


def listen(audio, live=False, hint=None):
    """Recorded audio (any format the browser makes) -> text. Empty if nothing was said.
    live=True: the quick rough pass shown while you talk. hint: words Whisper should expect (WAKE_HINT)."""
    check_models()
    return _hear(decode(audio), live, hint)


WAKE_START = 16000 * 1.8  # samples: the first 1.8 s of a sentence, where "Hey N" would be


def hear_wake(audio):
    """Hands-free: (text, woke, command) for one spoken sentence.
    Given "Hey N," as a hint, Whisper sometimes takes it as already said and leaves it out of the text
    ("Hey N, change the song" -> "Change the song"). So a sentence that seems to lack it gets a second,
    hint-free look at just its start; if "Hey N" is there, the first pass's text is the command."""
    check_models()
    samples = decode(audio)
    text = _hear(samples, hint=WAKE_HINT, english=True)
    woke, command = wake(text)
    if not woke and text and samples.size > 8000:
        start = _hear(samples[:int(WAKE_START)], english=True)
        if WAKE.match(start):
            woke, command = True, text[:1].upper() + text[1:]
            text = f"{WAKE_HINT} {text}"
    return text, woke, command


def wake(text):
    """'Hey N, play Believer' -> (True, 'play Believer'). Anything not starting with Hey N -> (False, '')."""
    m = WAKE.match(text or "")
    if not m:
        return False, ""
    rest = text[m.end():].strip()
    return True, rest[:1].upper() + rest[1:]


def warm():
    """Load and run every voice model once at start-up: the first use of the graphics card is slow (~2-7 s)."""
    try:
        check_models()
        clip = speak("Ready.")
        ear(LIVE_DIR)
        listen(clip)  # loads and warms the final model (graphics card or processor)
        listen(clip, live=True)
    except Exception as e:
        print("voice models not loaded:", e)


def speakable(text):
    """Strip Markdown and links so N doesn't read out stars, hashes and URLs."""
    text = re.sub(r"https?://\S+", "a link", text)
    text = re.sub(r"[*_`#>|]+", "", text)
    text = re.sub(r"^\s*[-•]\s+", "", text, flags=re.M)
    text = re.sub(r"(\d\d):(\d\d)[-–](\d\d):(\d\d)", r"\1:\2 to \3:\4", text)
    return re.sub(r"\s+", " ", text).strip()[:SPEAK_CHARS]


def speak(text, speed=1.0):
    """Text -> WAV bytes (16-bit mono) the browser can play. speed: Kokoro's pace (the page plays it slower)."""
    global _mouth
    check_models()
    with _mouth_lock:
        if _mouth is None:
            from kokoro_onnx import Kokoro
            _mouth = Kokoro(str(KOKORO_MODEL), str(KOKORO_VOICES))
        samples, rate = _mouth.create(speakable(text) or "Done.", voice=VOICE, speed=speed, lang="en-us")
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()
