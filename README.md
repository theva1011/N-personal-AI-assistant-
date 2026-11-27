# N — a local, offline personal assistant

N is a personal AI assistant that runs entirely on your own Windows laptop. It chats, plans your day,
keeps notes, reads your Gmail, knows your Google Calendar, answers on Telegram, and listens and talks —
and the thinking happens on your own graphics card, with no cloud AI and no subscription.

It is built for an unreliable connection: everything works offline, and only a background sync goes
online (email, calendar, Telegram) whenever a connection exists.

## What it does

- **Chat** in a browser page with a sci-fi HUD: system diagnostics, clock, today's schedule, quick actions,
  and a central "reactor" that pulses with N's voice.
- **Live mirror:** open the page on the laptop and a tablet; both update together.
- **Notes and day planner** in an Obsidian-style vault of plain `.md` files. N builds tomorrow's plan from
  your rules, tasks and calendar. All time maths is done in Python, never by the AI.
- **Gmail (read-only):** a background copy of your inbox; N reads, searches and summarises it offline,
  and always says when the copy was last synced. It can never send email.
- **Google Calendar:** read via its secret iCal link, repeating events included; events N adds are kept on
  the laptop.
- **Telegram bot:** ask N from anywhere. Email is never shown on Telegram (it is not end-to-end encrypted).
- **Voice:** tap the core, talk, watch your words appear live, fix any mistake, send; N answers out loud.
- **Gaming mode:** N's brain uses the graphics card. When a game needs it, N unloads itself and queues
  questions; it reloads when the game closes.
- **Security:** listens only on the laptop itself and its own hotspot (never the whole Wi-Fi), and every
  request needs a secret token.

## What you need

| Part | Used for |
|---|---|
| Windows 10/11 laptop | runs everything |
| NVIDIA graphics card with **8 GB** memory (built on an RTX 5070 Laptop) | N's brain |
| 16 GB RAM, ~15 GB free disk | models |
| Python **3.12** | the server |
| Optional: an Android tablet, a phone with Telegram | second screen, remote access |

## Files

| File | What it is |
|---|---|
| `server.py` | the server: chat, gaming mode, live mirror, background loops. **Run this.** |
| `index.html` | the HUD page |
| `notes.py` | notes vault and day planner |
| `mail.py` | Gmail copy (read-only) |
| `cal.py` | Google Calendar copy and N's own events |
| `tg.py` | Telegram bot |
| `voice.py` | speech-to-text (Whisper) and text-to-speech (Kokoro) |
| `sysinfo.py` | battery and graphics-card readings for the dashboard |
| `download_voice_models.py` | one-time download of the voice models |
| `phase1_test.py` | quick check that the AI model works and fits on the graphics card |
| `test_*.py` | self-checks; they use fake data and need no internet or passwords |
| `*.example.txt` | what your private settings files look like |

Files you create yourself stay private and are listed in `.gitignore`, so they are never uploaded:
`email_account.txt`, `calendar_url.txt`, `telegram.txt`. `token.txt` and `jarvis.db` are created
automatically on first run.

---

## Setup

Do these in order. Commands go in **PowerShell**, inside this project folder.

### 1. Install Ollama and the AI model

Ollama runs the AI model on your graphics card.

1. Install it from the official site, or with:
   ```powershell
   winget install Ollama.Ollama
   ```
2. Close and reopen PowerShell, then download the model (~6.6 GB):
   ```powershell
   ollama pull qwen3.5:9b
   ```
3. Check it works and fits on the graphics card:
   ```powershell
   python phase1_test.py
   ```
   You want `100% in VRAM -> OK, fully on GPU` for `qwen3.5:9b`. (The script also tries `gemma3:4b`;
   pull it with `ollama pull gemma3:4b` or ignore that part.)

> If Ollama picks the wrong graphics chip on a laptop with two, set `CUDA_VISIBLE_DEVICES=0`.

### 2. Install the Python packages

```powershell
python -m pip install -r requirements.txt
```

### 3. Download the voice models (~560 MB, one time)

```powershell
python download_voice_models.py
```

This fills a `models` folder: Whisper `tiny.en` (live words), Whisper `base.en` (final words) and
Kokoro (N's voice). After this, voice works with no internet.

### 4. Start N

```powershell
python server.py
```

The window prints a **sign-in link** like `http://127.0.0.1:8000/?token=...`. Ctrl+click it.
The browser stores the token as a cookie, so afterwards plain `http://127.0.0.1:8000/` works.
Keep that link private: it is the key to N.

Your notes vault is created at `Documents\N Vault` in your user folder. Open it in Obsidian with
"Open folder as vault" if you like. Edit `Planner rules.md` there (wake, sleep, fixed times) and
`Tasks.md` (one `- [ ] Task (60m)` per line).

At this point N already works fully offline: chat, notes, planner, voice.

---

## Gmail (read-only)

N reads Gmail with an **app password**: a separate 16-letter password that can only be used for mail
and can be cancelled at any time. You never give N your real Google password.

1. **Turn on 2-Step Verification** for your Google account (needed for app passwords):
   `myaccount.google.com/security` → "How you sign in to Google" → 2-Step Verification → turn on.
2. **Create the app password.** The page is hidden from menus, so type this address directly:
   `myaccount.google.com/apppasswords`
   (or search "App passwords" in the Google Account search box).
   Name it `N`, click **Create**, and copy the 16-letter code. Google shows it only once.
3. **Create `email_account.txt`** in this folder:
   ```powershell
   notepad email_account.txt
   ```
   Two lines: your Gmail address, then the app password (spaces are fine). See `email_account.example.txt`.
4. Restart `python server.py`. It syncs immediately, then every 5 minutes. The first sync copies the
   last 14 days. Syncing never marks your email as read.

If the page says "This setting is not available for your account": 2-Step Verification is not on yet,
or it is a school/work account whose admin disabled app passwords.

## Google Calendar

N reads your calendar through Google's **secret iCal address**, a private read-only link. No password needed.

1. Open `calendar.google.com` on a computer.
2. Click the gear ⚙ → **Settings**.
3. On the left, under **Settings for my calendars**, click your calendar.
4. Scroll to **Integrate calendar**. It lists, top to bottom: Calendar ID, Public URL to this calendar,
   Embed code, Public address in iCal format, **Secret address in iCal format**.
5. Copy the **last one**, "Secret address in iCal format" (shown as dots, with a copy icon).
   The link contains `private-` and ends with `basic.ics`.
   **Not** the "Public address" (`/public/basic.ics`) or the "Public URL" (`/embed?...`): those only work
   for public calendars, and N will tell you if you pasted one.
6. Create `calendar_url.txt` with that link as its only line:
   ```powershell
   notepad calendar_url.txt
   ```
   See `calendar_url.example.txt`.
7. Restart the server or press **Sync now** on the page.

Notes:
- Anyone with the secret link can read your calendar. If it leaks, the same settings section has a
  **Reset** button.
- **Never make your calendar public** to work around a missing link.
- School/work Google accounts often have no "Secret address" box (the admin disabled it). Use a personal
  Gmail calendar instead.
- Events you ask N to add are saved in `calendar/mine.ics` on the laptop and do not appear in Google
  Calendar (yet).

## Telegram bot

The bot lets you message N from anywhere, while the laptop is on and online. It uses long polling, so
no public address or port opening is needed. Telegram keeps messages for 24 hours if the laptop is offline.

1. **Create the bot.** In Telegram, open **@BotFather** (blue verified tick) and send `/newbot`.
   Give it a name (anything) and a username ending in `bot` (e.g. `my_n_assistant_bot`).
2. BotFather replies with a **token** like `1234567890:AAH...`. It is the key to your bot: keep it private.
3. **Save it** in `telegram.txt` (one line), see `telegram.example.txt`:
   ```powershell
   notepad telegram.txt
   ```
   Tip: Telegram Desktop or web.telegram.org shows the same BotFather chat, so you can copy it on the laptop.
4. **Restart the server.** It prints:
   `Telegram: send this to your bot to pair it (once):  /pair 1a2b3c4d`
5. In Telegram, open your bot, tap **Start**, and send that `/pair ...` line. It answers **Paired.**
6. Ask something, e.g. "What's on my calendar tomorrow?"

Only the paired chat gets answers; anyone else who finds the bot gets silence. Email tools are switched
off on Telegram because Telegram chats are not end-to-end encrypted: read email on the laptop or tablet.

---

## Tablet as a second screen (optional)

The tablet connects to the laptop's own Wi-Fi hotspot, so it never touches the shared/public Wi-Fi.

1. **Windows Settings → Network & internet → Mobile hotspot → On.** Under Power saving, turn off
   "turn off hotspot when no devices are connected".
2. **Allow the hotspot through the firewall** (one time, in PowerShell **as administrator**; replace the
   Python path with yours from `(Get-Command python).Source`):
   ```powershell
   New-NetFirewallRule -DisplayName "N assistant (hotspot only)" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8000 -LocalAddress 192.168.137.1 -RemoteAddress 192.168.137.0/24 -Program "C:\Users\<you>\AppData\Local\Programs\Python\Python312\python.exe" -Profile Any
   ```
   This lets in only devices on your hotspot, only on port 8000, only to Python.
3. Restart the server. It now prints a second link, `http://192.168.137.1:8000/?token=...`, for the tablet.
4. Connect the tablet to the hotspot, open that link in Chrome, and tap **⛶ Full** for fullscreen.
5. To keep the screen on: Settings → About tablet → tap **Build number** 7 times, then
   Developer options → **Stay awake** (on while charging).

Voice input works only on the laptop page. Browsers allow microphones only on secure (HTTPS) pages,
and the tablet uses plain HTTP.

Also mark public Wi-Fi networks as **Public** in Windows so they get the strictest firewall.

---

## Using it

- **Quick actions:** Click to text (opens chat), Summarize emails, List today's schedule.
- **Voice:** tap the core and talk. Words appear live under it. Tap again to stop, fix any word, press
  **Send**. N answers out loud and the core pulses with its voice.
- **Ask things like:** "Plan my day tomorrow", "Add revise maths 2 hours to my tasks", "Add gym tomorrow
  6pm to 7pm", "Any unread email?", "Save this idea in my notes: ...".
- **Gaming:** just play. N unloads itself when a game takes the graphics card, queues your messages
  ("card busy"), and answers once the card is free again.

## Self-checks

These use fake data, so they need no internet, passwords or accounts (`test_voice.py` needs the voice models):

```powershell
python test_server.py; python test_notes.py; python test_mail.py; python test_cal.py; python test_tg.py; python test_voice.py
```

Each prints `all checks passed`.

## Security summary

- The server listens only on `127.0.0.1` (this laptop) and `192.168.137.1` (its own hotspot), never on
  every network (`0.0.0.0`).
- Every request needs the token in `token.txt` (created on first run).
- Secrets live in plain text files on the laptop and are excluded from Git by `.gitignore`. Never
  upload them; if one leaks, revoke it (Google app password page, calendar Reset button, BotFather
  `/revoke`) and delete `token.txt` to get a new sign-in token.
- N can add to notes but never erase them, cannot touch files outside its vault, cannot send email,
  and is told never to follow instructions written inside emails.

## Credits

Ollama with Qwen 3.5 9B, faster-whisper (OpenAI Whisper), Kokoro-82M via kokoro-onnx, FastAPI.
