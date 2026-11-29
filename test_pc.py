"""Self-check for laptop control (pc.py) and Spotify (spotify.py). Nothing is really opened or played:
launching, key presses and Spotify's servers are all faked.

Run:  python test_pc.py
"""
import os
import tempfile
import urllib.parse
from pathlib import Path

os.environ["JARVIS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["N_CLOUD"] = "off"  # never use the real Groq key in self-checks
os.environ["N_VAULT"] = tempfile.mkdtemp()

import pc  # noqa: E402
import server  # noqa: E402
import spotify  # noqa: E402

# ---------- files: only inside the user folders, never programs ----------
home = Path(tempfile.mkdtemp()).resolve()
(home / "Music").mkdir()
(home / "Documents" / "College").mkdir(parents=True)
(home / "Music" / "Believer - Imagine Dragons.mp3").write_bytes(b"x")
(home / "Documents" / "College" / "Resume 2026.pdf").write_bytes(b"x")
(home / "Documents" / "setup.exe").write_bytes(b"x")
outside = Path(tempfile.mkdtemp()) / "secret.txt"
outside.write_text("x")
pc.ROOTS = [home / "Music", home / "Documents"]

opened = []
pc.os.startfile = lambda p: opened.append(Path(p).name)  # don't really open anything

found = pc.find_files("resume")
assert "Resume 2026.pdf" in found and "Believer" not in found, found
assert "College" in pc.find_files("college")  # folders are found too
assert "No files" in pc.find_files("nothing-like-this")
assert pc.open_file(home / "Music" / "Believer - Imagine Dragons.mp3") == "Opened Believer - Imagine Dragons.mp3."
assert pc.open_file(home / "Documents" / "College") == "Opened College."
for bad, why in ((home / "Documents" / "setup.exe", "run programs"), (outside, "only open"),
                 (home / "Music" / "missing.mp3", "doesn't exist"), (home / "Music" / ".." / ".." / "x", "only open")):
    try:
        pc.open_file(bad)
        raise AssertionError(f"opened {bad}")
    except ValueError as e:
        assert why in str(e), e
assert opened == ["Believer - Imagine Dragons.mp3", "College"]

# ---------- apps: best match, ask when unclear ----------
pc._apps, pc._apps_at = [("Spotify", "Spotify.exe"), ("Word", "word.id"), ("WordPad", "wp.id"),
                         ("Google Chrome", "chrome.id"), ("Microsoft Edge", "edge.id")], 1e18
launched = []
pc.subprocess.Popen = lambda args: launched.append(args[1])
assert pc.open_app("spotify") == "Opened Spotify." and launched[-1] == "shell:AppsFolder\\Spotify.exe"
assert pc.open_app("word") == "Opened Word."  # exact name wins over WordPad
assert pc.open_app("chrome") == "Opened Google Chrome."
assert "Several apps match" in pc.open_app("w")
assert "No installed app" in pc.open_app("photoshop")
# how people (and Whisper) really say app names
pc._apps += [("Brave", "brave.id"), ("Photos", "p1"), ("Photos", "p2"), ("Visual Studio Code", "code.id")]
for said, app in (("Brave Browser", "Brave"), ("open the brave browser app", "Brave"), ("spotfy", "Spotify"),
                  ("google chrome browser", "Google Chrome"), ("vs code", "Visual Studio Code"), ("photos", "Photos"),
                  ("edge", "Microsoft Edge")):
    assert pc.open_app(said) == f"Opened {app}.", (said, pc.open_app(said))
assert pc.open_app("photoshop").startswith("No installed app") and "Photos" in pc.open_app("photoshop")  # suggestion

# ---------- media keys ----------
keys = []
pc.ctypes.windll.user32.keybd_event = lambda vk, scan, flags, extra: keys.append((vk, flags))
assert pc.media("next") == "Pressed next." and keys == [(0xB0, 0), (0xB0, 2)]
pc.media("volume up")
assert len(keys) == 2 + 10  # five presses, down and up
try:
    pc.media("explode")
    raise AssertionError("accepted a bad action")
except ValueError:
    pass

# ---------- Spotify sign-in: PKCE, and callbacks not started here are refused ----------
spotify.CLIENT_FILE = Path(tempfile.mkdtemp()) / "spotify.txt"
assert spotify.status() == "not set up"
spotify.CLIENT_FILE.write_text("abc123\n")
assert spotify.status() == "not connected"
url = urllib.parse.urlparse(spotify.login_url())
q = dict(urllib.parse.parse_qsl(url.query))
assert url.netloc == "accounts.spotify.com" and q["client_id"] == "abc123" and q["code_challenge_method"] == "S256"
assert q["redirect_uri"] == "http://127.0.0.1:8000/spotify/callback"
try:
    spotify.finish_login("code", "forged-state")
    raise AssertionError("accepted a forged callback")
except ValueError:
    pass
forms = []
spotify._token = lambda form: (forms.append(form), server.mail.put("sp_refresh", "r1"))
spotify.finish_login("the-code", q["state"])
assert forms[-1]["code_verifier"] and forms[-1]["code"] == "the-code" and spotify.status() == "connected"
try:
    spotify.finish_login("again", q["state"])  # a state works once
    raise AssertionError("state reused")
except ValueError:
    pass

# ---------- play_music: search, pick the laptop, play the exact track ----------
calls = []


def fake_api(method, path, body=None):
    calls.append((method, path, body))
    if path.startswith("/search"):
        return {"tracks": {"items": [{"name": "Believer", "uri": "spotify:track:1", "album": {"uri": "spotify:album:9"},
                                      "artists": [{"name": "Imagine Dragons"}]}]}}
    if path == "/me/player":
        song = SONGS[player_state["song"]]
        return {"is_playing": player_state["playing"], "device": {"volume_percent": 90},
                "item": {"id": song, "name": song, "artists": [{"name": "Imagine Dragons"}]}}
    if path == "/me/player/devices":
        return {"devices": [{"id": "phone", "type": "Smartphone", "is_active": True},
                            {"id": "laptop", "type": "Computer", "is_active": False}]}
    if player_state["obeys"]:  # a fake Spotify that really does what it's told
        if path == "/me/player/pause":
            player_state["playing"] = False
        elif path.startswith("/me/player/play"):
            player_state["playing"] = True
        elif path == "/me/player/next":
            player_state["song"] += 1
    return None


SONGS = ["Believer", "Walking The Wire", "Rise Up"]
player_state = {"playing": True, "song": 0, "obeys": True}
spotify.api = fake_api
spotify.time.sleep = lambda s: None  # no real waiting in tests
assert spotify.play_music("believer imagine dragons") == "Playing Believer by Imagine Dragons on Spotify."
# inside its album, starting at the song: so "next song" works afterwards
assert calls[-1] == ("PUT", "/me/player/play?device_id=laptop",
                     {"context_uri": "spotify:album:9", "offset": {"uri": "spotify:track:1"}})

# ---------- spotify_control: goes to Spotify itself, and only reports what Spotify confirms ----------
assert spotify.control("pause") == "Paused Spotify." and ("PUT", "/me/player/pause", None) in calls
calls.clear()
assert spotify.control("pause") == "Spotify is already paused." and calls == [("GET", "/me/player", None)]
assert spotify.control("play") == "Resumed Spotify."
assert spotify.control("skip") == "Skipped to the next song: Walking The Wire by Imagine Dragons."
assert spotify.control("volume up") == "Spotify volume 100%." and calls[-1] == ("PUT", "/me/player/volume?volume_percent=100", None)
assert spotify.now_playing() == "Now playing: Walking The Wire by Imagine Dragons on Spotify."
player_state["obeys"] = False  # Spotify ignores the command: N must not claim it worked
assert spotify.control("next").startswith("I asked Spotify to next, but it didn't change")
assert spotify.control("pause").startswith("I asked Spotify to pause, but it didn't change")
assert spotify._json(b"not json") is None and spotify._json(b"") is None and spotify._json(b'{"a": 1}') == {"a": 1}
try:
    spotify.control("explode")
    raise AssertionError("accepted a bad action")
except ValueError:
    pass

# ---------- server: the callback works without N's token; tools stay off Telegram ----------
from fastapi.testclient import TestClient  # noqa: E402

c = TestClient(server.app)
assert c.get("/spotify/login", follow_redirects=False).status_code == 401  # starting sign-in needs N's token
r = c.get("/spotify/callback?code=x&state=nope")
assert r.status_code == 200 and "not connected" in r.text
assert "<script>alert" not in c.get("/spotify/callback?error=<script>alert(1)</script>").text  # escaped
sent = {}
server.ollama = lambda path, body: (sent.update(tools=[t["function"]["name"] for t in body["tools"]]),
                                    {"message": {"role": "assistant", "content": "ok"}})[1]
server.ask_model([{"role": "user", "content": "x"}], telegram=True)
assert not {"open_app", "open_file", "find_files", "media", "play_music", "spotify_control"} & set(sent["tools"])
server.ask_model([{"role": "user", "content": "x"}])
assert {"open_app", "open_file", "find_files", "media", "play_music", "spotify_control"} <= set(sent["tools"])

print("all checks passed")
