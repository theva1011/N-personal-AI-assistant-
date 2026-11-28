"""N launcher: a small window with "Start the Assistant".

It does what you used to type: makes sure Ollama runs, starts server.py hidden in the background, waits until
it answers, then opens N in its own app window (Edge app mode: no address bar or tabs). Closing this
launcher stops N and frees the graphics card. Opened by the desktop shortcut (make_shortcuts.py) through
pythonw, so no black console window appears.
"""
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8000"
OLLAMA = "http://127.0.0.1:11434"
MODEL = "qwen3.5:9b"
LOG = HERE / "logs" / "server.log"
PROFILE = HERE / ".app-profile"  # N's own browser profile: keeps its sign-in cookie and mic permission
PYTHON = Path(sys.executable).with_name("python.exe")  # pythonw runs this window; the server needs real output
NO_WINDOW = 0x08000000  # Windows CREATE_NO_WINDOW: start without a console window

BG, PANEL, LINE, RED, AMBER, TEXT, MUTED = "#0b0605", "#1c0c0a", "#5a2219", "#ff5a43", "#ffad5c", "#ffe3d9", "#d59a8b"
FONT = "Bahnschrift"


def answers(url):
    """True if something answers at url (any HTTP reply, even 'not signed in', counts)."""
    try:
        urllib.request.urlopen(url, timeout=2).close()
        return True
    except urllib.error.HTTPError:
        return True
    except OSError:
        return False


def find(*candidates):
    return next((str(p) for p in candidates if p and Path(p).exists()), None)


def edge():
    return find(*(Path(os.environ.get(v, "")) / "Microsoft/Edge/Application/msedge.exe"
                  for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")))


def ollama_exe():
    return find(shutil.which("ollama"), Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe")


class Launcher:
    def __init__(self, root):
        self.root, self.server, self.window, self.busy = root, None, None, False
        root.title("N")
        root.configure(bg=BG)
        root.geometry("560x620")
        root.minsize(480, 520)
        if (HERE / "N.ico").exists():
            root.iconbitmap(str(HERE / "N.ico"))

        tk.Label(root, text="N", font=(FONT, 44, "bold"), fg=RED, bg=BG).pack(pady=(22, 0))
        tk.Label(root, text="PERSONAL ASSISTANT", font=(FONT, 11), fg=MUTED, bg=BG).pack()
        self.status = tk.Label(root, text="● Stopped", font=(FONT, 13), fg=MUTED, bg=BG)
        self.status.pack(pady=(14, 10))

        self.main = self.button("▶  START THE ASSISTANT", self.on_main, big=True)
        self.main.pack(fill="x", padx=40, pady=(0, 10))
        self.stop_btn = self.button("■  STOP", self.on_stop)
        self.stop_btn.pack(fill="x", padx=40)
        self.stop_btn.configure(state="disabled")

        self.steps = {}
        box = tk.Frame(root, bg=BG)
        box.pack(fill="x", padx=40, pady=(16, 6))
        for key, label in (("ollama", "AI engine (Ollama)"), ("server", "N's server"), ("window", "N's window"),
                           ("brain", "N's brain (AI model): first load after a restart can take ~45 s")):
            row = tk.Label(box, text=f"○  {label}", font=(FONT, 11), fg=MUTED, bg=BG, anchor="w")
            row.pack(fill="x")
            self.steps[key] = (row, label)

        tk.Label(root, text="SERVER LOG", font=(FONT, 9), fg=RED, bg=BG, anchor="w").pack(fill="x", padx=40, pady=(8, 2))
        self.log = tk.Text(root, height=9, bg=PANEL, fg=MUTED, insertbackground=TEXT, relief="flat", wrap="word",
                           font=("Cascadia Mono", 9), highlightthickness=1, highlightbackground=LINE)
        self.log.pack(fill="both", expand=True, padx=40, pady=(0, 20))
        self.log.configure(state="disabled")

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.todo = queue.Queue()
        self.pump()
        self.refresh()
        if answers(URL):  # already started some other way (e.g. from a terminal)
            self.set_status("● Running (started elsewhere)", AMBER)
            self.main.configure(text="▶  OPEN N")

    def button(self, text, cmd, big=False):
        return tk.Button(self.root, text=text, command=cmd, font=(FONT, 15 if big else 11, "bold"),
                         fg=TEXT if big else AMBER, bg="#3a130e" if big else PANEL, activebackground=RED,
                         activeforeground=BG, relief="flat", bd=0, cursor="hand2", pady=14 if big else 8,
                         highlightthickness=1, highlightbackground=RED)

    # ---------- small UI helpers (only ever called on the Tk thread via after()) ----------
    def set_status(self, text, colour=TEXT):
        self.status.configure(text=text, fg=colour)

    def step(self, key, state):
        row, label = self.steps[key]
        mark, colour = {"wait": ("◌", AMBER), "ok": ("✔", RED), "fail": ("✖", "#ff7b6b"), "off": ("○", MUTED)}[state]
        row.configure(text=f"{mark}  {label}", fg=colour)

    def ui(self, fn, *args, **kwargs):
        """Called from the starter thread: Tk may only be touched by its own thread, so queue it."""
        self.todo.put((fn, args, kwargs))

    def pump(self):
        while not self.todo.empty():
            fn, args, kwargs = self.todo.get()
            fn(*args, **kwargs)
        self.root.after(100, self.pump)

    def refresh(self):
        """Every second: show the end of the server log (Telegram pairing code, errors)."""
        try:
            tail = LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-60:] if LOG.exists() else []
            text = "\n".join(line for line in tail if "token=" not in line)  # keep the sign-in key off the screen
            if text != self.log.get("1.0", "end-1c"):
                self.log.configure(state="normal")
                self.log.delete("1.0", "end")
                self.log.insert("end", text)
                self.log.see("end")
                self.log.configure(state="disabled")
        except OSError:
            pass
        if self.server and self.server.poll() is not None and not self.busy:
            self.server = None
            self.set_status("● Stopped: the server exited (see log)", "#ff7b6b")
            self.step("server", "fail")
            self.main.configure(text="▶  START THE ASSISTANT", state="normal")
            self.stop_btn.configure(state="disabled")
        self.root.after(1000, self.refresh)

    # ---------- actions ----------
    def on_main(self):
        if answers(URL):
            self.open_window()
            return
        self.busy = True
        self.main.configure(state="disabled")
        threading.Thread(target=self.start, daemon=True).start()

    def start(self):
        try:
            self.ui(self.set_status, "● Starting…", AMBER)
            # 1. Ollama: the AI engine. Usually already running from Windows startup.
            self.ui(self.step, "ollama", "wait")
            if not answers(OLLAMA + "/api/version"):
                exe = ollama_exe()
                if not exe:
                    raise RuntimeError("Ollama is not installed (see README, step 1).")
                subprocess.Popen([exe, "serve"], creationflags=NO_WINDOW,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.wait_for(OLLAMA + "/api/version", 30, "Ollama did not start.")
            self.ui(self.step, "ollama", "ok")

            # 2. N's server, hidden, its output going to logs/server.log
            self.ui(self.step, "server", "wait")
            LOG.parent.mkdir(exist_ok=True)
            out = open(LOG, "w", encoding="utf-8")
            self.server = subprocess.Popen([str(PYTHON), "-u", "server.py"], cwd=HERE, stdout=out,
                                           stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
                                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            self.wait_for(URL, 60, "N's server did not start (see log).", self.server)
            self.ui(self.step, "server", "ok")

            # 3. N's window
            self.ui(self.open_window)
            self.ui(self.set_status, "● Running", RED)
            self.ui(self.main.configure, text="▶  OPEN N", state="normal")
            self.ui(self.stop_btn.configure, state="normal")

            # 4. the server loads N's brain onto the graphics card by itself; show when it's ready
            self.busy = False  # started: from here a server crash must show up in the window
            self.ui(self.step, "brain", "wait")
            end = time.time() + 180
            while time.time() < end and self.server:
                if self.brain_loaded():
                    self.ui(self.step, "brain", "ok")
                    break
                time.sleep(2)
        except Exception as e:
            self.ui(self.set_status, f"● {e}", "#ff7b6b")
            self.ui(self.main.configure, state="normal")
            for key in ("ollama", "server"):
                self.ui(self.step, key, "off")
        finally:
            self.busy = False

    def brain_loaded(self):
        try:
            with urllib.request.urlopen(OLLAMA + "/api/ps", timeout=3) as r:
                return any(m["name"] == MODEL for m in json.load(r)["models"])
        except OSError:
            return False

    def wait_for(self, url, seconds, error, proc=None):
        end = time.time() + seconds
        while time.time() < end:
            if answers(url):
                return
            if proc and proc.poll() is not None:
                break  # the process died: no point waiting
            time.sleep(0.5)
        raise RuntimeError(error)

    def open_window(self):
        browser = edge()
        if not browser:
            self.set_status("● Microsoft Edge not found: open http://127.0.0.1:8000 in a browser", AMBER)
            return
        token = (HERE / "token.txt").read_text().strip()  # signs this window in; never shown on screen
        self.window = subprocess.Popen([browser, f"--app={URL}/?token={token}", f"--user-data-dir={PROFILE}",
                                        "--no-first-run", "--window-size=1280,800",
                                        # lets "Hey N" listening start by itself, without a click first
                                        "--autoplay-policy=no-user-gesture-required"])
        self.step("window", "ok")

    def on_stop(self):
        self.stop()
        self.set_status("● Stopped", MUTED)
        self.main.configure(text="▶  START THE ASSISTANT", state="normal")
        self.stop_btn.configure(state="disabled")
        for key in self.steps:
            self.step(key, "off")

    def stop(self):
        if self.window and self.window.poll() is None:
            self.window.terminate()
        if self.server and self.server.poll() is None:
            self.server.terminate()  # SQLite keeps every finished write safe even on a hard stop
            self.server.wait(10)
        self.server = None
        try:  # free the graphics card: N's brain is set to stay loaded while N runs
            req = urllib.request.Request(OLLAMA + "/api/generate", f'{{"model": "{MODEL}", "keep_alive": 0}}'.encode(),
                                         {"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=10).close()
        except OSError:
            pass

    def on_close(self):
        self.stop()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    Launcher(root)
    root.mainloop()
