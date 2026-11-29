"""Self-check for the cloud brain (cloud.py): routing, email privacy, fallback. Groq itself is faked.

Run:  python test_cloud.py
"""
import io
import json
import os
import tempfile
import urllib.error
from pathlib import Path

os.environ["JARVIS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["N_VAULT"] = tempfile.mkdtemp()

import cloud  # noqa: E402
import server  # noqa: E402

cloud.KEY_FILE = Path(tempfile.mkdtemp()) / "groq.txt"
cloud.USAGE_FILE = Path(tempfile.mkdtemp()) / "cloud_usage.json"  # never touch the real counter

# 1. No key: N is fully local, as before
assert not cloud.usable("what's the capital of France") and cloud.status()["brain"] == "local"
cloud.KEY_FILE.write_text("gsk_test\n")
assert cloud.usable("what's the capital of France") and cloud.status()["brain"] == "cloud"

# 2. Email questions go to the cloud too (your choice; the Local switch keeps them on the laptop)
for q in ("Any unread emails?", "summarize my mail", "what's in my inbox", "check Gmail"):
    assert cloud.usable(q), q

# 3. A tool round trip in Groq's format; the email tools and earlier email lines are sent along
sent = []
replies = iter([
    {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "get_calendar", "arguments": '{"day": "today"}'}}]}}]},
    {"choices": [{"message": {"role": "assistant", "content": "You have dinner at 7. 😊"}}]},
])


class Resp(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def fake_urlopen(req, timeout, context):
    sent.append(json.loads(req.data))
    return Resp(json.dumps(next(replies)).encode())


cloud.urllib.request.urlopen = fake_urlopen
ran = []
server.TOOL_FUNCS["get_calendar"] = lambda day="today", days="1": (ran.append(day), "19:00-21:00 Dinner")[1]
history = [{"role": "user", "content": "any new email?"}, {"role": "assistant", "content": "One email from the bank."},
           {"role": "user", "content": "Am I free this evening?"}]  # needs thinking: not a quick command
assert server.ask_model(history) == "You have dinner at 7."  # emoji stripped too
assert server.last_brain == "cloud · gpt-oss-120b"
assert ran == ["today"]
first = sent[0]
assert first["model"] == "openai/gpt-oss-120b"
assert {"read_email", "search_email"} <= {t["function"]["name"] for t in first["tools"]}
assert any("bank" in m["content"] for m in first["messages"] if m["role"] == "assistant")
assert sent[1]["messages"][-1] == {"role": "tool", "tool_call_id": "c1", "content": "19:00-21:00 Dinner"}

# 4. Groq limit or offline: the local brain answers, and the cloud rests a minute
def limited(req, timeout, context):
    raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {"retry-after": "5"}, io.BytesIO(b"{}"))


cloud.urllib.request.urlopen = limited
server.ollama = lambda path, body=None: {"message": {"role": "assistant", "content": "local answer"}}
assert server.ask_model([{"role": "user", "content": "tell me a fact"}]) == "local answer"
assert not cloud.usable("tell me a fact") and cloud.status()["brain"] == "local" and "limit" in cloud.status()["note"]
assert server.last_brain == "local · qwen3.5:9b"
cloud._rest.clear()

# 4b. Only the big model is at its limit: the smaller cloud model answers, not the local brain
asked = []


def big_limited(req, timeout, context):
    model = json.loads(req.data)["model"]
    asked.append(model)
    if model == "openai/gpt-oss-120b":
        return limited(req, timeout, context)
    return Resp(json.dumps({"choices": [{"message": {"role": "assistant", "content": "from 20b"}}]}).encode())


cloud.urllib.request.urlopen = big_limited
assert server.ask_model([{"role": "user", "content": "tell me a fact"}]) == "from 20b"
assert asked == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"] and cloud.used() == "Groq gpt-oss-20b"
assert cloud.status()["label"] == "Groq gpt-oss-20b"  # the big one rests; the dashboard shows the one in use
asked.clear()
server.ask_model([{"role": "user", "content": "another fact"}])
assert asked == ["openai/gpt-oss-20b"]  # the resting model isn't even asked
cloud._rest.clear()
cloud._state["until"] = 0
cloud.urllib.request.urlopen = lambda req, timeout, context: (_ for _ in ()).throw(urllib.error.URLError("offline"))
assert server.ask_model([{"role": "user", "content": "tell me a fact"}]) == "local answer"
assert "reachable" in cloud.status()["note"]

# 5. Game mode: a cloud question is still answered; if the cloud fails, it waits (no loading the local brain)
cloud._state["until"] = 0
replies = iter([{"choices": [{"message": {"role": "assistant", "content": "Paris."}}]}])
cloud.urllib.request.urlopen = fake_urlopen
server.mail.put("game_mode", "1")
assert server.ask_model([{"role": "user", "content": "capital of France?"}]) == "Paris."
cloud.urllib.request.urlopen = limited
try:
    server.ask_model([{"role": "user", "content": "another fact"}])
    raise AssertionError("loaded the local brain during game mode")
except OSError:
    pass
server.mail.put("game_mode", "0")

# 5b. Daily limit used up: N stays local until Groq's own "try again in", instead of retrying every minute
assert cloud.wait_from("Rate limit reached ... Please try again in 2h13m4.5s. Need more tokens?") == 2 * 3600 + 13 * 60 + 4.5
assert cloud.wait_from("Please try again in 7.66s.") == 7.66
assert cloud.wait_from("no hint here") == 0.0
cloud._rest.clear()
cloud._state["until"] = 0


def daily_limited(req, timeout, context):
    body = b'{"error": {"message": "Rate limit reached on tokens per day (TPD). Please try again in 3h20m0s."}}'
    raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(body))


cloud.urllib.request.urlopen = daily_limited
assert server.ask_model([{"role": "user", "content": "tell me a fact"}]) == "local answer"
for model, _ in cloud.MODELS:
    assert cloud._rest[model] - cloud.time.time() > 3 * 3600  # both models rest about 3h20m, not one minute
assert not cloud.usable("tell me a fact") and "local brain until about" in cloud.status()["note"]
cloud._rest.clear()

# 5c. Limit monitor: requests left come from Groq's headers, tokens used today are counted by N
cloud._rest.clear()
cloud._state["until"] = 0


class Counted(Resp):
    headers = {"x-ratelimit-remaining-requests": "987", "x-ratelimit-limit-requests": "1000"}


cloud.urllib.request.urlopen = lambda req, timeout, context: Counted(json.dumps(
    {"choices": [{"message": {"role": "assistant", "content": "Why did the robot cross the road?"}}],
     "usage": {"total_tokens": 1500}}).encode())
server.ask_model([{"role": "user", "content": "tell me a joke"}])
big = cloud.limits()[0]
assert (big["model"], big["requests_left"], big["requests_limit"]) == ("gpt-oss-120b", 987, 1000)
assert big["tokens_left"] == cloud.TOKENS_A_DAY - 1500 and cloud.status()["limits"][0] == big

# 5d. Brain switch on Local: questions never reach the cloud, even with a key and free limit left
server.mail.put("brain_mode", "local")
assert not server.cloud_on("tell me a joke") and server.brain_status()["brain"] == "local"
assert server.ask_model([{"role": "user", "content": "tell me a joke"}]) == "local answer"
assert server.last_brain.startswith("local")
server.mail.put("brain_mode", "cloud")
assert server.cloud_on("tell me a joke") and server.brain_status()["mode"] == "cloud"

# 6. Repeated sentences removed; lists and normal text untouched
assert cloud.unrepeat("Task added, Sir.Done.Task added, Sir.") == "Task added, Sir. Done."
assert cloud.unrepeat("Yes. You are free.") == "Yes. You are free."

# 7. calculate: exact maths, and nothing but maths
import calc  # noqa: E402

assert calc.calculate("15% * 2400") == "15% * 2400 = 360"
assert calc.calculate("2400*15/100") == "2400*15/100 = 360"
assert calc.calculate("sqrt(2) * 3").startswith("sqrt(2) * 3 = 4.24264")
assert calc.calculate("1,200 × 3") == "1,200 × 3 = 3600"
for bad in ("__import__('os').system('dir')", "open('x')", "2 ** 100000", "[1]*9", "x + 1"):
    try:
        calc.calculate(bad)
        raise AssertionError(f"accepted {bad}")
    except (ValueError, SyntaxError):
        pass

print("all checks passed")
