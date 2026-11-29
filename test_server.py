"""Self-check for server.py. Uses a throwaway database and a fake model, so it runs in seconds.

Run:  python test_server.py
"""
import os
import tempfile

os.environ["JARVIS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["N_CLOUD"] = "off"  # never use the real Groq key in self-checks

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402

real_gpu_ready = server.gpu_ready  # some sections below swap in stand-ins
c = TestClient(server.app)
auth = {"Authorization": f"Bearer {server.TOKEN}"}

# 1. No token or a wrong token is refused on every route
assert c.post("/chat", json={"message": "hi"}).status_code == 401
assert c.post("/chat", json={"message": "hi"}, headers={"Authorization": "Bearer wrong"}).status_code == 401
assert c.get("/messages").status_code == 401
assert c.post("/chat", json={"message": ""}, headers=auth).status_code == 422  # empty message rejected


# 2. Gaming mode: messages are queued and the model is never called
def must_not_run(messages, **kw):
    raise AssertionError("model called while gaming")


server.gpu_ready, server.ask_model = (lambda: False), must_not_run
assert c.post("/chat", json={"message": "first"}, headers=auth).json() == {"reply": server.GAMING_REPLY, "queued": True}
c.post("/chat", json={"message": "second"}, headers=auth)
got = c.get("/messages", headers=auth).json()
assert (got["messages"], got["waiting"], got["state"]) == ([], ["first", "second"], "gaming")

# 3. GPU free again: queue answered in order, each answer sees the earlier ones
seen = []


def fake(messages, **kw):
    seen.append([m["content"] for m in messages])
    return "reply to " + messages[-1]["content"]


server.gpu_ready, server.ask_model = (lambda: True), fake
third = c.post("/chat", json={"message": "third"}, headers=auth).json()
assert (third["reply"], third["queued"]) == ("reply to third", False) and "brain" in third
assert seen[-1] == ["first", "reply to first", "second", "reply to second", "third"]
got = c.get("/messages", headers=auth).json()
assert [m["content"] for m in got["messages"]] == [
    "first", "reply to first", "second", "reply to second", "third", "reply to third"]
assert got["waiting"] == [] and got["state"] == ""


# 4. Model down: 503, and the message is kept for retry, not lost
def down(messages, **kw):
    raise OSError("connection refused")


server.ask_model = down
assert c.post("/chat", json={"message": "fourth"}, headers=auth).status_code == 503
assert c.get("/messages", headers=auth).json()["waiting"] == ["fourth"]

# 5. Browser sign-in: page refused without token; the link swaps the token for a cookie
b = TestClient(server.app)
assert b.get("/").status_code == 401
assert b.get("/?token=wrong").status_code == 401
r = b.get(f"/?token={server.TOKEN}", follow_redirects=False)
assert r.status_code == 303 and r.headers["location"] == "/"
assert "httponly" in r.headers["set-cookie"].lower() and "samesite=strict" in r.headers["set-cookie"].lower()
page = b.get("/")  # cookie now sent automatically, no token in the URL
assert page.status_code == 200 and "<title>N</title>" in page.text
assert b.get("/messages").status_code == 200
assert TestClient(server.app).get("/robot").status_code == 401  # the face picture needs the token too
assert b.get("/robot").status_code in (200, 404)  # 404: no picture added, the page draws the face

# 6. Live mirror: no token -> websocket refused; with token, every open screen hears about a new message
from starlette.websockets import WebSocketDisconnect  # noqa: E402

try:
    with TestClient(server.app).websocket_connect("/ws"):
        pass
    raise AssertionError("websocket without token was accepted")
except WebSocketDisconnect:
    pass

server.ask_model = fake
with c.websocket_connect("/ws", headers=auth) as laptop, c.websocket_connect("/ws", headers=auth) as tablet:
    assert c.post("/chat", json={"message": "mirror"}, headers=auth).json()["reply"] == "reply to mirror"
    assert laptop.receive_text() == "changed" and tablet.receive_text() == "changed"
assert server.clients == {}  # closed screens are forgotten

# 8. Brain stays loaded but steps aside for games (numbers in MiB, card 8151)
assert server.gpu_plan(used_mib=6900, model_mib=6500, free_mib=1251, loaded=True) is None      # N + browser
assert server.gpu_plan(used_mib=7900, model_mib=4800, free_mib=251, loaded=True) == "unload"   # a game grows
assert server.gpu_plan(used_mib=6000, model_mib=0, free_mib=2151, loaded=False) is None        # game running
assert server.gpu_plan(used_mib=200, model_mib=0, free_mib=7951, loaded=False) == "load"       # game closed
assert server.gpu_plan(used_mib=1132, model_mib=0, free_mib=7019, loaded=False) == "load"      # big Whisper already in
assert server.gpu_plan(used_mib=7700, model_mib=6500, free_mib=451, loaded=True) is None       # brain + Whisper: no game

# 7. Dashboard: token required; schedule and diagnostics in the shape the page draws
assert TestClient(server.app).get("/dashboard").status_code == 401
dash = c.get("/dashboard", headers=auth).json()
assert set(dash) == {"date", "plan", "events", "system"}
assert set(dash["system"]) == {"battery", "gpu", "net_ms", "unread", "email", "state", "spotify", "game_mode", "brain",
                               "last_brain"}
# brain switch: only "cloud" or "local", and the dashboard shows the choice
assert c.post("/brain", json={"mode": "both"}, headers=auth).status_code == 422
assert c.post("/brain", json={"mode": "local"}, headers=auth).json() == {"mode": "local"}
assert c.get("/dashboard", headers=auth).json()["system"]["brain"]["mode"] == "local"
assert c.post("/brain", json={"mode": "cloud"}, headers=auth).json() == {"mode": "cloud"}
# every reply records which brain wrote it (shown under it in the chat)
assert all("brain" in m for m in c.get("/messages", headers=auth).json()["messages"])

# 10. No emojis in replies (also hidden from the model in old history, so it stops copying them)
assert server.no_emoji("Spotify is paused! ⏸️ Enjoy 🎵😊") == "Spotify is paused! Enjoy"
assert server.no_emoji("**Plan:**\n- 09:00 Maths ✅\n- 10:00 Lab") == "**Plan:**\n- 09:00 Maths\n- 10:00 Lab"
assert server.no_emoji("Tamil தமிழ் and 9:30–10:00 stay") == "Tamil தமிழ் and 9:30–10:00 stay"

# 9. Game mode: frees the card, questions wait, clear commands still work; off brings N back
sent_ollama = []
real_ollama = server.ollama
server.ollama = lambda path, body=None: (sent_ollama.append((path, body)), {"models": []})[1]
server.gpu_ready = real_gpu_ready  # section 2 swapped in a stand-in
assert c.post("/gamemode", json={"on": True}, headers=auth).json() == {"game_mode": True}
assert sent_ollama[-1] == ("/api/generate", {"model": server.MODEL, "keep_alive": 0}) and not server.voice.gpu_allowed
assert server.gpu_ready() is False and c.get("/dashboard", headers=auth).json()["system"]["game_mode"] is True
server.ask_model = must_not_run
assert c.post("/chat", json={"message": "what should I study first?"}, headers=auth).json()["queued"] is True
server.quick.spotify.control = lambda action: f"Did {action}."
assert c.post("/chat", json={"message": "next song"}, headers=auth).json() == {"reply": "Did next.", "queued": False,
                                                                               "brain": "direct"}
assert c.post("/gamemode", json={"on": False}, headers=auth).json() == {"game_mode": False}
assert sent_ollama[-1][1]["keep_alive"] == -1 and server.voice.gpu_allowed
server.ollama = real_ollama
bat = dash["system"]["battery"]
assert bat is None or (bat["percent"] is None or 0 <= bat["percent"] <= 100)

print("all checks passed")
