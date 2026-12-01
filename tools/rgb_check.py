"""Step through the GM320 lighting effects one at a time.

    python tools\\rgb_check.py

Press Enter to send each step, then note whether the lights changed. Only
sends lighting packets documented for this chip (report 0x07 on FF01).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from better_gm320.device import GM320, color_packets, mode_packet  # noqa: E402

d = GM320()
if not d.find():
    sys.exit("GM320 (30FA:1440, usage page FF01) not found. Plugged in? pip install hidapi?")

STEPS = [
    ("static red", lambda: d.set_lighting("static", "#ff0000")),
    ("static green", lambda: d.set_lighting("static", "#00ff00")),
    ("static blue, 30% brightness", lambda: d.set_lighting("static", "#0000ff", 30)),
    ("breathing cyan (mode 0x08)", lambda: d.set_lighting("breathing", "#00c8ff", speed=3)),
    ("breathing cyan (mode 0x09, Ant variant)",
     lambda: d._send([mode_packet(0x09, 3, 7)] + color_packets((0, 200, 255)))),
    ("spectrum cycle", lambda: d.set_lighting("spectrum", speed=3)),
    ("rainbow wave", lambda: d.set_lighting("rainbow", speed=3)),
    ("fill / drain", lambda: d.set_lighting("fill", speed=3)),
    ("loop", lambda: d.set_lighting("loop", speed=3)),
    ("multicolour breathing", lambda: d.set_lighting("multi_breathing", speed=3)),
    ("off", lambda: d.set_lighting("off")),
    ("back to rainbow wave", lambda: d.set_lighting("rainbow", speed=3)),
]
for i, (name, fn) in enumerate(STEPS, 1):
    input(f"[{i:2d}] {name:42s} press Enter to send... ")
    ok = fn()
    print("      sent" if ok else f"      FAILED: {d.last_error}")
d.close()
print("\nTell Claude which step numbers did NOT look right.")
