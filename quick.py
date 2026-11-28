"""Quick commands: clear requests go straight to the right tool, without asking the AI model.

Why: the 9B model sometimes skips a tool and invents an excuse ("I can't find Believer") or a success
("Spotify is paused" when nothing happened). Plain commands like "play X", "pause", "next song",
"open Chrome" don't need any thinking, so they are matched here and done directly: reliable, and answered
in about a second. Two commands joined by "and" / "then" are done one after the other.
Anything not matched (or an app that isn't installed, e.g. "open my resume") goes to the model as before.
"""
import re

import cal
import notes
import pc
import spotify

POLITE = re.compile(r"^(?:(?:hey|ok|okay)\s+n\W+)?(?:(?:can|could|will|would)\s+you\s+|please\s+|just\s+|now\s+"
                    r"|also\s+|then\s+)*", re.I)
NOT_MUSIC = re.compile(r"\b(video|youtube|movie|film|episode|game)\b", re.I)
SOMETHING = {"music", "some music", "a song", "a random song", "random song", "random music", "something",
             "some songs", "songs", "any song", "anything"}
THING = r"(?: (?:the|my|this|that|current))?(?: music| song| track| spotify| it)?"
CONTROLS = [  # (pattern, spotify action). "pass" is how Whisper often writes a quick "pause"
    (rf"(?:pause|pass|stop){THING}", "pause"),
    (rf"(?:resume|continue|unpause|play again|play){THING}", "resume"),
    (rf"(?:next|skip)(?: (?:to )?(?:the|this) ?(?:next)?)?(?: song| track| one)?|(?:play |go to |skip to )?(?:the )?"
     rf"next (?:song|track|one)", "next"),
    (r"(?:previous|go back|last)(?: song| track| one)?|(?:play |go to |go back to )?(?:the )?(?:previous|last) "
     r"(?:song|track|one)", "previous"),
    (r"(?:volume up|louder|turn (?:it|the volume|the music) up|increase (?:the )?volume)", "volume_up"),
    (r"(?:volume down|quieter|lower (?:the )?volume|turn (?:it|the volume|the music) down|decrease (?:the )?volume)",
     "volume_down"),
]
NOW = re.compile(r"(?:say |tell me )?(?:what|which)(?:'s| is)? (?:the )?(?:song|track|music)(?: is| that's)? "
                 r"(?:playing|on)(?: now| right now)?|what am i listening to|what's playing(?: now)?", re.I)


def clean(text):
    t = POLITE.sub("", str(text).strip())
    t = re.sub(r"\s+(?:for me|please|now|right now)\b", "", t, flags=re.I)
    return t.strip(" ?.!,").strip()


SCHEDULE = re.compile(r"(?:what(?:'s| is)|what do i have|show(?: me)?|list|tell me)(?: on)?(?: my)?"
                      r"(?: calendar| schedule| plan| events)?(?: for| on)?\s*(?P<day>today|tomorrow)"
                      r"|(?:list |show(?: me)? )?(?:my )?(?P<day2>today|tomorrow)(?:'s)? (?:calendar|schedule|events)"
                      r"|(?:what(?:'s| is) on |show(?: me)? |list )?my (?:calendar|schedule)(?: for)?(?: (?P<day3>today|tomorrow))?",
                      re.I)


PLAN = re.compile(r"(?:make |build |create |do )?(?:a |my )?plan(?: for)?(?: my| the)?(?: day)?(?: for)?"
                  r"(?: (?P<day>today|tomorrow))?|(?:plan|make|build) (?P<d2>today|tomorrow)(?:'s plan)?", re.I)


def schedule(day):
    """The calendar for a day as one short spoken-friendly reply."""
    lines = [ln[2:] for ln in cal.get_calendar(day).splitlines() if ln.startswith("- ")]
    if lines == ["nothing"]:
        return f"Nothing on your calendar {day}."
    return f"{day.capitalize()}: " + "; ".join(ln.replace("all day: ", "all day, ") for ln in lines) + "."


def one(t):
    """One command -> its reply, or None if it isn't a clear command."""
    low = t.lower()
    if not t or NOT_MUSIC.search(low):
        return None
    if NOW.fullmatch(low):
        return spotify.now_playing()
    if m := SCHEDULE.fullmatch(low):
        return schedule((m["day"] or m["day2"] or m["day3"] or "today").lower())
    if m := PLAN.fullmatch(low):  # the real planner, never a plan the model makes up
        return notes.build_day_plan((m["day"] or m["d2"] or "tomorrow").lower())
    for pattern, action in CONTROLS:
        if re.fullmatch(pattern, low):
            return spotify.control(action)
    m = re.fullmatch(r"(?:play|put on|start playing)\s+(?:(?:the|a|an)\s+)?"
                     r"(?:(?P<kind>song|track|album|playlist|artist)\s+)?(?P<what>.+?)"
                     r"(?:\s+(?:on|in|from|using)\s+spotify)?", t, re.I)
    if m:
        what, kind = m["what"].strip(), (m["kind"] or "track").lower()
        what = re.sub(r"\s+by\s+", " ", what, flags=re.I)  # "Believer by Imagine Dragons" searches better without "by"
        if what.lower() in SOMETHING:
            what, kind = "Today's Top Hits", "playlist"
        return spotify.play_music(what, kind)
    m = re.fullmatch(r"(?:open|launch|start|run)\s+(?:the\s+|my\s+)?(?P<name>.+?)(?:\s+(?:app|application))?", t, re.I)
    if m:
        reply = pc.open_app(m["name"])
        return None if reply.startswith(("No installed app", "Several apps", "'")) else reply  # let the model sort it
    return None


def quick(text):
    """A reply if text is one clear command, or several joined by "and"/"then", all of them clear."""
    t = clean(text)
    parts = [clean(p) for p in re.split(r",?\s+(?:and then|and|then)\s+", t, flags=re.I) if p.strip()]
    if len(parts) > 1 and all(_looks_clear(p) for p in parts):
        return " ".join(one(p) for p in parts)
    return one(t)


def _looks_clear(t):
    """Would one(t) handle it? Checked without doing anything, so a half-clear sentence isn't half done."""
    low = t.lower()
    if not t or NOT_MUSIC.search(low):
        return False
    return bool(NOW.fullmatch(low) or any(re.fullmatch(p, low) for p, _ in CONTROLS)
                or re.match(r"(?:play|put on|start playing)\s+\S", t, re.I))
