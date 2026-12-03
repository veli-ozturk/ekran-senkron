"""Senkron motoru: Wallpaper Engine seçimini izler, Thermalright LCD'ye kare akıtır."""
from __future__ import annotations

import io
import logging
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import psutil

from . import fit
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
    jpeg_quality: int = 88       # durağan kareler (PIL)
    video_q: int = 4             # ffmpeg mjpeg kalitesi (2 en iyi, 31 en kötü)
    check_seconds: float = 2.0
    we_dir: str = str(DEFAULT_WE)
    monitor: str = "Monitor0"
    extra: dict = field(default_factory=dict)


def find_ffmpeg() -> str | None:
    p = shutil.which("ffmpeg")
    if p:
        return p
    roots = [Path.home() / "AppData/Local/Microsoft/WinGet/Packages", Path(r"C:\Program Files\TRCCCAP")]
    for r in roots:
        if r.is_dir():
            hit = next(r.rglob("ffmpeg.exe"), None)
            if hit:
                return str(hit)
    return None


def trcc_running() -> bool:
    names = {"trcc.exe", "usblcd.exe", "usblcdnew.exe"}
    return any((p.info.get("name") or "").lower() in names for p in psutil.process_iter(["name"]))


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
        self.status = "başlatılıyor"
        self.current: Selection | None = None

    # -- dış arayüz ------------------------------------------------------------
    def start(self):
        self._thread = threading.Thread(target=self._run, name="engine", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._resync.set()
        if self._thread:
            self._thread.join(timeout=5)
        self.lcd.close()

    def resync(self):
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

    # -- ana döngü ---------------------------------------------------------------
    def _run(self):
        while not self._stop.is_set():
            try:
                if self._paused.is_set():
                    self._set_status("Duraklatıldı")
                    self._wait(1)
                    continue
                if trcc_running():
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
                self.current = sel
                self._resync.clear()
                if sel.kind == "video" and self.ffmpeg:
                    self._play_video(sel)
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
        frame = _jpeg(fit.make(img, LCD_SIZE, self.s.mode, self.s.focus_x, self.s.fill), self.s.jpeg_quality)
        self._set_status(f"LCD: {sel.title}")
        last_check = time.monotonic()
        while not self._stop.is_set():
            self.lcd.send_jpeg(frame)  # cihaz kare gelmezse logoya döner; sık yenile
            if self._resync.wait(0.5):
                return
            if time.monotonic() - last_check >= self.s.check_seconds:
                last_check = time.monotonic()
                if self._selection_changed(sel) or trcc_running():
                    return

    # -- video -------------------------------------------------------------------
    def _video_filter(self, sel: Selection) -> str:
        w, h = LCD_SIZE
        if self.s.mode == "crop":
            return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
        if self.s.fill == "blur":
            return (f"split[a][b];[a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
                    f"boxblur=20,eq=brightness=-0.15[bg];[b]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];"
                    f"[bg][fg]overlay=(W-w)/2:(H-h)/2")
        color = "000000"
        if self.s.fill == "edge":
            first = self._first_frame(sel)
            if first is not None:
                color = "%02x%02x%02x" % fit.edge_color(first)
        return f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x{color}"

    def _first_frame(self, sel: Selection):
        from PIL import Image
        try:
            out = subprocess.run([self.ffmpeg, "-v", "error", "-i", str(sel.file), "-frames:v", "1", "-f", "image2pipe",
                                  "-c:v", "png", "-"], capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW)
            return Image.open(io.BytesIO(out.stdout)).convert("RGB") if out.stdout else None
        except Exception:  # noqa: BLE001
            return None

    def _play_video(self, sel: Selection):
        vf = self._video_filter(sel)
        # FFmpeg ham RGB verir; JPEG'i Pillow üretir (cihaz FFmpeg'in mjpeg düzenini çözemiyor).
        from PIL import Image

        w, h = LCD_SIZE
        frame_bytes = w * h * 3
        cmd = [self.ffmpeg, "-v", "error", "-stream_loop", "-1", "-re", "-i", str(sel.file), "-an",
               "-vf", f"{vf},fps={self.s.fps}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        self._set_status(f"LCD (video): {sel.title}")
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                bufsize=frame_bytes * 2, creationflags=CREATE_NO_WINDOW)
        last_check = time.monotonic()
        quality = max(60, min(90, 95 - self.s.video_q * 5))
        try:
            while not self._stop.is_set():
                raw = proc.stdout.read(frame_bytes)
                if len(raw) < frame_bytes:
                    break
                self.lcd.send_jpeg(_jpeg(Image.frombuffer("RGB", (w, h), raw, "raw", "RGB", 0, 1), quality))
                if self._resync.is_set():
                    return
                if time.monotonic() - last_check >= self.s.check_seconds:
                    last_check = time.monotonic()
                    if self._selection_changed(sel) or trcc_running():
                        return
        finally:
            proc.kill()
            proc.wait(timeout=5)
