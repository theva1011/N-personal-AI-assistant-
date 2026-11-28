"""PC control: find and open your files, open apps, press media keys.

Limits, on purpose: files only inside your own user folders, and N never runs programs or scripts;
it opens files with their normal app (a song plays in your music player, a PDF opens in its viewer).
Apps come from the Start menu list, so N can only open what is installed.
"""
import ctypes
import difflib
import json
import os
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

HOME = Path.home()
NAMES = ("Desktop", "Documents", "Downloads", "Music", "Pictures", "Videos")
ROOTS = [p.resolve() for base in (HOME, HOME / "OneDrive") for p in (base / n for n in NAMES) if p.exists()]
# never opened: anything that runs code instead of showing a file
BLOCKED = {".exe", ".bat", ".cmd", ".com", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh",
           ".msi", ".msp", ".scr", ".pif", ".lnk", ".url", ".hta", ".cpl", ".jar", ".py", ".pyw", ".reg",
           ".dll", ".sys", ".appref-ms", ".application", ".gadget", ".inf", ".ws", ".sh", ".psc1", ".msc"}
SKIP_DIRS = {"node_modules", ".git", "__pycache__", "AppData", ".venv", "venv"}
MAX_RESULTS = 15
SEARCH_SECONDS = 6  # shortcut: very large folders are searched only for this long; upgrade with an index if slow

_apps, _apps_at = [], 0.0


def allowed(path):
    p = Path(path).resolve()
    return any(p == r or p.is_relative_to(r) for r in ROOTS)


def find_files(words):
    """Files and folders whose name contains every word, newest first."""
    terms = [w.lower() for w in str(words).split() if w][:6]
    if not terms:
        return "Give part of the file name to look for."
    found, end = [], time.time() + SEARCH_SECONDS
    for root in ROOTS:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
            for name in dirnames + filenames:
                if all(t in name.lower() for t in terms):
                    p = Path(dirpath) / name
                    try:
                        found.append((p.stat().st_mtime, p))
                    except OSError:
                        pass
            if time.time() > end:
                break
    if not found:
        return f"No files or folders named like '{words}' in your user folders."
    found.sort(reverse=True)
    lines = [f"{p} | {'folder' if p.is_dir() else f'{p.stat().st_size // 1024} KB'} | "
             f"{datetime.fromtimestamp(t):%d %b %Y}" for t, p in found[:MAX_RESULTS]]
    more = f"\n(+{len(found) - MAX_RESULTS} more; ask with more words)" if len(found) > MAX_RESULTS else ""
    return "\n".join(lines) + more


def open_file(path):
    """Open a file or folder from find_files with its normal app."""
    p = Path(str(path).strip().strip('"')).resolve()
    if not allowed(p):
        raise ValueError("I can only open things inside your Desktop, Documents, Downloads, Music, Pictures or Videos")
    if not p.exists():
        raise ValueError("that file doesn't exist (use find_files first)")
    if p.is_file() and p.suffix.lower() in BLOCKED:
        raise ValueError(f"I don't open {p.suffix} files: they run programs")
    os.startfile(p)  # Windows opens it with its default app, exactly like a double-click
    return f"Opened {p.name}."


def apps():
    """Installed apps from the Start menu (name, id), refreshed every 10 minutes."""
    global _apps, _apps_at
    if time.time() - _apps_at > 600:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"],
                             capture_output=True, text=True, timeout=30, creationflags=0x08000000).stdout
        _apps, _apps_at = [(a["Name"], a["AppID"]) for a in json.loads(out or "[]")], time.time()
    return _apps


# words people add that aren't part of the app's name ("open the Brave browser app")
FILLER = {"app", "application", "the", "my", "browser", "program", "software", "please", "open", "launch", "start"}
ALIASES = {"vs code": "visual studio code", "vscode": "visual studio code", "cmd": "command prompt",
           "explorer": "file explorer", "files": "file explorer", "this pc": "file explorer",
           "control panel": "control panel", "chrome": "google chrome", "edge": "microsoft edge",
           "teams": "microsoft teams", "calc": "calculator", "powershell": "windows powershell"}


def norm(text):
    words = [w for w in re.findall(r"[a-z0-9+#]+", str(text).lower()) if w not in FILLER]
    return " ".join(words)


def match_app(name, choices):
    """Best match, most certain first: exact name, starts with, contains, every word present, the app's
    whole name inside what was said ("brave browser" -> Brave), then a close spelling ("spotfy")."""
    n = norm(name)
    n = ALIASES.get(n, n)
    if not n:
        return []
    named = [(norm(c[0]), c) for c in choices]
    for test in (lambda a: a == n, lambda a: a.startswith(n), lambda a: n in a,
                 lambda a: all(w in a.split() for w in n.split()),
                 lambda a: a and all(w in n.split() for w in a.split())):
        hits = [c for a, c in named if test(a)]
        if hits:
            return sorted(hits, key=lambda c: -len(c[0]))  # "Google Chrome" before "Chrome"
    # 0.85: forgives a missing letter ("spotfy") but not a different app ("photoshop" is not "Photos")
    close = difflib.get_close_matches(n, [a for a, _ in named], n=1, cutoff=0.85)
    return [c for a, c in named if close and a == close[0]]


def open_app(name):
    hits = match_app(name, apps())
    if not hits:
        similar = difflib.get_close_matches(norm(name), [norm(a[0]) for a in apps()], n=3, cutoff=0.5)
        names = [a[0] for a in apps() if norm(a[0]) in similar]
        return f"No installed app called '{name}'." + (f" Similar apps: {', '.join(dict.fromkeys(names))}." if names else "")
    if len({h[0] for h in hits}) == 1:  # the same name twice (e.g. two "Photos") is one choice
        hits = hits[:1]
    if len(hits) > 1 and norm(hits[0][0]) != ALIASES.get(norm(name), norm(name)):
        if len(hits) > 6:
            return f"'{name}' matches {len(hits)} apps; be more specific."
        return "Several apps match: " + ", ".join(h[0] for h in hits) + ". Which one?"
    app_name, app_id = hits[0]
    subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"])
    return f"Opened {app_name}."


KEYS = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF}


def media(action):
    """Press a media key, like the keys on a keyboard: works with Spotify, YouTube, any player."""
    action = str(action).strip().lower().replace(" ", "_")
    if action not in KEYS:
        raise ValueError(f"action must be one of: {', '.join(KEYS)}")
    for _ in range(5 if action.startswith("volume") else 1):  # one volume press is only 2%
        ctypes.windll.user32.keybd_event(KEYS[action], 0, 0, 0)
        ctypes.windll.user32.keybd_event(KEYS[action], 0, 2, 0)  # 2 = key up
    return f"Pressed {action.replace('_', ' ')}."
