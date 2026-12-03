"""Wallpaper Engine'e arka planı ayrı, görünmez bir pencerede oynatır ve o pencereyi yakalar.

wallpaper64.exe -control openWallpaper -file <dosya> -playInWindow <ad> -width W -height H
Pencere ekran dışına taşınır, görev çubuğundan gizlenir; Windows.Graphics.Capture ile
yalnızca o pencerenin içeriği alınır (masaüstü, simgeler, diğer pencereler girmez).
"""
from __future__ import annotations

import ctypes
import logging
import subprocess
import threading
import time
from pathlib import Path

import win32con
import win32gui

log = logging.getLogger(__name__)
WINDOW_NAME = "EkranSenkronLCD"
CREATE_NO_WINDOW = 0x08000000

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:  # noqa: BLE001
    pass


def find_window(name: str = WINDOW_NAME) -> int:
    return win32gui.FindWindow(None, name)


def hide_window(h: int, size: tuple[int, int]):
    ex = win32gui.GetWindowLong(h, win32con.GWL_EXSTYLE)
    win32gui.SetWindowLong(h, win32con.GWL_EXSTYLE, (ex | win32con.WS_EX_TOOLWINDOW) & ~win32con.WS_EX_APPWINDOW)
    win32gui.SetWindowPos(h, win32con.HWND_BOTTOM, -10000, -10000, size[0], size[1],
                          win32con.SWP_NOACTIVATE | win32con.SWP_FRAMECHANGED)


def open_in_window(we_exe: Path, file: Path, size: tuple[int, int], timeout: float = 15,
                   name: str = WINDOW_NAME) -> int:
    """Arka planı gizli pencerede açar ve tutamacını döndürür (0 = başarısız).

    Pencere zaten varsa WE yeni arka planı aynı pencereye yükler (yeni pencere açılmaz,
    ekranda bir şey belirmez); yoksa açılır ve hemen ekran dışına taşınır.
    """
    existing = find_window(name)
    subprocess.Popen([str(we_exe), "-control", "openWallpaper", "-file", str(file), "-playInWindow", name,
                      "-width", str(size[0]), "-height", str(size[1]), "-borderless"],
                     creationflags=CREATE_NO_WINDOW)
    t = time.time()
    while time.time() - t < timeout:
        h = find_window(name)
        if h:
            try:
                hide_window(h, size)
            except Exception:  # noqa: BLE001 - kapanmakta olan pencere; tekrar dene
                time.sleep(0.05)
                continue
            if existing:
                time.sleep(0.5)  # WE yüklerken boyutu değiştirebilir; yeniden düzelt
                try:
                    hide_window(h, size)
                except Exception:  # noqa: BLE001
                    pass
            return h
        time.sleep(0.002)
    return 0


def mute_wallpaper_engine(we_exe: Path | None = None):
    """WE'nin tüm sesini kapatır: WE'nin kendi komutu + Windows ses karıştırıcısı."""
    if we_exe is not None:
        try:
            subprocess.Popen([str(we_exe), "-control", "mute"], creationflags=CREATE_NO_WINDOW)
        except OSError:
            pass
    try:
        from pycaw.pycaw import AudioUtilities

        for s in AudioUtilities.GetAllSessions():
            if s.Process and s.Process.name().lower().startswith("wallpaper") and not s.SimpleAudioVolume.GetMute():
                s.SimpleAudioVolume.SetMute(1, None)
    except Exception as e:  # noqa: BLE001
        log.debug("ses kapatılamadı: %s", e)


def close_window(name: str = WINDOW_NAME):
    h = find_window(name)
    if h:
        win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)


class WindowCapture:
    """Pencereden gelen en son kareyi (BGRA bayt + boyut) tutar."""

    def __init__(self, hwnd: int):
        from windows_capture import Frame, InternalCaptureControl, WindowsCapture

        self.hwnd = hwnd
        self._lock = threading.Lock()
        self._frame: tuple[bytes, int, int] | None = None
        self._seq = 0
        self._stop = False
        self.closed = threading.Event()
        cap = WindowsCapture(cursor_capture=False, draw_border=False, window_hwnd=hwnd)

        @cap.event
        def on_frame_arrived(frame: Frame, control: InternalCaptureControl):
            if self._stop:
                control.stop()
                return
            buf = frame.frame_buffer  # (h, w, 4) BGRA
            with self._lock:
                self._frame = (buf.tobytes(), frame.width, frame.height)
                self._seq += 1

        @cap.event
        def on_closed():
            self.closed.set()

        self._ctl = cap.start_free_threaded()

    def latest(self, last_seq: int):
        with self._lock:
            if self._frame is None or self._seq == last_seq:
                return None, last_seq
            return self._frame, self._seq

    def stop(self):
        self._stop = True
        try:
            self._ctl.stop()
        except Exception:  # noqa: BLE001
            pass
