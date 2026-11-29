"""Self-check for quick commands: which sentences skip the model, and what they call. Nothing really plays.

Run:  python test_quick.py
"""
import os
import tempfile

os.environ["JARVIS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["N_CLOUD"] = "off"  # never use the real Groq key in self-checks
os.environ["N_VAULT"] = tempfile.mkdtemp()

import quick  # noqa: E402
import server  # noqa: E402

calls = []
quick.spotify.play_music = lambda what, kind="track": (calls.append(("play", what, kind)), f"Playing {what}.")[1]
quick.spotify.control = lambda action: (calls.append(("control", action)), f"Did {action}.")[1]
quick.pc.open_app = lambda name: (calls.append(("open", name)),
                                  "No installed app called 'x'." if "resume" in name or "folder" in name
                                  else f"Opened {name}.")[1]

expect = {
    "Can you play Believer by Imagine Dragons?": ("play", "Believer Imagine Dragons", "track"),
    "Hey N, can you play Believer by Imagine Dragons?": ("play", "Believer Imagine Dragons", "track"),
    "play the album Evolve on Spotify": ("play", "Evolve", "album"),
    "Could you please play the playlist lofi beats for me": ("play", "lofi beats", "playlist"),
    "Can you play a random song in Spotify?": ("play", "Today's Top Hits", "playlist"),
    "play some music": ("play", "Today's Top Hits", "playlist"),
    "Pause the music.": ("control", "pause"),
    "stop": ("control", "pause"),
    "resume": ("control", "resume"),
    "Play": ("control", "resume"),
    "next song please": ("control", "next"),
    "skip": ("control", "next"),
    "previous song": ("control", "previous"),
    "turn it up": ("control", "volume_up"),
    "volume down": ("control", "volume_down"),
    "Open Google Chrome.": ("open", "Google Chrome"),
    "can you open brave browser": ("open", "brave browser"),
    "launch the Spotify app": ("open", "Spotify"),
    # exactly what you said (from the server log)
    "Can you pause this song?": ("control", "pause"),
    "Hey N, pass this song.": ("control", "pause"),  # Whisper's spelling of a quick "pause"
    "skip to next song": ("control", "next"),
    "skip this song": ("control", "next"),
    "go to the next track": ("control", "next"),
    "play the previous song": ("control", "previous"),
}
quick.spotify.now_playing = lambda: (calls.append(("now",)), "Now playing: Believer.")[1]
expect["Can you say which song is playing now?"] = ("now",)
expect["what's playing"] = ("now",)
for said, call in expect.items():
    calls.clear()
    assert quick.quick(said), said
    assert calls == [call], (said, calls)

# calendar questions answered straight from the calendar, short enough to speak
quick.cal.get_calendar = lambda day: (calls.append(("cal", day)),
                                      "Google Calendar copy last synced Saturday 11:00.\n\nSaturday:\n- 19:00-21:00 Dinner"
                                      if day == "today" else "synced\n\nSunday:\n- nothing")[1]
for said, day in (("What's on my calendar today?", "today"), ("what do I have tomorrow", "tomorrow"),
                  ("Can you list today's schedule?", "today"), ("show me my calendar", "today"),
                  ("what's my schedule for tomorrow", "tomorrow")):
    calls.clear()
    assert quick.quick(said) and calls == [("cal", day)], (said, calls)
assert quick.quick("What's on my calendar today?") == "Today: 19:00-21:00 Dinner."
assert quick.quick("what do I have tomorrow") == "Nothing on your calendar tomorrow."
assert quick.quick("add dinner to my calendar tomorrow") is None  # adding needs the model

# "plan my day" runs the real planner (the model once invented a whole plan instead)
quick.notes.build_day_plan = lambda day: (calls.append(("plan", day)), f"Plan for {day}.")[1]
for said, day in (("Plan my day tomorrow", "tomorrow"), ("plan my day", "tomorrow"), ("make a plan for today", "today"),
                  ("Can you plan tomorrow?", "tomorrow"), ("build my plan for the day today", "today")):
    calls.clear()
    assert quick.quick(said) and calls == [("plan", day)], (said, calls)
assert quick.quick("how do I plan a trip to Goa") is None

# two commands in one sentence: both done, in order
calls.clear()
assert quick.quick("Hey N, pause this song and play Superman by Eminem") == "Did pause. Playing Superman Eminem."
assert calls == [("control", "pause"), ("play", "Superman Eminem", "track")]
calls.clear()
assert quick.quick("pause this song and skip to the next song") == "Did pause. Did next."
# a song title containing "and" stays one song; an unclear second half sends the whole thing to the model
calls.clear()
assert quick.quick("play Salt and Pepper") and calls == [("play", "Salt and Pepper", "track")]
calls.clear()
assert quick.quick("pause this song and tell me a joke") is None and calls == []

# these must go to the model: questions, files, videos, chat
for said in ("open my resume", "open the College folder", "play the YouTube video", "add gym to my calendar",
             "what should I study first", "you,", "", "I love this song", "how do I play chess"):
    calls.clear()
    assert quick.quick(said) is None, (said, calls)

# a Spotify problem is said plainly, not turned into an invented excuse
quick.spotify.play_music = lambda what, kind="track": (_ for _ in ()).throw(RuntimeError("Spotify isn't connected"))
assert server.ask_model([{"role": "user", "content": "play Believer"}]) == "I couldn't do that: Spotify isn't connected"
# Telegram never takes the shortcut (laptop control is off there)
server.ollama = lambda path, body: {"message": {"role": "assistant", "content": "model answered"}}
assert server.ask_model([{"role": "user", "content": "pause"}], telegram=True) == "model answered"

print("all checks passed")
