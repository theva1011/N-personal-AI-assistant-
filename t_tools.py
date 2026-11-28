"""Toolbox for T, the Claude artifact: runs ONE of N's laptop tools and prints the result as JSON.

T's page (installed as a desktop app from the Claude app) starts this script and sends the request on stdin:
    {"tool": "play_music", "args": {"what": "Believer Imagine Dragons"}}
and reads one line back:  {"ok": true, "result": "..."}   or   {"ok": false, "error": "..."}

It uses N's own modules directly, so N's server and N's brain don't need to be running.
Same limits as N: files only in your user folders, never running programs or scripts.
"""
import json
import os
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.chdir(HERE)  # N's modules find their files (token, calendar, models) next to themselves
DB = Path(os.environ.get("JARVIS_DB", HERE / "jarvis.db"))


def query(sql, *args):  # the same small SQLite helper N's server uses
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        with con:
            return con.execute(sql, args).fetchall()
    finally:
        con.close()


import mail  # noqa: E402

mail.setup(query)
import cal  # noqa: E402
import notes  # noqa: E402
import pc  # noqa: E402
import spotify  # noqa: E402

cal.setup()

TOOLS = {
    "now_playing": spotify.now_playing, "play_music": spotify.play_music, "spotify_control": spotify.control,
    "open_app": pc.open_app, "find_files": pc.find_files, "open_file": pc.open_file, "media": pc.media,
    "get_calendar": cal.get_calendar, "add_event": cal.add_event,
    "read_note": notes.read_note, "write_note": notes.write_note, "build_day_plan": notes.build_day_plan,
    "read_email": mail.read_email, "search_email": mail.search_email,
}


def run(request):
    name, args = request.get("tool"), request.get("args") or {}
    if name not in TOOLS:
        return {"ok": False, "error": f"unknown tool {name!r}"}
    try:
        return {"ok": True, "result": str(TOOLS[name](**args))}
    except Exception as e:  # reported back to Claude, which tells you what went wrong
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


if __name__ == "__main__":
    try:  # utf-8-sig: Windows tools may put an invisible byte-order mark in front
        req = json.loads(sys.stdin.buffer.read().decode("utf-8-sig") or "{}")
    except ValueError:
        req = {}
    print(json.dumps(run(req)))  # ASCII-only JSON: safe whatever the console's code page
