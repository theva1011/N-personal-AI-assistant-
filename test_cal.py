"""Self-check for cal.py with a fake Google Calendar file, so it needs no internet.

Run:  python test_cal.py
"""
import io
import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path

os.environ["JARVIS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["N_CLOUD"] = "off"  # never use the real Groq key in self-checks
os.environ["N_VAULT"] = tempfile.mkdtemp()

import cal  # noqa: E402
import notes  # noqa: E402
import server  # noqa: E402

tmp = Path(tempfile.mkdtemp())
cal.URL_FILE, cal.GOOGLE_ICS, cal.MINE_ICS = tmp / "calendar_url.txt", tmp / "google.ics", tmp / "mine.ics"
IST = "+05:30"

# A Google-style file: weekly class every Monday (stored in UTC), an all-day holiday, a one-off dentist visit.
GOOGLE = b"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Google Inc//Google Calendar 70.9054//EN
BEGIN:VEVENT
UID:class@google
DTSTART:20261102T033000Z
DTEND:20261102T053000Z
RRULE:FREQ=WEEKLY;BYDAY=MO
SUMMARY:Physics lecture
END:VEVENT
BEGIN:VEVENT
UID:holiday@google
DTSTART;VALUE=DATE:20261201
DTEND;VALUE=DATE:20261202
SUMMARY:College holiday
END:VEVENT
BEGIN:VEVENT
UID:dentist@google
DTSTART;TZID=Asia/Kolkata:20261130T170000
DTEND;TZID=Asia/Kolkata:20261130T173000
SUMMARY:Dentist
END:VEVENT
END:VCALENDAR
"""


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


served = {"data": GOOGLE}
cal.urllib.request.urlopen = lambda url, timeout: FakeResponse(served["data"])

# 1. No link file yet: polite failure, and N is told
assert "no calendar link" in cal.fetch() and "failed" in cal.status_line()

# 2. Sync stores the copy; a broken download (an error page) never replaces a good copy
cal.URL_FILE.write_text("https://calendar.google.com/calendar/ical/x/private-abc/basic.ics\n", encoding="utf-8")
assert cal.fetch() == "Calendar synced." and "failed" not in cal.status_line()
served["data"] = b"<html>Error 500</html>"
assert cal.fetch().startswith("Calendar sync failed") and cal.GOOGLE_ICS.read_bytes() == GOOGLE

# 3. Repeating events expand; times shown in laptop time (this check assumes the laptop is on India time)
local_is_ist = datetime.now().astimezone().strftime("%z") == "+0530"
monday = cal.get_calendar("2026-11-30")
assert "Monday 30 November 2026" in monday and "Dentist" in monday and "Physics lecture" in monday
if local_is_ist:
    assert "- 09:00-11:00 Physics lecture" in monday and "- 17:00-17:30 Dentist" in monday, monday
assert "- all day: College holiday" in cal.get_calendar("2026-12-01")
week = cal.get_calendar("2026-11-30", "7")
assert week.count("Physics lecture") == 1 and "Sunday 06 December 2026" in week
assert "- nothing" in cal.get_calendar("2026-12-02")

# 4. add_event: saved locally, survives the next Google sync, queued for the later Google push
served["data"] = GOOGLE
msg = cal.add_event("Study group", "2026-11-30", "19:00", "20:30")
assert "Study group" in msg and "not on Google Calendar yet" in msg
cal.fetch()
assert "- 19:00-20:30 Study group" in cal.get_calendar("2026-11-30")
row = server.query("SELECT kind, payload, status FROM outbound")[0]
assert row["kind"] == "add_event" and row["status"] == "pending" and json.loads(row["payload"])["title"] == "Study group"
for bad in (("", "today", "10:00", "11:00"), ("X", "today", "11:00", "10:00"), ("X", "today", "25:00", "26:00"),
            ("X", "someday", "10:00", "11:00")):
    try:
        cal.add_event(*bad)
        raise AssertionError(f"accepted bad event {bad}")
    except ValueError:
        pass

# 5. The planner works around calendar events and lists all-day ones
timed, all_day = cal.day_blocks(date(2026, 11, 30))
assert any(t == "Study group" for _, _, t in timed) and all_day == []
plan = notes.make_plan("wake: 18:00\nsleep: 23:00\n", "- [ ] Revise (60m)\n", date(2026, 11, 30), timed, all_day)
assert "- 18:00-19:00 Revise" in plan and "- 19:00-20:30 Study group" in plan, plan
holiday = notes.make_plan("", "", date(2026, 12, 1), *cal.day_blocks(date(2026, 12, 1)))
assert "- all day: College holiday" in holiday

# 6. The model can call the new tools through the normal tool runner
out = server.run_tool({"function": {"name": "get_calendar", "arguments": {"day": "2026-11-30", "days": "1"}}})
assert "Study group" in out
assert server.run_tool({"function": {"name": "add_event", "arguments": {"title": "X"}}}).startswith("Error")

print("all checks passed" + ("" if local_is_ist else " (time-zone check skipped: laptop not on India time)"))
