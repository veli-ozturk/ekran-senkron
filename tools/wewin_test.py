"""Seçili arka planı WE penceresinde açar, gizler, 10 sn yakalar."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image  # noqa: E402

from ekransenkron import wewindow  # noqa: E402
from ekransenkron.wallpaper import DEFAULT_WE, current_selection  # noqa: E402

sel = current_selection()
print("kaynak:", sel.title)
t = time.time()
h = wewindow.open_in_window(DEFAULT_WE / "wallpaper64.exe", sel.file, (1280, 720))
print("pencere", hex(h), f"{time.time() - t:.2f}s sonra gizlendi")
cap = wewindow.WindowCapture(h)
seq, n, t0 = 0, 0, time.time()
while time.time() - t0 < 10:
    f, seq2 = cap.latest(seq)
    if f:
        n += 1
        seq = seq2
        if n == 120:
            data, w, hh = f
            Image.frombuffer("RGBA", (w, hh), data, "raw", "BGRA", 0, 1).convert("RGB").save("_inceleme/wewin.jpg")
            print("kare boyutu", w, hh)
    time.sleep(0.01)
print(f"{n} kare / 10 sn = {n / 10:.1f} fps")
cap.stop()
wewindow.close_window()

