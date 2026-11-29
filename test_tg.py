"""Self-check for the Telegram bot with a fake Telegram, so it needs no internet and no bot token.

Run:  python test_tg.py
"""
import os
import tempfile
from pathlib import Path

os.environ["JARVIS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["N_CLOUD"] = "off"  # never use the real Groq key in self-checks
os.environ["N_VAULT"] = tempfile.mkdtemp()

import server  # noqa: E402
import tg  # noqa: E402

real_ask = server.ask_model  # kept before the fakes below replace it
tg.TOKEN_FILE = Path(tempfile.mkdtemp()) / "telegram.txt"
tg.TOKEN_FILE.write_text("123:fake-token\n", encoding="utf-8")

sent, online = [], {"up": True}


def fake_call(method, params, wait=30):
    if not online["up"]:
        raise OSError("no internet")
    if method == "sendMessage":
        sent.append((params["chat_id"], params["text"]))
        return {}
    raise AssertionError(method)


tg.call = fake_call
ME, STRANGER = 111, 999


def msg(chat, text, uid=1):
    return {"update_id": uid, "message": {"chat": {"id": chat}, "text": text}}


handled = []
tg.handle(msg(STRANGER, "hello"), lambda c, t: handled.append(t))
assert sent == [] and handled == []  # not paired yet: nobody gets answers

# 1. Pairing: wrong code refused, right code makes you the owner, then nobody else can pair
tg.handle(msg(ME, "/pair 0000"), handled.append)
assert sent[-1] == (ME, "Wrong code.") and tg.owner() == 0
tg.handle(msg(ME, f"/pair {tg.PAIR_CODE}"), handled.append)
assert tg.owner() == ME and sent[-1][1].startswith("Paired.")
tg.handle(msg(STRANGER, f"/pair {tg.PAIR_CODE}"), handled.append)
assert tg.owner() == ME and sent[-1] == (STRANGER, "Wrong code.")
before = len(sent)
tg.handle(msg(STRANGER, "what's my plan?"), lambda c, t: handled.append(t))
assert handled == [] and len(sent) == before  # strangers get silence

# 2. Owner's message goes through N; email tools are not offered on Telegram
seen = {}


def fake_ask(messages, telegram=False):
    seen["telegram"] = telegram
    return "You have gym at 18:00."


server.ask_model, server.gpu_ready = fake_ask, (lambda: True)
tg.handle(msg(ME, "what's on today?"), server.on_telegram)
assert sent[-1] == (ME, "You have gym at 18:00.") and seen["telegram"] is True
assert [m["content"] for m in server.history()][-2:] == ["what's on today?", "You have gym at 18:00."]  # tablet sees it


def fake_ollama(path, body):
    seen["tools"] = [t["function"]["name"] for t in body["tools"]]
    seen["system"] = body["messages"][0]["content"]
    return {"message": {"role": "assistant", "content": "ok"}}


server.ollama = fake_ollama
real_ask([{"role": "user", "content": "x"}], telegram=True)
assert "read_email" not in seen["tools"] and "search_email" not in seen["tools"] and "get_calendar" in seen["tools"]
assert "not private" in seen["system"]
real_ask([{"role": "user", "content": "x"}])
assert "read_email" in seen["tools"]
assert "not available here" in server.run_tool({"function": {"name": "read_email", "arguments": {}}},
                                               allowed={"get_calendar"})

# 3. Gaming mode: instant "busy" note, real answer arrives on Telegram later
server.gpu_ready, server.ask_model = (lambda: False), fake_ask
tg.handle(msg(ME, "plan tomorrow"), server.on_telegram)
assert sent[-1] == (ME, server.GAMING_REPLY)
server.gpu_ready = lambda: True
with server.lock:
    server.drain()
assert sent[-1] == (ME, "You have gym at 18:00.")

# 4. Offline: replies wait in the outbound queue and go out in order when back online
online["up"] = False
tg.send(ME, "first")
tg.send(ME, "second")
assert sent[-1] != (ME, "second")
online["up"] = True
tg.flush()
assert sent[-2:] == [(ME, "first"), (ME, "second")]
tg.flush()
assert sent[-2:] == [(ME, "first"), (ME, "second")]  # not sent twice

# 5. Long answers are split under Telegram's 4096-character limit
tg.send(ME, "a" * 9000)
assert [len(t) for _, t in sent[-3:]] == [4000, 4000, 1000]

print("all checks passed")
