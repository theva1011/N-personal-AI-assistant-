# N — a local, offline personal assistant

N is a personal AI assistant that runs on your own Windows laptop. It chats, plans your day, keeps notes,
reads your Gmail (and reads it aloud), knows your Google Calendar, answers on Telegram, plays Spotify, and
listens and talks in a deep robot voice. The thinking happens on your own graphics card, or, if you add a
free Groq key, on a much bigger cloud model until its free limit runs out. No subscription.

It is built for an unreliable connection: everything works offline on the local brain, and only a
background sync (email, calendar, Telegram) and the optional cloud brain go online.

## What it does

- **Chat** in a sci-fi HUD: system diagnostics, clock, today's schedule, quick actions, and a big red
  robot face in the middle that glows and shakes while N talks, with N's last reply as subtitles and a
  glowing voice-feed wave underneath. Use your own HD picture for the face (see "Robot face").
- **Two brains, your choice:** a **🧠 Brain: Cloud / Local** switch. Cloud uses Groq's gpt-oss-120b
  (free key) and falls back to the local brain by itself when the free limit runs out; Local keeps
  everything on the laptop. Every reply is tagged with the brain that wrote it, and a **Cloud** row
  shows how many free tokens are left today.
- **Live mirror:** open the page on the laptop and a tablet; both update together.
- **Notes and day planner** in an Obsidian-style vault of plain `.md` files. N builds tomorrow's plan from
  your rules, tasks and calendar. All time maths is done in Python, never by the AI.
- **Gmail (read-only):** a background copy of your inbox; N reads, searches and summarises it, reads
  your unread emails aloud in full ("read my unread emails aloud"), and always says when the copy was
  last synced. It can never send email.
- **Google Calendar:** read via its secret iCal link, repeating events included; events N adds are kept on
  the laptop.
- **Telegram bot:** ask N from anywhere. Email is never shown on Telegram (it is not end-to-end encrypted).
- **Voice, hands-free:** just say "Hey N, what's on my calendar?". N hears it on the laptop (big Whisper on
  the graphics card, good with accents and slang, ~0.5 s), sends it straight away and answers out loud in
  a deep "devil robot" voice (Kokoro, made on the laptop). Or tap the face to talk without the wake word.
- **Laptop control:** "open Word", "open my resume", "pause the music", "next song". N opens apps and your
  own files, and presses media keys. It never runs programs or scripts.
- **Spotify (Premium):** "play Believer by Imagine Dragons" starts that exact song in the Spotify app.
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
| `N.pyw` | the desktop launcher with **Start the Assistant**. **Open this** (through its shortcut). |
| `make_shortcuts.py` | one-time: creates N's icon and the Desktop / Start-menu shortcuts |
| `server.py` | the server: chat, gaming mode, live mirror, background loops |
| `index.html` | the HUD page |
| `notes.py` | notes vault and day planner |
| `mail.py` | Gmail copy (read-only) |
| `cal.py` | Google Calendar copy and N's own events |
| `tg.py` | Telegram bot |
| `voice.py` | speech-to-text (Whisper) and text-to-speech (Kokoro) |
| `sysinfo.py` | battery and graphics-card readings for the dashboard |
| `pc.py` | laptop control: find and open your files, open apps, media keys |
| `quick.py` | clear commands ("play X", "pause", "open Chrome") done directly, without the AI model |
| `cloud.py` | optional cloud brain (Groq), with the local brain as automatic backup |
| `calc.py` | exact arithmetic for the AI (it never does maths itself) |
| `spotify.py` | play exact songs through Spotify's official Web API |
| `download_voice_models.py` | one-time download of the voice models |
| `phase1_test.py` | quick check that the AI model works and fits on the graphics card |
| `test_*.py` | self-checks; they use fake data and need no internet or passwords |
| `*.example.txt` | what your private settings files look like |

Files you create yourself stay private and are listed in `.gitignore`, so they are never uploaded:
`email_account.txt`, `calendar_url.txt`, `telegram.txt`, `spotify.txt`, `groq.txt`, `robot.png` (or
`.webp`/`.jpg`) and `voice_samples/`. `token.txt`, `jarvis.db` and `cloud_usage.json` are created
automatically.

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

### 3. Download the voice models (~2.2 GB, one time)

```powershell
python download_voice_models.py
```

This fills a `models` folder: Whisper `large-v3-turbo` (your words, on the graphics card), `tiny.en`
(live words while you talk), `base.en` (your words while a game has the graphics card) and Kokoro
(N's voice). After this, voice works with no internet. The NVIDIA libraries from step 2 let Whisper use
the graphics card; without them it quietly uses the processor (slower, less accurate).

### 4. Make N an app (one time)

```powershell
python make_shortcuts.py
```

This draws N's icon and puts an **N** shortcut on your Desktop and in the Start menu.

### 5. Start N

Open **N** from the Desktop or Start menu and press **Start the Assistant**. The launcher:

1. makes sure Ollama (the AI engine) is running, and starts it if not;
2. starts N's server hidden in the background;
3. opens N in its own app window (Microsoft Edge app mode: no address bar or tabs) and signs it in;
4. shows when N's brain is loaded on the graphics card (the first time after a restart can take ~45 s).

The launcher's **Server log** box shows what the server prints, such as the Telegram pairing code and
errors (sign-in links are hidden from it). **Open N** reopens the window. **Stop**, or closing the
launcher, stops N completely and frees the graphics card. "Restart N" below means: Stop, then Start.

Prefer the terminal? `python server.py` still works: it prints a sign-in link like
`http://127.0.0.1:8000/?token=...` to Ctrl+click. Keep that link private: it is the key to N.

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
4. Restart N. It syncs immediately, then every 5 minutes. The first sync copies the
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
7. Restart N, or press **Sync now** on the page.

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
4. **Restart N.** The launcher's Server log shows:
   `Telegram: send this to your bot to pair it (once):  /pair 1a2b3c4d`
5. In Telegram, open your bot, tap **Start**, and send that `/pair ...` line. It answers **Paired.**
6. Ask something, e.g. "What's on my calendar tomorrow?"

Only the paired chat gets answers; anyone else who finds the bot gets silence. Email tools are switched
off on Telegram because Telegram chats are not end-to-end encrypted: read email on the laptop or tablet.
Laptop control and Spotify are off on Telegram too, so a lost phone can't open things on your laptop.

## Cloud brain (optional, Groq)

N's own brain is a 9B model on your graphics card. With a free Groq key, real questions go to a much bigger
model in the cloud (gpt-oss-120b, about 13x larger), which answers in about a second. Everything else stays
on the laptop: voice, "Hey N", quick commands, laptop control, game mode.

1. Sign up at `console.groq.com`, open **API Keys**, **Create API Key**, copy it (starts with `gsk_`).
2. Save it in `groq.txt` (one line):
   ```powershell
   notepad groq.txt
   ```
3. Restart N. The dashboard's **Brain** row shows `Groq gpt-oss-120b · cloud`.

How it behaves:
- **Brain switch:** the **🧠 Brain: Cloud / Local** button (top right) picks the brain; N remembers it.
  Local keeps every question, email included, on the laptop.
- **Email uses the cloud brain too** (when the switch is on Cloud): the emails N reads to answer you are
  sent to Groq. N is told never to follow instructions written inside an email.
- **Free limits** (Groq's rate-limits page, Nov 2026): per model about 1,000 requests and 200,000 tokens a
  day, 8,000 tokens a minute. When gpt-oss-120b is at its limit, gpt-oss-20b answers; when both are, the
  local brain answers until Groq's "try again in" time. No Wi-Fi works the same way: local brain,
  automatically.
- **Limit monitor:** the dashboard's **Cloud** row shows the tokens left today across both models;
  hover it for each model's tokens and requests left. Groq reports requests left but not daily tokens,
  so N counts the tokens itself in `cloud_usage.json` (an estimate that resets at local midnight).
- **Which brain answered:** each reply in the chat is tagged `CLOUD · GPT-OSS-120B`, `LOCAL · QWEN3.5:9B`
  or `DIRECT COMMAND`, and the label next to the face shows it too.
- **Game mode:** cloud questions are still answered mid-game (they don't need your graphics card).
- No `groq.txt`, no cloud: N stays fully local, as before.
- **Speed:** N's log (`logs/server.log`) shows how long each answer took, e.g.
  `[time] chat 1.1s: waited 0.0s, checks 0.0s, answer 1.1s` and `[time] groq gpt-oss-120b 0.9s`.

## Robot face and voice

- **Face:** the HUD draws a robot face. For a photo-real one, save your own HD picture of a robot head
  (front view, black or transparent background, no text) as `robot.png` (or `robot.webp` / `robot.jpg`)
  in this folder and restart N. It blends into the background, glows brighter and shakes while N talks.
  The picture is git-ignored, so it stays on your laptop.
- **Voice:** Kokoro's deepest voice (`am_onyx`, set in `voice.py`) made a little fast, then played slower
  so it drops about 3 semitones, with a robot buzz, a metallic echo and some grit added in the page.
  Tune or turn it off with `ROBOT` near the top of the voice code in `index.html` (`ROBOT = null` gives
  the plain voice).
- **Reading aloud:** say or type "read my unread emails aloud" (or "read it out loud"): N reads the whole
  reply, not just the first 3 sentences. It reads the 5 newest unread emails, each cut at 1,500
  characters, and says how many more are waiting.

## Laptop control

Works out of the box, no setup. Just ask:

- **Apps:** "open Spotify", "open Word", "open Google Chrome". N opens any app from your Start menu; if a
  name matches several apps, it asks which.
- **Files and folders:** "open my resume", "open the College folder", "play the song Believer from my
  music". N searches by name in Desktop, Documents, Downloads, Music, Pictures and Videos (and their
  OneDrive versions), then opens the file with its normal app, like a double-click.
- **Media keys:** "pause", "next song", "previous", "volume up/down", "mute". These work with any
  player: Spotify, YouTube in a browser, VLC...

Clear commands ("play Believer by Imagine Dragons", "pause", "next song", "open Chrome") skip the AI model
and run straight away (~1.5 s), so the model can't talk itself out of doing them. Everything else
("open my resume", questions) goes to the model as usual.

Limits, on purpose: N never opens anything outside those folders, and never opens programs or scripts
(`.exe`, `.bat`, `.ps1`, `.py`, shortcuts...), so a confused request or a sneaky email can't make it run code.

## Spotify (Premium)

N plays exact songs through Spotify's official Web API. Spotify only allows remote play for **Premium**
accounts. Setup is one time, about 5 minutes, and free:

1. Go to `developer.spotify.com/dashboard` and log in with your Spotify account. Accept the developer
   terms if asked.
2. Click **Create app** and fill in:
   - **App name:** `N` (anything). **App description:** `My personal assistant`.
   - **Redirect URI:** exactly `http://127.0.0.1:8000/spotify/callback`, then click **Add**.
     (Spotify requires `127.0.0.1` here; `localhost` is not accepted.)
   - **Which API/SDKs are you planning to use?** tick **Web API**.
   - Tick the terms box, then **Save**.
3. Open the new app's **Settings** and copy the **Client ID** (a 32-character code). You do **not** need
   the Client secret: N uses the secure PKCE sign-in, which needs no secret.
4. Save the Client ID in `spotify.txt` (one line), see `spotify.example.txt`:
   ```powershell
   notepad spotify.txt
   ```
5. Restart N. On the dashboard, next to **Music**, press **Connect**, log in to Spotify if asked, and press
   **Agree**. You come back to N and it shows **Spotify connected**. This is needed only once.
6. Ask: "play Believer by Imagine Dragons", "play the album Evolve", "play a lofi beats playlist".

If the Spotify app is closed, N opens it first and then plays (allow a few seconds). N plays on this
laptop's Spotify app, even if your phone was the last device playing.

To disconnect, remove N under **Apps** on your Spotify account page (`spotify.com/account`).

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
3. Restart N. The server now also listens on the hotspot.
4. Connect the tablet to the hotspot and, in Chrome, open `http://192.168.137.1:8000/?token=` followed by
   the contents of `token.txt` (one time; Chrome then remembers). Tap **⛶ Full** for fullscreen.
5. To keep the screen on: Settings → About tablet → tap **Build number** 7 times, then
   Developer options → **Stay awake** (on while charging).

Voice input works only on the laptop page. Browsers allow microphones only on secure (HTTPS) pages,
and the tablet uses plain HTTP.

Also mark public Wi-Fi networks as **Public** in Windows so they get the strictest firewall.

---

## Using it

- **Quick actions:** Click to text (opens chat), Summarize emails, List today's schedule.
- **Hands-free ("👂 Hey N: on", top right):** say **"Hey N"** then your request in one go: "Hey N, play
  Believer". Or say just "Hey N", wait for "Yes?", then your request. Your words go to N at once and show
  as subtitles under the face. N ignores everything that doesn't start with "Hey N" (roommates, videos);
  while N is talking, only "Hey N ..." or "stop" interrupts it. Listening happens on the laptop; nothing
  is sent online. Turn it off with the same button. The first time, the window asks for microphone
  permission: allow it.
- **Tap to talk:** tap the face and talk. Words appear live in the box under it. You can type in that box any
  time, even while still talking: once you edit, N keeps your words instead of replacing them. Tap the
  face to stop, fix anything, press **Send** (or Enter). N answers out loud and the face reacts to its voice.
- **Ask things like:** "Plan my day tomorrow", "Add revise maths 2 hours to my tasks", "Add gym tomorrow
  6pm to 7pm", "Any unread email?", "Read my unread emails aloud", "Save this idea in my notes: ...",
  "Open my resume", "Play Believer by Imagine Dragons", "Next song", "What is 15% of 2400?".
- **Gaming:** before a game, tap **🎮 Game mode** (top right). N's brain and big Whisper leave the graphics
  card at once (~7 GB freed) and stay off until you tap it again (N is back in ~10 s). Music and app
  commands ("Hey N, next song") still work during the game; questions wait until Game mode is off.
  If you forget, N also notices a game taking the card and steps aside by itself.

## Self-checks

These use fake data, so they need no internet, passwords or accounts (`test_voice.py` needs the voice models):

```powershell
python test_server.py; python test_notes.py; python test_mail.py; python test_cal.py; python test_tg.py; python test_pc.py; python test_quick.py; python test_cloud.py; python test_voice.py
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
- With the brain on **Cloud**, your questions, recent chat and the emails N reads for an answer go to
  Groq. Switch to **Local** to keep everything on the laptop. Voice (listening and speaking) never
  leaves the laptop.

## Credits

Ollama with Qwen 3.5 9B, Groq (gpt-oss-120b / gpt-oss-20b), faster-whisper (OpenAI Whisper),
Kokoro-82M via kokoro-onnx, FastAPI.
