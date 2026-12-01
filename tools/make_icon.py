"""Render the app icon to assets/icon.ico (used by the PyInstaller build)."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from better_gm320.app import make_icon  # noqa: E402

out = Path(__file__).resolve().parents[1] / "assets"
out.mkdir(exist_ok=True)
pm = make_icon().pixmap(256, 256)
png = out / "icon.png"
pm.save(str(png), "PNG")
try:
    from PIL import Image
    Image.open(png).save(out / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
except ImportError:
    pm.save(str(out / "icon.ico"), "ICO")
print("wrote", out / "icon.ico")
