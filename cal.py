"""Calendar: a read-only copy of Google Calendar (its secret iCal link) plus N's own local events.

fetch() is the only code that goes online. Everything else reads the two .ics files on disk.
Named cal.py because "calendar" is already a Python standard-library module.
"""
import json
import urllib.request
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path

import icalendar
import recurring_ical_events

import mail
import notes

HERE = Path(__file__).parent
URL_FILE = HERE / "calendar_url.txt"  # one line: Google Calendar's "Secret address in iCal format"
GOOGLE_ICS = HERE / "calendar" / "google.ics"  # downloaded copy, replaced on each sync
MINE_ICS = HERE / "calendar" / "mine.ics"  # events N adds; never overwritten by a sync


def setup():
    mail.query("""CREATE TABLE IF NOT EXISTS outbound (
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL)""")


def save(path, data):
    """Write via a temp file so a crash or half download never leaves a broken calendar."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def fetch():
    """Download the Google Calendar copy. Returns a short result line. Never raises."""
    mail.put("cal_last_attempt", mail.now())
    try:
        if not URL_FILE.exists():
            raise RuntimeError("no calendar link set up yet (calendar_url.txt is missing)")
        url = URL_FILE.read_text(encoding="utf-8").strip()
        if not url.startswith("https://"):
            raise RuntimeError("calendar_url.txt must hold a link starting with https://")
        if url.startswith("https://calendar.google.com/") and "/private-" not in url:
            # easy mix-up: Google shows the public, embed and secret links in one list
            raise RuntimeError("calendar_url.txt has a public or embed link; use 'Secret address in iCal format' "
                               "(the last box under 'Integrate calendar', its link contains 'private-')")
        with urllib.request.urlopen(url, timeout=30) as r:
            data = r.read()
        icalendar.Calendar.from_ical(data)  # refuse to replace a good copy with an error page
        save(GOOGLE_ICS, data)
        mail.put("cal_last_success", mail.now())
        mail.put("cal_last_error", "")
        return "Calendar synced."
    except Exception as e:
        msg = str(e) or type(e).__name__
        if "404" in msg or "403" in msg:
            msg = "Google refused the calendar link: copy the secret iCal address again into calendar_url.txt"
        mail.put("cal_last_error", msg)
        return f"Calendar sync failed: {msg}"


def status_line():
    ok, err = mail.get("cal_last_success"), mail.get("cal_last_error")
    when = f"{datetime.fromisoformat(ok):%A %H:%M}" if ok else "never"
    if ok and not err:
        return f"Google Calendar copy last synced {when}."
    return f"Google Calendar copy last synced {when}; the latest sync failed: {err}. It may be out of date."


def local(value):
    """Calendar times come as dates (all-day), local or timezone-aware datetimes; make them all local, plain."""
    if isinstance(value, datetime):
        return value.astimezone().replace(tzinfo=None) if value.tzinfo else value
    return datetime.combine(value, time())


def events_between(start, end):
    """(start, end, title, all_day) for every event in both files, repeating ones expanded."""
    found = []
    for path in (GOOGLE_ICS, MINE_ICS):
        if not path.exists():
            continue
        cal = icalendar.Calendar.from_ical(path.read_bytes())
        for ev in recurring_ical_events.of(cal).between(start, end):
            s = ev.get("DTSTART").dt
            e = ev.get("DTEND").dt if ev.get("DTEND") else s
            all_day = not isinstance(s, datetime)
            found.append((local(s), local(e), str(ev.get("SUMMARY", "(no title)")), all_day))
    return sorted(found)


def day_blocks(d):
    """For the planner: timed events as (start_min, end_min, title) on day d, and all-day titles."""
    day0 = datetime.combine(d, time())
    timed, all_day = [], []
    for s, e, title, whole in events_between(day0, day0 + timedelta(days=1)):
        if whole:
            all_day.append(title)
        else:
            mins = lambda t: max(0, min(24 * 60, int((t - day0).total_seconds() // 60)))  # clip to this day
            timed.append((mins(s), mins(e), title))
    return timed, all_day


def get_calendar(day="today", days="1"):
    d = notes.resolve_day(day)
    n = max(1, min(14, int(str(days).strip() or 1)))
    lines = [status_line()]
    for i in range(n):
        cur = d + timedelta(days=i)
        day0 = datetime.combine(cur, time())
        evs = events_between(day0, day0 + timedelta(days=1))
        lines.append(f"\n{cur:%A %d %B %Y}:")
        lines += [f"- all day: {t}" if whole else f"- {s:%H:%M}-{e:%H:%M} {t}" for s, e, t, whole in evs] or ["- nothing"]
    return "\n".join(lines)


def add_event(title, day, start, end):
    title = str(title).strip()[:200]
    if not title:
        raise ValueError("the event needs a title")
    d = notes.resolve_day(day)
    s, e = notes.minutes(start), notes.minutes(end)
    if not (0 <= s < 24 * 60 and 0 < e <= 24 * 60 and s < e):
        raise ValueError("times must be HH:MM with start before end, e.g. 14:00 and 15:30")
    begin = datetime.combine(d, time()) + timedelta(minutes=s)
    finish = datetime.combine(d, time()) + timedelta(minutes=e)

    cal = icalendar.Calendar.from_ical(MINE_ICS.read_bytes()) if MINE_ICS.exists() else icalendar.Calendar()
    if not MINE_ICS.exists():
        cal.add("prodid", "-//N assistant//EN")
        cal.add("version", "2.0")
    ev = icalendar.Event()
    uid = f"{uuid.uuid4()}@n-assistant"
    ev.add("uid", uid)
    ev.add("summary", title)
    ev.add("dtstart", begin)
    ev.add("dtend", finish)
    ev.add("dtstamp", datetime.now().astimezone())
    cal.add_component(ev)
    save(MINE_ICS, cal.to_ical())
    # Queued for the later "push to Google" step; nothing reads this yet.
    mail.query("INSERT INTO outbound (kind, payload, created_at) VALUES ('add_event', ?, ?)",
               json.dumps({"uid": uid, "title": title, "start": begin.isoformat(), "end": finish.isoformat()}), mail.now())
    return f"Added '{title}' on {d:%A %d %B} {begin:%H:%M}-{finish:%H:%M} (saved on the laptop; not on Google Calendar yet)."
