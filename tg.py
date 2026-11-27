"""Telegram bot, by long polling (getUpdates). No webhooks: the laptop never has a public address.

Telegram keeps messages for 24 hours while the laptop is offline, so they arrive late rather than never.
Only the paired owner gets answers; anyone else who finds the bot gets silence.
Telegram chats are not end-to-end encrypted, so server.py keeps email out of them.
"""
import json
import secrets
import time
import urllib.request
from pathlib import Path

import mail

TOKEN_FILE = Path(__file__).parent / "telegram.txt"  # one line: the bot token from @BotFather
PAIR_CODE = secrets.token_hex(4)  # shown in the server window; send "/pair <code>" to the bot once
CHUNK = 4000  # Telegram's limit is 4096 characters per message


def token():
    if not TOKEN_FILE.exists():
        return None
    return TOKEN_FILE.read_text(encoding="utf-8").strip() or None


def call(method, params, wait=30):
    req = urllib.request.Request(f"https://api.telegram.org/bot{token()}/{method}",
                                 json.dumps(params).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=wait) as r:
        body = json.load(r)
    if not body.get("ok"):
        raise RuntimeError(body.get("description", "Telegram error"))
    return body["result"]


def owner():
    return int(mail.get("tg_owner") or 0)


def send(chat_id, text):
    """Send now if online; otherwise keep it in the outbound queue for the next flush()."""
    text = text or "(empty reply)"
    for part in [text[i:i + CHUNK] for i in range(0, len(text), CHUNK)]:
        mail.query("INSERT INTO outbound (kind, payload, created_at) VALUES ('telegram', ?, ?)",
                   json.dumps({"chat_id": chat_id, "text": part}), mail.now())
    flush()


def flush():
    """Deliver queued Telegram messages in order; stop at the first failure and retry later."""
    for row in mail.query("SELECT id, payload FROM outbound WHERE kind = 'telegram' AND status = 'pending' ORDER BY id"):
        try:
            call("sendMessage", json.loads(row["payload"]), wait=10)  # short: this can run while N holds its lock
        except Exception as e:
            mail.put("tg_last_error", str(e))
            return
        mail.query("UPDATE outbound SET status = 'done' WHERE id = ?", row["id"])


def handle(update, on_message):
    msg = update.get("message") or {}
    text, chat = (msg.get("text") or "").strip(), (msg.get("chat") or {}).get("id")
    if not text or not chat:
        return
    if text.startswith("/pair"):
        code = text.split(maxsplit=1)[1].strip() if " " in text else ""
        if owner() == chat:
            send(chat, "Already paired.")
        elif not owner() and secrets.compare_digest(code.encode(), PAIR_CODE.encode()):
            mail.put("tg_owner", str(chat))
            send(chat, "Paired. Message me anytime. Email stays off Telegram: read it on the tablet.")
        else:
            send(chat, "Wrong code.")
        return
    if chat != owner():
        return  # strangers get silence
    if text == "/start":
        send(chat, "Hi, I'm N. Ask me about your plan, notes or calendar.")
        return
    on_message(chat, text)


def poll_loop(on_message):
    """Background: ask Telegram for new messages, waiting up to 50 s each time (long polling)."""
    while True:
        if not token():
            time.sleep(60)
            continue
        try:
            flush()
            updates = call("getUpdates", {"offset": int(mail.get("tg_offset") or 0), "timeout": 50,
                                          "allowed_updates": ["message"]}, wait=60)
            mail.put("tg_last_error", "")
            for u in updates:
                # saved before handling, so one message that crashes N is not re-delivered forever
                mail.put("tg_offset", str(u["update_id"] + 1))
                try:
                    handle(u, on_message)
                except Exception as e:
                    print("telegram message failed:", e)
        except Exception as e:  # offline, Wi-Fi down, Telegram unreachable: try again shortly
            mail.put("tg_last_error", str(e))
            time.sleep(30)
