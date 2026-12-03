"""Aynı playInWindow adıyla ikinci arka plan açılınca pencere yeniden kullanılıyor mu?"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import win32gui  # noqa: E402

from ekransenkron import wewindow  # noqa: E402
from ekransenkron.wallpaper import DEFAULT_WE, current_selection  # noqa: E402

we = DEFAULT_WE / "wallpaper64.exe"
a = current_selection().file
b = Path(r"C:\Program Files (x86)\Steam\steamapps\workshop\content\431960\1199910952\scene.pkg")
h1 = wewindow.open_in_window(we, a, (1280, 720))
print("ilk pencere", hex(h1), win32gui.GetWindowRect(h1))
time.sleep(3)
seen = set()
subprocess.Popen([str(we), "-control", "openWallpaper", "-file", str(b), "-playInWindow", wewindow.WINDOW_NAME,
                  "-width", "1280", "-height", "720", "-borderless"])
t = time.time()
while time.time() - t < 5:
    def cb(h, _):
        if win32gui.GetWindowText(h) == wewindow.WINDOW_NAME:
            seen.add((hex(h), win32gui.GetWindowRect(h), win32gui.IsWindowVisible(h)))
        return True
    win32gui.EnumWindows(cb, None)
    time.sleep(0.01)
print("ikinci açılıştan sonra görülen pencereler:", seen)
wewindow.close_window()
