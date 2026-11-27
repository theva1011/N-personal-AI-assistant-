"""N's human memory: an Obsidian-style vault of plain .md files, plus the day planner.

All time maths happens here in Python. The model only calls these functions, it never does arithmetic.
"""
import os
import re
from datetime import date, timedelta
from pathlib import Path

VAULT = Path(os.environ.get("N_VAULT", Path.home() / "Documents" / "N Vault")).resolve()
RULES = VAULT / "Planner rules.md"
TASKS = VAULT / "Tasks.md"
DAILY = VAULT / "Daily"  # one note per day, named YYYY-MM-DD.md like Obsidian's Daily Notes plugin
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MAX_READ = 6000  # shortcut: long notes are cut so they fit num_ctx; upgrade to search inside notes if needed

RULES_TEMPLATE = """# Planner rules

N reads this note every time it builds a day plan. Change the values, save, done.

wake: 07:00
sleep: 23:00
break: 10m

## Fixed

Things that happen at set times. Write one per line starting with "- ", for example:
e.g. `- Mon-Fri 09:00-16:00 Classes`  or  `- 13:00-13:45 Lunch`  or  `- Sat 18:00-20:00 Football`
Days are optional (none = every day).

"""

TASKS_TEMPLATE = """# Tasks

One task per line, with a time estimate in brackets (N assumes 30 minutes if missing), for example:
e.g. `- [ ] Revise chapter 3 (90m)`  or  `- [ ] Laundry (1h)`
Tick a task when it's done: `- [x]`. N plans the open ones, in the order listed.

"""


def setup():
    DAILY.mkdir(parents=True, exist_ok=True)
    for path, text in ((RULES, RULES_TEMPLATE), (TASKS, TASKS_TEMPLATE)):
        if not path.exists():
            path.write_text(text, encoding="utf-8")


def note_path(rel):
    """Turn a model-supplied path into a real .md path, refusing anything outside the vault."""
    p = (VAULT / rel).resolve()
    if not p.is_relative_to(VAULT):
        raise ValueError("that path is outside the notes vault")
    if not p.is_dir() and p.suffix != ".md":
        p = p.with_name(p.name + ".md")
    return p


def read_note(path=""):
    p = note_path(path)
    if p.is_dir():
        names = sorted(str(x.relative_to(VAULT)) for x in p.rglob("*.md"))
        return "Notes:\n" + "\n".join(names) if names else "No notes here yet."
    if not p.exists():
        return f"There is no note called {path}."
    text = p.read_text(encoding="utf-8")
    return text if len(text) <= MAX_READ else text[:MAX_READ] + "\n…(note cut off, too long)"


def write_note(path, text):
    # shortcut: append-only, so the model can never erase what you wrote; add an edit tool if needed
    p = note_path(path)
    if p.is_dir():
        raise ValueError("that is a folder, give a note name")
    p.parent.mkdir(parents=True, exist_ok=True)
    old = p.read_text(encoding="utf-8") if p.exists() else ""
    sep = "" if not old or old.endswith("\n\n") else ("\n" if old.endswith("\n") else "\n\n")
    p.write_text(old + sep + text.strip() + "\n", encoding="utf-8")
    return f"Saved to {p.relative_to(VAULT)}."


def resolve_day(day):
    day = (day or "tomorrow").strip().lower()
    if day == "today":
        return date.today()
    if day == "tomorrow":
        return date.today() + timedelta(days=1)
    return date.fromisoformat(day)  # YYYY-MM-DD, raises a clear error otherwise


def minutes(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def clock(mins):
    return f"{mins // 60 % 24:02d}:{mins % 60:02d}"


def parse_rules(text, day):
    wake, sleep, gap, fixed = 7 * 60, 23 * 60, 10, []
    d = "|".join(DAYS)
    for line in text.splitlines():
        line = line.strip()
        if m := re.fullmatch(r"wake:\s*(\d{1,2}:\d\d)", line):
            wake = minutes(m[1])
        elif m := re.fullmatch(r"sleep:\s*(\d{1,2}:\d\d)", line):
            sleep = minutes(m[1])
        elif m := re.fullmatch(r"break:\s*(\d+)\s*m?", line):
            gap = int(m[1])
        elif m := re.fullmatch(rf"- (?:({d})(?:-({d}))? )?(\d{{1,2}}:\d\d)-(\d{{1,2}}:\d\d) (.+)", line):
            first, last = m[1], m[2] or m[1]
            if not first or on_day(DAYS.index(first), DAYS.index(last), day.weekday()):
                fixed.append((minutes(m[3]), minutes(m[4]), m[5].strip()))
    if sleep <= wake:
        sleep += 24 * 60  # sleep at 00:00 or later means after midnight
    return wake, sleep, gap, sorted(fixed)


def on_day(first, last, today):
    return first <= today <= last if first <= last else today >= first or today <= last  # Sat-Mon wraps


def open_tasks(text):
    tasks = []
    for line in text.splitlines():
        if m := re.fullmatch(r"\s*- \[ \] (.+?)(?:\s*\((\d+)\s*(m|min|h)\))?\s*", line):
            n = int(m[2] or 30)
            tasks.append((m[1], n * 60 if m[3] == "h" else n))
    return tasks


def make_plan(rules_text, tasks_text, day, events=(), all_day=()):
    """Pure planning: fixed blocks and calendar events first, then open tasks in order into the free gaps."""
    wake, sleep, gap, fixed = parse_rules(rules_text, day)
    fixed = sorted(fixed + list(events))
    free, cur = [], wake
    for start, end, _ in fixed:
        if start > cur:
            free.append([cur, min(start, sleep)])
        cur = max(cur, end)
    if cur < sleep:
        free.append([cur, sleep])

    placed, left = [], []
    for name, dur in open_tasks(tasks_text):
        for slot in free:
            if slot[1] - slot[0] >= dur:
                placed.append((slot[0], slot[0] + dur, name))
                slot[0] += dur + gap
                break
        else:
            left.append(f"{name} ({dur}m)")
    entries = sorted(fixed + placed)
    lines = [f"- all day: {name}" for name in all_day]
    lines += [f"- {clock(s)}-{clock(e)} {name}" for s, e, name in entries if s < sleep and e > wake]
    if not placed:
        lines.append("- (no open tasks in Tasks.md)")
    if left:
        lines.append("\nDidn't fit: " + ", ".join(left))
    return f"Wake {clock(wake)}, sleep {clock(sleep)}.\n" + "\n".join(lines)


def plan_items(d):
    """The saved plan for day d as [{'start','end','title'}], read back from its daily note ([] if none)."""
    path = DAILY / f"{d.isoformat()}.md"
    if not path.exists():
        return []
    m = re.search(r"^## Plan\n(.*?)(?=^## |\Z)", path.read_text(encoding="utf-8"), re.S | re.M)
    lines = m[1].splitlines() if m else []
    return [{"start": x[1], "end": x[2], "title": x[3]}
            for x in (re.fullmatch(r"- (\d\d:\d\d)-(\d\d:\d\d) (.+)", ln.strip()) for ln in lines) if x]


def build_day_plan(day="tomorrow"):
    setup()
    import cal  # here, not at the top: cal imports notes

    d = resolve_day(day)
    plan = make_plan(RULES.read_text(encoding="utf-8"), TASKS.read_text(encoding="utf-8"), d, *cal.day_blocks(d))
    path = DAILY / f"{d.isoformat()}.md"
    text = path.read_text(encoding="utf-8") if path.exists() else f"# {d:%A %d %B %Y}\n"
    section = f"## Plan\n{plan}\n\n"
    # Replace only N's own "## Plan" section; anything else you wrote in the daily note is kept.
    pattern = re.compile(r"^## Plan\n.*?(?=^## |\Z)", re.S | re.M)
    if pattern.search(text):
        text = pattern.sub(lambda _: section, text, count=1)
    else:
        text = text.rstrip("\n") + "\n\n" + section
    path.write_text(text.rstrip("\n") + "\n", encoding="utf-8")
    return f"Plan for {d:%A %d %B %Y} (saved in Daily/{d.isoformat()}.md):\n{plan}"
