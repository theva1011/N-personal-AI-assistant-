"""Self-check for voice: text cleanup, the two endpoints, and a real speak -> listen round trip.

Run:  python test_voice.py      (the round trip needs the models: python download_voice_models.py)
"""
import io
import os
import tempfile
import time
import wave

os.environ["JARVIS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["N_CLOUD"] = "off"  # never use the real Groq key in self-checks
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
real_dir = voice.CPU_DIR
voice.CPU_DIR = real_dir.with_name("not-there")
r = c.post("/voice/speak", json={"text": "hi"}, headers=auth)
assert r.status_code == 503 and "download_voice_models.py" in r.json()["detail"]
voice.CPU_DIR = real_dir

# 3b. Wake word: "Hey N" the many ways Whisper writes it; anything else is ignored
for said, command in (("Hey N, play Believer.", "Play Believer."), ("hey, en what's my plan", "What's my plan"),
                      ("Okay N. Pause the music", "Pause the music"), ("Hey and open Spotify", "Open Spotify"),
                      ("Hei En, open Google Chrome.", "Open Google Chrome."), ("HeyN Open Chrome", "Open Chrome"),
                      ("Hey N.", "")):
    assert voice.wake(said) == (True, command), (said, voice.wake(said))
for said in ("And then we went to the hostel", "Hey Nandhini, come here", "I said hey", "", "N is great",
             "Hey, can you open Brave?", "Heyy man what's up", "Hello Mary"):
    assert voice.wake(said) == (False, ""), said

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

# 5. Hands-free: a real "Hey N ..." recording is recognised and split; other speech is not
hey = c.post("/voice/speak", json={"text": "Hey N, what's on my calendar today?"}, headers=auth).content
t = time.time()
r = c.post("/voice/listen?wake=true", content=hey, headers=auth).json()
print(f"wake pass: {time.time() - t:.1f}s -> {r}")
assert r["wake"] and "calendar" in r["command"].lower(), r
other = c.post("/voice/speak", json={"text": "I think we should order pizza tonight."}, headers=auth).content
assert c.post("/voice/listen?wake=true", content=other, headers=auth).json()["wake"] is False

# 5b. Whisper sometimes drops "Hey N" when hinted with it (seen in the log with a real voice): the second,
# hint-free look at the sentence's start still finds it, and the first pass's text becomes the command
real_hear = voice._hear
voice._hear = lambda samples, live=False, hint=None, english=False: (
    "can you change the song to Believer?" if hint else "Hey N, can you")
assert voice.hear_wake(hey) == ("Hey N, can you change the song to Believer?", True, "Can you change the song to Believer?")
voice._hear = lambda samples, live=False, hint=None, english=False: "I think we should order pizza."
assert voice.hear_wake(other)[1] is False  # no "Hey N" in either pass: still ignored
voice._hear = real_hear

# 6. Games: big Whisper leaves the graphics card and the processor model takes over
gpu_model = voice.final_ear()[0]
voice.release_gpu()
assert voice.GPU_DIR not in voice._ears and voice.final_ear()[0] is not gpu_model
assert "math" in voice.listen(r_clip := c.post("/voice/speak", json={"text": "Revise maths."}, headers=auth).content).lower()
voice.use_gpu()
print("on GPU:", voice.HAS_GPU_LIBS and voice.GPU_DIR.exists())

print("all checks passed")
