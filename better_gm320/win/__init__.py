import sys

IS_WINDOWS = sys.platform == "win32"
# Marks input we inject ourselves, so our own hooks ignore it.
MAGIC = 0x6D320B6D
