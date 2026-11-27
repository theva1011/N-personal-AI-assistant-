"""Voice, fully offline, on the processor so the graphics card stays free for N's brain.

listen(): speech -> text with faster-whisper: "tiny.en" for the live words while you talk, "base.en" for
the final text, which you can correct before sending. speak(): text -> WAV with Kokoro-82M.
(On this laptop's processor large-v3-turbo took ~10 s and small ~3 s per message; base.en is the speed pick.)
Models stay in memory once loaded; warm() loads them at server start. Get them once:  python download_voice_models.py
"""
import io
import re
import threading
import wave
from pathlib import Path

import numpy as np

MODELS = Path(__file__).parent / "models"
LIVE_DIR = MODELS / "whisper-tiny.en"  # fast, rough: the words shown while you are still talking
WHISPER_DIR = MODELS / "whisper-base.en"  # final text when you stop
KOKORO_MODEL = MODELS / "kokoro-v1.0.onnx"
KOKORO_VOICES = MODELS / "voices-v1.0.bin"
VOICE = "af_heart"  # other Kokoro voices: af_bella, am_michael, bf_emma, bm_george ...
SPEAK_CHARS = 1500  # shortcut: very long replies are only partly read aloud; read the rest on screen

_ears = {}  # model folder -> (WhisperModel, its lock): live and final can run side by side
_ears_lock, _mouth_lock = threading.Lock(), threading.Lock()
_mouth = None


def check_models():
    missing = [p.name for p in (LIVE_DIR, WHISPER_DIR, KOKORO_MODEL, KOKORO_VOICES) if not p.exists()]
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


def ear(folder):
    with _ears_lock:
        if folder not in _ears:
            from faster_whisper import WhisperModel
            _ears[folder] = (WhisperModel(str(folder), device="cpu", compute_type="int8", cpu_threads=4),
                             threading.Lock())
        return _ears[folder]


def listen(audio, live=False):
    """Recorded audio (any format the browser makes, e.g. webm/opus) -> text. Empty if nothing was said.
    live=True: the quick rough pass shown while you talk."""
    check_models()
    samples = decode(audio)
    if samples.size < 1600:  # under 0.1 s: nothing to hear
        return ""
    model, lock = ear(LIVE_DIR if live else WHISPER_DIR)
    with lock:
        # vad_filter skips silence; the final pass searches harder (beam 5), the live one goes for speed
        segments, _ = model.transcribe(samples, beam_size=1 if live else 5, vad_filter=True,
                                       condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segments).strip()


def warm():
    """Load all voice models now so the first spoken question isn't slowed by loading."""
    try:
        check_models()
        ear(LIVE_DIR)
        ear(WHISPER_DIR)
        speak("Ready.")
    except Exception as e:
        print("voice models not loaded:", e)


def speakable(text):
    """Strip Markdown and links so N doesn't read out stars, hashes and URLs."""
    text = re.sub(r"https?://\S+", "a link", text)
    text = re.sub(r"[*_`#>|]+", "", text)
    text = re.sub(r"^\s*[-•]\s+", "", text, flags=re.M)
    text = re.sub(r"(\d\d):(\d\d)[-–](\d\d):(\d\d)", r"\1:\2 to \3:\4", text)
    return re.sub(r"\s+", " ", text).strip()[:SPEAK_CHARS]


def speak(text):
    """Text -> WAV bytes (16-bit mono) the browser can play."""
    global _mouth
    check_models()
    with _mouth_lock:
        if _mouth is None:
            from kokoro_onnx import Kokoro
            _mouth = Kokoro(str(KOKORO_MODEL), str(KOKORO_VOICES))
        samples, rate = _mouth.create(speakable(text) or "Done.", voice=VOICE, speed=1.0, lang="en-us")
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()
