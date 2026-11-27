"""Self-check for voice: text cleanup, the two endpoints, and a real speak -> listen round trip.

Run:  python test_voice.py      (the round trip needs the models: python download_voice_models.py)
"""
import io
import os
import tempfile
import time
import wave

os.environ["JARVIS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["N_VAULT"] = tempfile.mkdtemp()

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402
import voice  # noqa: E402

# 1. N doesn't read out Markdown, links or time ranges literally
assert voice.speakable("**08:00-10:00**: Revise maths\n- Laundry see https://x.test/a") == \
    "08:00 to 10:00: Revise maths Laundry see a link"

c = TestClient(server.app)
auth = {"Authorization": f"Bearer {server.TOKEN}"}

# 2. Endpoints need the token and refuse empty audio
assert c.post("/voice/listen", content=b"x").status_code == 401
assert c.post("/voice/listen", content=b"", headers=auth).status_code == 413
assert c.post("/voice/speak", json={"text": ""}, headers=auth).status_code == 422

# 3. Missing models: a clear message instead of a crash
real_dir = voice.WHISPER_DIR
voice.WHISPER_DIR = real_dir.with_name("not-there")
r = c.post("/voice/speak", json={"text": "hi"}, headers=auth)
assert r.status_code == 503 and "download_voice_models.py" in r.json()["detail"]
voice.WHISPER_DIR = real_dir

# 4. Real round trip: N says a sentence, then N hears its own recording
t = time.time()
r = c.post("/voice/speak", json={"text": "**Revise maths** at nine o'clock tomorrow."}, headers=auth)
assert r.status_code == 200 and r.headers["content-type"] == "audio/wav", r.text
with wave.open(io.BytesIO(r.content)) as w:
    seconds = w.getnframes() / w.getframerate()
assert 1 < seconds < 10, seconds
print(f"speak: {time.time() - t:.1f}s for {seconds:.1f}s of audio (includes first-time model load)")

t = time.time()
heard = c.post("/voice/listen", content=r.content, headers=auth).json()["text"]
print(f"listen: {time.time() - t:.1f}s (includes first-time model load) -> {heard!r}")
assert "maths" in heard.lower() and "tomorrow" in heard.lower(), heard

t = time.time()
c.post("/voice/listen", content=r.content, headers=auth)
print(f"listen again, model already loaded: {time.time() - t:.1f}s")

t = time.time()
live = c.post("/voice/listen?live=true", content=r.content, headers=auth).json()["text"]
print(f"live pass: {time.time() - t:.1f}s -> {live!r}")
assert "math" in live.lower(), live

assert c.post("/voice/listen", content=b"not audio at all", headers=auth).status_code == 400

print("all checks passed")
