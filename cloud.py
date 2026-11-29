"""N's cloud brain: Groq's gpt-oss-120b (a ~120B model, about 13x the local one) whenever it can be used,
with N's local brain as the automatic backup.

Optional and personal: it is used only if groq.txt (your key from console.groq.com) exists; without it N is
fully local as before. Email goes to the cloud too (your choice, Nov 2026): the emails N reads for a question
are sent to Groq; switch the HUD's brain to Local to keep them on the laptop. Free tier (Nov 2026): 1,000
requests a day, 8,000 tokens a minute. When Groq says "slow down" or can't be reached, N answers locally and
tries the cloud again a minute later.
"""
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path

import certifi

KEY_FILE = Path(__file__).parent / "groq.txt"  # one line: your Groq API key (gsk_...). Never uploaded.
URL = "https://api.groq.com/openai/v1/chat/completions"
# Tried in this order. Groq's free limits count per model, so when the big one is busy the next takes over.
MODELS = [("openai/gpt-oss-120b", "Groq gpt-oss-120b"), ("openai/gpt-oss-20b", "Groq gpt-oss-20b")]
LOCAL = "local qwen3.5:9b"
HISTORY = 8  # earlier messages sent along: enough context, small enough for the 8,000 tokens/minute limit
TLS = ssl.create_default_context(cafile=certifi.where())

# until: no cloud at all before this time (offline, bad key); rest: one model's free limit is used up until then
_state = {"until": 0.0, "note": "", "ok": None, "used": MODELS[0][1]}
_rest = {}

# What's left of the free limit, for the HUD's monitor. Groq's replies say how many requests are left today;
# the daily token count isn't in them, so N adds up each reply's tokens itself (kept across restarts).
USAGE_FILE = Path(__file__).parent / "cloud_usage.json"
TOKENS_A_DAY = 200_000  # shortcut: Groq's listed daily tokens per model (Nov 2026); update if Groq changes it
_requests = {}  # model -> (left today, daily limit), from the last reply's x-ratelimit-*-requests headers


def _usage():
    today = time.strftime("%Y-%m-%d")
    try:
        u = json.loads(USAGE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        u = {}
    # shortcut: counts reset at local midnight; Groq doesn't say when its day starts, so it's an estimate
    return u if u.get("date") == today else {"date": today, "tokens": {}}


def _count(model, tokens):
    u = _usage()
    u["tokens"][model] = u["tokens"].get(model, 0) + int(tokens or 0)
    USAGE_FILE.write_text(json.dumps(u), encoding="utf-8")


def _int(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def limits():
    """Per cloud model: tokens left today (estimated), requests left today (Groq's own count), resting until."""
    used_today = _usage()["tokens"]
    out = []
    for model, label in MODELS:
        left, limit = _requests.get(model, (None, None))
        rest = _rest.get(model, 0.0)
        out.append({"model": label.removeprefix("Groq "), "tokens_left": max(0, TOKENS_A_DAY - used_today.get(model, 0)),
                    "tokens_limit": TOKENS_A_DAY, "requests_left": left, "requests_limit": limit,
                    "rest_until": time.strftime("%H:%M", time.localtime(rest)) if rest > time.time() else ""})
    return out


class Unavailable(Exception):
    """The cloud can't answer right now; the caller uses the local brain."""


class Limited(Unavailable):
    """This model's free limit is used up for now; another model may still answer."""


def ready():
    """The cloud models that may be asked right now, best first."""
    now = time.time()
    return [m for m in MODELS if now >= max(_state["until"], _rest.get(m[0], 0.0))]


def used():
    """Which cloud model gave the last answer."""
    return _state["used"]


def key():
    if os.environ.get("N_CLOUD") == "off":  # self-checks: never use your real key or the network
        return None
    return KEY_FILE.read_text(encoding="utf-8").strip() if KEY_FILE.exists() else None


def usable(text):
    """Should this question go to the cloud? Not without a key, not while cooling down."""
    return bool(key()) and bool(ready())


def status():
    if not key():
        return {"brain": "local", "label": LOCAL, "note": "no Groq key", "limits": []}
    models = ready()
    if not models:
        return {"brain": "local", "label": LOCAL, "note": _state["note"], "limits": limits()}
    return {"brain": "cloud", "label": models[0][1], "note": _state["note"] if _state["ok"] is False else "",
            "limits": limits()}


def _pause(seconds, note):
    _state.update(until=time.time() + seconds, note=note, ok=False)


def _post(body):
    req = urllib.request.Request(URL, json.dumps(body).encode(), {
        "Authorization": f"Bearer {key()}", "Content-Type": "application/json", "User-Agent": "n-assistant"})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=20, context=TLS) as r:
            data = json.load(r)
            left = _int(r.headers.get("x-ratelimit-remaining-requests"))
            if left is not None:
                _requests[body["model"]] = (left, _int(r.headers.get("x-ratelimit-limit-requests")))
        _count(body["model"], (data.get("usage") or {}).get("total_tokens"))
        print(f"[time] groq {body['model'].split('/')[-1]} {time.time() - t:.1f}s")
        _state.update(ok=True, note="")
        return data["choices"][0]["message"]
    except urllib.error.HTTPError as e:
        detail = e.read()[:600].decode(errors="replace")  # long enough to include "try again in ..."
        if e.code == 429:  # this model's free limit: rest it as long as Groq asks (at least a minute)
            wait = max(60.0, float(e.headers.get("retry-after") or 0), wait_from(detail))
            _rest[body["model"]] = time.time() + wait
            back = time.strftime("%H:%M", time.localtime(min(_rest.get(m, 0.0) for m, _ in MODELS)))
            _state.update(note=f"Groq free limit used up: local brain until about {back}", ok=False)
            raise Limited(f"HTTP 429 on {body['model']}")
        if e.code in (401, 403):
            _pause(3600, "Groq refused the key in groq.txt")
        else:
            _pause(60, f"Groq error {e.code}")
        raise Unavailable(f"HTTP {e.code}: {detail}")
    except (urllib.error.URLError, OSError, ValueError, KeyError) as e:  # offline, timeout, odd reply
        _pause(60, "Groq not reachable (offline?)")
        raise Unavailable(str(e))


def wait_from(message):
    """Seconds from Groq's "Please try again in 2h13m4.5s" (a daily limit says hours, a minute one seconds)."""
    m = re.search(r"try again in\s+((?:\d+(?:\.\d+)?[hms]\s*)+)", message or "", re.I)
    if not m:
        return 0.0
    units = {"h": 3600, "m": 60, "s": 1}
    return sum(float(n) * units[u] for n, u in re.findall(r"(\d+(?:\.\d+)?)([hms])", m.group(1)))


def unrepeat(text):
    """The cloud model sometimes says a sentence twice ("Task added.Done.Task added."): keep each once."""
    seen, out = set(), []
    for part in re.split(r"(?<=[.!?])\s*", text.strip()):
        key = part.strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(part.strip())
    return " ".join(out)


def chat(messages, tools, run_tool, system):
    """Answer with the cloud model. messages: N's history ending with the question; tools: N's tool list
    (same JSON format); run_tool(call) runs one of N's tools on this laptop. Raises Unavailable."""
    msgs = [{"role": "system", "content": system}]
    msgs += [{"role": m["role"], "content": m["content"]} for m in messages[-HISTORY:]]
    for _ in range(5):  # at most 5 rounds of tool use, like the local brain
        for model, label in ready():  # the big model first; if its free limit is used up, the next one
            try:
                # 2,500: room to read several emails aloud in full (reasoning counts towards it too)
                msg = _post({"model": model, "messages": msgs, "tools": tools, "reasoning_effort": "low",
                             "max_completion_tokens": 2500})
                _state["used"] = label
                break
            except Limited:
                continue
        else:
            raise Unavailable("every cloud model is at its free limit")
        calls = msg.get("tool_calls") or []
        if not calls:
            return unrepeat(msg.get("content") or "")
        msgs.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
        for c in calls:
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except ValueError:
                args = {}
            result = run_tool({"function": {"name": c["function"]["name"], "arguments": args}})
            msgs.append({"role": "tool", "tool_call_id": c["id"], "content": result})
    return "Sorry, I got stuck using my tools. Please ask again more simply."
