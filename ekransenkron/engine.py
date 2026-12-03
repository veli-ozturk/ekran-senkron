"""Senkron motoru: Wallpaper Engine seçimini izler, Thermalright LCD'ye kare akıtır.

Her kare tek bir yoldan geçer: kaynak görüntü → ortadaki görüntü (sığdır/kırp) → yanlara canlı
sistem paneli → JPEG → LCD. Son birkaç saniyelik orta görüntüler döngü tamponunda tutulur;
Wallpaper Engine duraklarsa (ör. tam ekran oyun) LCD bu kaydı döngüde oynatır, paneller canlı kalır.
"""
from __future__ import annotations

import ctypes
import io
import json
import logging
import shutil
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import psutil
from PIL import Image

from . import fit, panel
from .trlcd import LcdError, ThermalrightLcd
from .wallpaper import DEFAULT_WE, Selection, current_selection, still_image

log = logging.getLogger(__name__)
CREATE_NO_WINDOW = 0x08000000
LCD_SIZE = (1280, 480)


@dataclass
class Settings:
    mode: str = "fit"            # fit | crop
    fill: str = "edge"           # edge | black | blur
    focus_x: float = 0.5
    fps: int = 20
    jpeg_quality: int = 82
    video_q: int = 4             # (eski ayar, kullanılmıyor)
    check_seconds: float = 2.0
    live_scenes: bool = True     # sahneleri WE penceresinden canlı yakala
    mute_we: bool = True         # canlı yakalamada WE sesini kapat (iki kez çalmasın)
    stats_panel: bool = True     # yan boşluklara CPU/RAM/GPU paneli
    loop_seconds: float = 6.0    # duraklamada döngüde oynatılacak son saniyeler
    pause_video_in_fullscreen: bool = True
    we_dir: str = str(DEFAULT_WE)
    monitor: str = "Monitor0"
    extra: dict = field(default_factory=dict)


def find_ffmpeg() -> str | None:
    p = shutil.which("ffmpeg")
    if p:
        return p
    for r in (Path.home() / "AppData/Local/Microsoft/WinGet/Packages", Path(r"C:\Program Files\TRCCCAP")):
        if r.is_dir():
            hit = next(r.rglob("ffmpeg.exe"), None)
            if hit:
                return str(hit)
    return None


def trcc_running() -> bool:
    names = {"trcc.exe", "usblcd.exe", "usblcdnew.exe"}
    return any((p.info.get("name") or "").lower() in names for p in psutil.process_iter(["name"]))


def fullscreen_active() -> bool:
    """Ana monitörde tam ekran (ya da kenarlıksız tam ekran) bir uygulama/oyun önde mi?

    QUNS_BUSY kullanılmaz: Nexus'un Y70'teki sürekli üstte duran paneli onu hep tetikliyor.
    """
    try:
        state = ctypes.c_int(0)
        ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
        if state.value == 3:  # QUNS_RUNNING_D3D_FULL_SCREEN (özel tam ekran)
            return True
        import win32api
        import win32gui

        h = win32gui.GetForegroundWindow()
        if not h or win32gui.GetClassName(h) in ("Progman", "WorkerW", "Shell_TrayWnd", "Windows.UI.Core.CoreWindow"):
            return False
        info = win32api.GetMonitorInfo(win32api.MonitorFromWindow(h, 2))
        if not info.get("Flags", 0) & 1:  # MONITORINFOF_PRIMARY: yalnız ana monitör
            return False
        return tuple(win32gui.GetWindowRect(h)) == tuple(info["Monitor"])
    except Exception:  # noqa: BLE001
        return False


def _jpeg(img, quality: int) -> bytes:
    for q in (quality, 80, 70, 60):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=q)
        if buf.tell() < 440_000:
            return buf.getvalue()
    return buf.getvalue()


class Engine:
    def __init__(self, settings: Settings, on_status: Callable[[str], None] | None = None):
        self.s = settings
        self.on_status = on_status or (lambda _m: None)
        self.lcd = ThermalrightLcd(*LCD_SIZE)
        self.ffmpeg = find_ffmpeg()
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._resync = threading.Event()
        self._thread: threading.Thread | None = None
        self._cap = None  # açık kalan WE penceresinin yakalayıcısı
        self.status = "başlatılıyor"
        self.current: Selection | None = None
        self.stats = None
        if settings.stats_panel:
            from .stats import Stats
            self.stats = Stats()
        # görünüm durumu (renkler birkaç saniyede bir güncellenir)
        self._fill = (0, 0, 0)
        self._bg = None
        self._accent = (90, 200, 255)
        self._style_at = 0.0
        self._loop: deque[bytes] = deque(maxlen=max(1, int(settings.fps * settings.loop_seconds)))

    # -- dış arayüz ------------------------------------------------------------
    def start(self):
        self._thread = threading.Thread(target=self._run, name="engine", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._resync.set()
        if self._thread:
            self._thread.join(timeout=5)
        self._close_window()
        if self.stats:
            self.stats.stop()
        self.lcd.close()

    def resync(self):
        self._style_at = 0.0
        self._resync.set()

    def set_paused(self, paused: bool):
        (self._paused.set if paused else self._paused.clear)()
        self._resync.set()

    @property
    def paused(self) -> bool:
        return self._paused.is_set()

    def _set_status(self, msg: str):
        if msg != self.status:
            self.status = msg
            log.info(msg)
            self.on_status(msg)

    # -- çizim -------------------------------------------------------------------
    def _center(self, img: Image.Image) -> Image.Image:
        """Kaynak kareden ortadaki görüntüyü üretir; renkleri gerektiğinde günceller."""
        now = time.monotonic()
        if self.s.mode == "crop":
            return img if img.size == LCD_SIZE else fit.cover(img, LCD_SIZE, self.s.focus_x)
        if now - self._style_at > 3:
            self._style_at = now
            self._accent = panel.accent_from(img)
            self._fill = (0, 0, 0) if self.s.fill == "black" else fit.edge_color(img)
            self._bg = fit.fit_blur(img, LCD_SIZE) if self.s.fill == "blur" else None
        W, H = LCD_SIZE
        s = min(W / img.width, H / img.height)
        size = (max(1, round(img.width * s)), max(1, round(img.height * s)))
        return img if img.size == size else img.resize(size, Image.BILINEAR, reducing_gap=2.0)

    def _compose(self, center: Image.Image) -> Image.Image:
        if self.s.mode == "crop":
            return center
        snap = self.stats.snapshot() if self.stats else None
        return panel.compose(center, LCD_SIZE, self._bg or self._fill, snap, self._accent)

    def _emit(self, img: Image.Image, record: bool = True):
        center = self._center(img)
        if record:
            self._loop.append(_jpeg(center, 90))
        self.lcd.send_jpeg(_jpeg(self._compose(center), self.s.jpeg_quality))

    def _replay(self, until: Callable[[], bool], why: str):
        """Döngü tamponundaki son saniyeleri, koşul sağlanana dek tekrar oynatır."""
        frames = list(self._loop)
        if not frames:
            return
        self._set_status(f"Döngü ({why}): {self.current.title if self.current else ''}")
        interval = 1.0 / max(1, self.s.fps)
        i, last_check = 0, 0.0
        while not self._stop.is_set() and not self._resync.is_set():
            t = time.monotonic()
            center = Image.open(io.BytesIO(frames[i % len(frames)])).convert("RGB")
            self.lcd.send_jpeg(_jpeg(self._compose(center), self.s.jpeg_quality))
            i += 1
            if t - last_check > 0.5:
                last_check = t
                if until():
                    return
            time.sleep(max(0.0, interval - (time.monotonic() - t)))

    # -- ana döngü ---------------------------------------------------------------
    def _run(self):
        while not self._stop.is_set():
            try:
                if self._paused.is_set():
                    self._close_window()
                    self._set_status("Duraklatıldı")
                    self._wait(1)
                    continue
                if trcc_running():
                    self._close_window()
                    self.lcd.close()
                    self._set_status("TRCC açık; LCD'yi o kullanıyor (TRCC'yi kapatın)")
                    self._wait(5)
                    continue
                if self.lcd.dev is None:
                    self.lcd.open()
                    log.info("LCD bağlandı, seri %s", self.lcd.serial)
                sel = current_selection(Path(self.s.we_dir), self.s.monitor)
                if sel is None:
                    self._set_status("Wallpaper Engine seçimi okunamadı")
                    self._wait(5)
                    continue
                if self.current is None or sel.file != self.current.file:
                    self._loop.clear()
                    self._style_at = 0.0
                self.current = sel
                self._resync.clear()
                if sel.kind == "video" and self.ffmpeg:
                    self._close_window()
                    self._play_video(sel)
                elif self.s.live_scenes and self._play_window(sel):
                    pass
                else:
                    self._show_still(sel)
            except LcdError as e:
                self.lcd.close()
                self._set_status(f"LCD bekleniyor: {e}")
                self._wait(3)
            except OSError as e:
                self.lcd.close()
                self._set_status(f"LCD bağlantısı koptu: {e}")
                self._wait(3)
            except Exception:  # noqa: BLE001
                log.exception("beklenmeyen hata")
                self._wait(5)

    def _wait(self, seconds: float):
        self._resync.wait(seconds)

    def _selection_changed(self, sel: Selection) -> bool:
        if self._resync.is_set() or self._stop.is_set():
            return True
        now = current_selection(Path(self.s.we_dir), self.s.monitor)
        return now is not None and now.file != sel.file

    # -- durağan -----------------------------------------------------------------
    def _show_still(self, sel: Selection):
        img = still_image(sel)
        if img is None:
            self._set_status(f"Görsel üretilemedi: {sel.title}")
            self._wait(10)
            return
        self._style_at = 0.0
        center = self._center(img)
        self._set_status(f"LCD: {sel.title}")
        last_check = time.monotonic()
        while not self._stop.is_set():
            # paneller canlı; cihaz kare gelmezse logoya döner, bu yüzden düzenli gönder
            self.lcd.send_jpeg(_jpeg(self._compose(center), self.s.jpeg_quality))
            if self._resync.wait(0.5):
                return
            if time.monotonic() - last_check >= self.s.check_seconds:
                last_check = time.monotonic()
                if self._selection_changed(sel) or trcc_running():
                    return

    # -- canlı (WE penceresi) -------------------------------------------------------
    def _play_window(self, sel: Selection) -> bool:
        """Arka planı gizli bir WE penceresinde oynatıp yakalar. Açılamazsa False."""
        from . import wewindow

        size = LCD_SIZE if self.s.mode == "crop" else (1280, 720)
        # Pencere açıksa yeni arka plan aynı pencereye yüklenir (ekranda hiçbir şey belirmez).
        h = wewindow.open_in_window(Path(self.s.we_dir) / "wallpaper64.exe", sel.file, size)
        if not h:
            log.warning("WE penceresi açılamadı; durağan görüntüye dönülüyor")
            self._close_window()
            return False
        if self.s.mute_we:
            wewindow.mute_wallpaper_engine(Path(self.s.we_dir) / "wallpaper64.exe")
        if self._cap is None or self._cap.hwnd != h or self._cap.closed.is_set():
            if self._cap is not None:
                self._cap.stop()
            self._cap = wewindow.WindowCapture(h)
        cap = self._cap
        self._set_status(f"LCD (canlı): {sel.title}")
        seq, last_frame_at = 0, time.monotonic()
        last_check = time.monotonic()
        interval = 1.0 / max(1, self.s.fps)
        try:
            while not self._stop.is_set():
                frame, new_seq = cap.latest(seq)
                now = time.monotonic()
                if frame is not None:
                    seq, last_frame_at = new_seq, now
                    data, w, hh = frame
                    self._emit(Image.frombuffer("RGBA", (w, hh), data, "raw", "BGRA", 0, 1).convert("RGB"))
                elif now - last_frame_at > 1.0 and self._loop:
                    # WE kare üretmiyor (tam ekran oyunda kendini duraklatır): son saniyeleri döngüle
                    self._replay(lambda: cap.latest(seq)[0] is not None or self._selection_changed(sel)
                                 or trcc_running(), "Wallpaper Engine duraklatıldı")
                    self._set_status(f"LCD (canlı): {sel.title}")
                    last_frame_at = time.monotonic()
                if cap.closed.is_set() or not wewindow.find_window():
                    log.info("WE penceresi kapandı; yeniden açılacak")
                    self._close_window()
                    return True
                # kare işlemek zaten zaman aldıysa beklemeden devam et
                if self._resync.wait(max(0.002, interval - (time.monotonic() - now))):
                    return True
                if self.s.pause_video_in_fullscreen and now - last_check >= 1.0 and fullscreen_active() and self._loop:
                    # oyunda: WE'ye bağlı kalmadan son saniyeleri döngüle, çıkınca canlıya dön
                    self._replay(lambda: not fullscreen_active() or self._selection_changed(sel) or trcc_running(),
                                 "tam ekran")
                    self._set_status(f"LCD (canlı): {sel.title}")
                    seq, last_frame_at = cap.latest(seq)[1], time.monotonic()
                if now - last_check >= self.s.check_seconds:
                    last_check = now
                    if self.s.mute_we:
                        wewindow.mute_wallpaper_engine()
                    if trcc_running():
                        self._close_window()
                        return True
                    if self._selection_changed(sel):
                        return True  # pencere açık kalır; yeni arka plan ona yüklenecek
        except BaseException:
            self._close_window()
            raise
        return True

    def _close_window(self):
        from . import wewindow

        if self._cap is not None:
            self._cap.stop()
            self._cap = None
        wewindow.close_window()

    # -- video -------------------------------------------------------------------
    def _video_size(self, sel: Selection) -> tuple[int, int] | None:
        probe = Path(self.ffmpeg).with_name("ffprobe.exe")
        if not probe.exists():
            return None
        try:
            out = subprocess.run([str(probe), "-v", "error", "-select_streams", "v:0", "-show_entries",
                                  "stream=width,height", "-of", "json", str(sel.file)],
                                 capture_output=True, timeout=15, creationflags=CREATE_NO_WINDOW)
            st = json.loads(out.stdout)["streams"][0]
            return int(st["width"]), int(st["height"])
        except Exception:  # noqa: BLE001
            return None

    def _play_video(self, sel: Selection):
        W, H = LCD_SIZE
        if self.s.mode == "crop":
            vf, size = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", LCD_SIZE
        else:
            src = self._video_size(sel) or (1920, 1080)
            s = min(W / src[0], H / src[1])
            size = (max(2, round(src[0] * s) // 2 * 2), max(2, round(src[1] * s) // 2 * 2))
            vf = f"scale={size[0]}:{size[1]}"
        frame_bytes = size[0] * size[1] * 3
        cmd = [self.ffmpeg, "-v", "error", "-stream_loop", "-1", "-re", "-i", str(sel.file), "-an",
               "-vf", f"{vf},fps={self.s.fps}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        self._set_status(f"LCD (video): {sel.title}")
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                bufsize=frame_bytes * 2, creationflags=CREATE_NO_WINDOW)
        last_check = time.monotonic()
        try:
            while not self._stop.is_set():
                raw = proc.stdout.read(frame_bytes)
                if len(raw) < frame_bytes:
                    break
                self._emit(Image.frombuffer("RGB", size, raw, "raw", "RGB", 0, 1))
                if self._resync.is_set():
                    return
                if time.monotonic() - last_check >= 1.0:
                    last_check = time.monotonic()
                    if self.s.pause_video_in_fullscreen and fullscreen_active() and self._loop:
                        # oyunda video çözmeyi durdur, son saniyeleri döngüle; çıkınca baştan devam
                        proc.kill()
                        self._replay(lambda: not fullscreen_active() or self._selection_changed(sel)
                                     or trcc_running(), "tam ekran")
                        return
                    if self._selection_changed(sel) or trcc_running():
                        return
        finally:
            proc.kill()
            proc.wait(timeout=5)
