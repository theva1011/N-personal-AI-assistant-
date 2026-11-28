"""Spotify: play an exact song, album, playlist or artist through Spotify's official Web API (Premium only).

One-time setup: spotify.txt holds the Client ID of your own free Spotify developer app (see README), then
press "Connect" next to Music on N's dashboard and approve. Sign-in uses PKCE, so no password or secret is
stored; only Spotify's refresh token, kept in jarvis.db.
"""
import base64
import hashlib
import json
import secrets
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import certifi

import mail
import pc

# Spotify's sign-in server uses a newer certificate authority ("Certainly") whose root Windows only fetches
# when a browser first needs it, so Python's check against the Windows list can fail. certifi's standard
# list includes it: connections stay fully verified.
TLS = ssl.create_default_context(cafile=certifi.where())

CLIENT_FILE = Path(__file__).parent / "spotify.txt"  # one line: your Spotify app's Client ID
REDIRECT = "http://127.0.0.1:8000/spotify/callback"  # must be added exactly like this in the Spotify app
SCOPES = "user-modify-playback-state user-read-playback-state"
KINDS = ("track", "album", "playlist", "artist")

_pending = {}  # sign-in in progress: state -> PKCE verifier
_access = {"token": None, "until": 0.0}


def client_id():
    return CLIENT_FILE.read_text(encoding="utf-8").strip() if CLIENT_FILE.exists() else None


def status():
    if not client_id():
        return "not set up"
    return "connected" if mail.get("sp_refresh") else "not connected"


def login_url():
    cid = client_id()
    if not cid:
        raise RuntimeError("Spotify isn't set up: put your app's Client ID in spotify.txt (see README).")
    verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(16)
    _pending.clear()
    _pending[state] = verifier
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode({
        "client_id": cid, "response_type": "code", "redirect_uri": REDIRECT, "scope": SCOPES,
        "code_challenge_method": "S256", "code_challenge": challenge, "state": state})


def _token(form):
    req = urllib.request.Request("https://accounts.spotify.com/api/token", urllib.parse.urlencode(form).encode(),
                                 {"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=15, context=TLS) as r:
        t = json.load(r)
    _access.update(token=t["access_token"], until=time.time() + t.get("expires_in", 3600) - 60)
    if t.get("refresh_token"):  # Spotify may hand out a new one; keep the latest
        mail.put("sp_refresh", t["refresh_token"])


def finish_login(code, state):
    """Called by /spotify/callback. The state must match a sign-in started here (stops forged callbacks)."""
    verifier = _pending.pop(state, None) if state else None
    if not verifier or not code:
        raise ValueError("this Spotify sign-in wasn't started from N, or it expired; press Connect again")
    _token({"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT,
            "client_id": client_id(), "code_verifier": verifier})


def access():
    if _access["token"] and time.time() < _access["until"]:
        return _access["token"]
    refresh = mail.get("sp_refresh")
    if not refresh or not client_id():
        raise RuntimeError("Spotify isn't connected yet: press Connect next to Music on the dashboard.")
    _token({"grant_type": "refresh_token", "refresh_token": refresh, "client_id": client_id()})
    return _access["token"]


def api(method, path, body=None):
    # PUT/POST without a body still send an empty one: Spotify rejects them otherwise (e.g. "next")
    data = json.dumps(body).encode() if body else (b"" if method in ("PUT", "POST") else None)
    req = urllib.request.Request("https://api.spotify.com/v1" + path, data,
                                 {"Authorization": f"Bearer {access()}", "Content-Type": "application/json"},
                                 method=method)
    try:
        with urllib.request.urlopen(req, timeout=15, context=TLS) as r:
            return _json(r.read())  # player commands may answer with an empty or non-JSON body: that's success
    except urllib.error.HTTPError as e:
        err = (_json(e.read()) or {}).get("error") or {}
        reason = (err.get("reason") or err.get("message")) if isinstance(err, dict) else err
        if reason == "PREMIUM_REQUIRED":
            raise RuntimeError("Spotify only allows remote play with a Premium account.")
        raise RuntimeError(f"Spotify said: {reason or e.reason} (HTTP {e.code})")


def _json(raw):
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


CONTROLS = ("pause", "resume", "next", "previous", "volume_up", "volume_down")


def control(action):
    """Control Spotify itself (not a media key, which Windows may send to another player like a YouTube tab)."""
    a = str(action).strip().lower().replace(" ", "_")
    a = {"play": "resume", "unpause": "resume", "skip": "next", "back": "previous", "prev": "previous"}.get(a, a)
    if a not in CONTROLS:
        raise ValueError(f"action must be one of: {', '.join(CONTROLS)}")
    player = api("GET", "/me/player")
    if not player:
        return "Spotify has nothing loaded right now: ask me to play something first."
    song = (player.get("item") or {}).get("id")
    if a == "pause":
        if not player["is_playing"]:
            return "Spotify is already paused."  # Spotify itself would answer this with an error
        api("PUT", "/me/player/pause")
        ok = lambda p: not p["is_playing"]
    elif a == "resume":
        if player["is_playing"]:
            return "Spotify is already playing."
        api("PUT", "/me/player/play")
        ok = lambda p: p["is_playing"]
    elif a in ("next", "previous"):
        api("POST", f"/me/player/{a}")
        ok = lambda p: (p.get("item") or {}).get("id") != song or a == "previous"  # "previous" may restart the song
    else:
        vol = max(0, min(100, player["device"]["volume_percent"] + (15 if a == "volume_up" else -15)))
        api("PUT", f"/me/player/volume?volume_percent={vol}")
        return f"Spotify volume {vol}%."
    # Check with Spotify that it really happened before saying so (it updates within about a second)
    for _ in range(8):
        time.sleep(0.25)
        now = api("GET", "/me/player")
        if now and ok(now):
            return {"pause": "Paused Spotify.", "resume": "Resumed Spotify.",
                    "next": f"Skipped to the next song: {describe(now)}.",
                    "previous": f"Went back: {describe(now)}."}[a]
    return f"I asked Spotify to {a.replace('_', ' ')}, but it didn't change. Try again, or check the Spotify app."


def describe(player):
    item = player.get("item") or {}
    by = ", ".join(x["name"] for x in item.get("artists", []))
    return f"{item.get('name', 'unknown')}" + (f" by {by}" if by else "")


def now_playing():
    player = api("GET", "/me/player")
    if not player or not player.get("item"):
        return "Nothing is playing on Spotify right now."
    return f"{'Now playing' if player['is_playing'] else 'Paused'}: {describe(player)} on Spotify."


def device():
    """The Spotify app on this laptop, starting it if needed (Spotify can only play on a running app)."""
    for attempt in range(12):
        devs = api("GET", "/me/player/devices")["devices"]
        if devs:
            mine = [d for d in devs if d["type"] == "Computer"] or devs
            return next((d for d in mine if d["is_active"]), mine[0])["id"]
        if attempt == 0:
            pc.open_app("Spotify")
        time.sleep(1.5)
    raise RuntimeError("Spotify didn't start in time; open it once and try again.")


def play_music(what, kind="track"):
    """Search Spotify and play the best match: kind is track, album, playlist or artist."""
    kind = str(kind or "track").strip().lower().rstrip("s")
    if kind not in KINDS:
        kind = "track"
    q = urllib.parse.urlencode({"q": str(what), "type": kind, "limit": 5})
    items = [i for i in api("GET", f"/search?{q}")[kind + "s"]["items"] if i]  # playlists can contain gaps
    if not items:
        return f"Spotify found no {kind} for '{what}'."
    item = items[0]
    # a song plays inside its album, so "next song" has somewhere to go afterwards
    body = ({"context_uri": item["album"]["uri"], "offset": {"uri": item["uri"]}} if kind == "track" and item.get("album")
            else {"uris": [item["uri"]]} if kind == "track" else {"context_uri": item["uri"]})
    api("PUT", f"/me/player/play?device_id={device()}", body)
    by = ", ".join(a["name"] for a in item.get("artists", [])) or (item.get("owner") or {}).get("display_name", "")
    return f"Playing {item['name']}" + (f" by {by}" if by else "") + " on Spotify."
