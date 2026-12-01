"""Quick check that lighting control works on your GM320.

    python tools\\rgb_test.py

Cycles red -> green -> blue -> breathing -> spectrum -> off, then rainbow.
Only sends lighting packets already used on this mouse by OpenRGB. If the
lights end up in a state you don't like, the official app's Reset fixes it.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from better_gm320.device import GM320  # noqa: E402

d = GM320()
info = d.find()
if not info:
    sys.exit("GM320 (30FA:1440, usage page FF01) not found. Is it plugged in? Is hidapi installed?")
print("Found:", info.get("product_string"), info.get("path"))

steps = [
    ("static red", dict(mode="static", color="#ff0000")),
    ("static green", dict(mode="static", color="#00ff00")),
    ("static blue", dict(mode="static", color="#0000ff")),
    ("breathing cyan", dict(mode="breathing", color="#00c8ff", speed=3)),
    ("spectrum cycle", dict(mode="spectrum", speed=3)),
    ("off", dict(mode="off")),
    ("rainbow wave", dict(mode="rainbow", speed=3)),
]
for name, kw in steps:
    ok = d.set_lighting(**kw)
    print(f"{name:16s} {'sent' if ok else 'FAILED: ' + d.last_error}")
    time.sleep(2.5)
d.close()
print("Done. Tell Claude which steps actually changed the lights.")
