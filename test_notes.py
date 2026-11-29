"""Self-check for notes.py (vault + planner) and the model's tool loop. Uses a throwaway vault.

Run:  python test_notes.py
"""
import os
import tempfile
from datetime import date

os.environ["N_VAULT"] = tempfile.mkdtemp()
os.environ["JARVIS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["N_CLOUD"] = "off"  # never use the real Groq key in self-checks

from pathlib import Path  # noqa: E402

import cal  # noqa: E402
import notes  # noqa: E402
import server  # noqa: E402

cal_dir = Path(tempfile.mkdtemp())  # empty calendar, so the real one never leaks into these checks
cal.GOOGLE_ICS, cal.MINE_ICS = cal_dir / "google.ics", cal_dir / "mine.ics"

notes.setup()
assert notes.RULES.exists() and notes.TASKS.exists() and notes.DAILY.is_dir()

# 1. Planner maths. 2026-11-30 is a Monday, 2026-11-28 a Saturday.
rules = notes.RULES_TEMPLATE.replace("wake: 07:00", "wake: 08:00") + \
    "- Mon-Fri 09:00-12:00 Classes\n- 13:00-13:30 Lunch\n- Sat 10:00-11:00 Football\n"
tasks = notes.TASKS_TEMPLATE + "- [ ] Revise (90m)\n- [x] Done already (60m)\n- [ ] Laundry (1h)\n" \
    "- [ ] Quick email\n- [ ] Huge project (20h)\n"
monday = notes.make_plan(rules, tasks, date(2026, 11, 30))
# Tasks go in list order into the first gap they fit; 10 min break after each; done tasks skipped.
assert monday.splitlines() == [
    "Wake 08:00, sleep 23:00.",
    "- 08:00-09:00 Laundry",      # Revise (90m) is too long for 08:00-09:00, Laundry (60m) fits
    "- 09:00-12:00 Classes",
    "- 12:00-12:30 Quick email",  # no estimate = 30m
    "- 13:00-13:30 Lunch",
    "- 13:30-15:00 Revise",
    "",
    "Didn't fit: Huge project (1200m)",
], monday
saturday = notes.make_plan(rules, "", date(2026, 11, 28))
assert "Classes" not in saturday and "- 10:00-11:00 Football" in saturday and "no open tasks" in saturday
late = notes.make_plan("wake: 10:00\nsleep: 01:00\n", "- [ ] Night study (60m)\n", date(2026, 11, 30))
assert late.startswith("Wake 10:00, sleep 01:00.") and "- 10:00-11:00 Night study" in late

# 2. Daily note: your own writing survives a rebuild; only N's Plan section is replaced
notes.TASKS.write_text("- [ ] Gym (45m)\n", encoding="utf-8")
first = notes.build_day_plan("2026-11-30")
assert "07:00-07:45 Gym" in first
daily = notes.DAILY / "2026-11-30.md"
daily.write_text(daily.read_text(encoding="utf-8") + "\n## Journal\nFelt good today.\n", encoding="utf-8")
notes.TASKS.write_text("- [ ] Read (30m)\n", encoding="utf-8")
notes.build_day_plan("2026-11-30")
text = daily.read_text(encoding="utf-8")
assert "Read" in text and "Gym" not in text and "Felt good today." in text and text.count("## Plan") == 1

# The dashboard reads the saved plan back as structured items
assert notes.plan_items(date(2026, 11, 30)) == [{"start": "07:00", "end": "07:30", "title": "Read"}]
assert notes.plan_items(date(2030, 1, 1)) == []

# 3. read/write: append-only, paths can't escape the vault
assert notes.write_note("Ideas", "first") == "Saved to Ideas.md."
notes.write_note("Ideas.md", "second")
assert notes.read_note("Ideas") == "first\n\nsecond\n"
assert "Ideas.md" in notes.read_note("")
assert "no note" in notes.read_note("Missing.md")
for bad in ("../outside.md", "C:/Windows/win.ini"):
    try:
        notes.write_note(bad, "x")
        raise AssertionError(f"wrote outside vault: {bad}")
    except ValueError:
        pass

# 4. Tool loop: model asks for a tool, gets the real result, then answers
calls = []


def fake_ollama(path, body):
    calls.append(body["messages"])
    if len(calls) == 1:
        return {"message": {"role": "assistant", "content": "",
                            "tool_calls": [{"function": {"name": "read_note", "arguments": {"path": "Ideas"}}}]}}
    return {"message": {"role": "assistant", "content": "You have two ideas."}}


server.ollama = fake_ollama
assert server.ask_model([{"role": "user", "content": "what ideas?"}]) == "You have two ideas."
assert calls[1][-1] == {"role": "tool", "tool_name": "read_note", "content": "first\n\nsecond\n"}
assert server.run_tool({"function": {"name": "rm_rf", "arguments": {}}}).startswith("Error")

print("all checks passed")
