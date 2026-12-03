"""WPELiveWallpaper penceresini PrintWindow(PW_RENDERFULLCONTENT) ile yakalamayı dener."""
import ctypes
import sys
import time
from pathlib import Path

import win32gui
import win32ui
from PIL import Image

ctypes.windll.shcore.SetProcessDpiAwareness(2)
out = Path(sys.argv[1] if len(sys.argv) > 1 else "capture_test.png")

found = []


def find(h, _):
    if win32gui.GetClassName(h) == "Progman":
        win32gui.EnumChildWindows(h, lambda c, __: found.append(c) or True
                                  if win32gui.GetClassName(c) == "WPEDesktopDX11Window" else True, None)
    return True


win32gui.EnumWindows(find, None)
if not found:
    sys.exit("WPEDesktopDX11Window bulunamadı")
hwnd = found[0]
l, t, r, b = win32gui.GetWindowRect(hwnd)
w, h = r - l, b - t
print("pencere", hex(hwnd), w, "x", h)

t0 = time.perf_counter()
hdc = win32gui.GetWindowDC(hwnd)
src = win32ui.CreateDCFromHandle(hdc)
mem = src.CreateCompatibleDC()
bmp = win32ui.CreateBitmap()
bmp.CreateCompatibleBitmap(src, w, h)
mem.SelectObject(bmp)
ok = ctypes.windll.user32.PrintWindow(hwnd, mem.GetSafeHdc(), 2)
info = bmp.GetInfo()
img = Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]), bmp.GetBitmapBits(True), "raw", "BGRX", 0, 1)
dt = (time.perf_counter() - t0) * 1000
win32gui.DeleteObject(bmp.GetHandle())
mem.DeleteDC()
src.DeleteDC()
win32gui.ReleaseDC(hwnd, hdc)
img.save(out)
extrema = img.convert("L").getextrema()
print(f"PrintWindow={ok} sure={dt:.0f} ms parlaklik={extrema} -> {out}")
