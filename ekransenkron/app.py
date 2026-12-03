"""Ekran Senkron tepsi uygulaması."""
from __future__ import annotations

import ctypes
import json
import logging
import logging.handlers
import os
import sys
from dataclasses import asdict, fields
from pathlib import Path

from PIL import Image, ImageDraw

from .engine import Engine, Settings

APP = "Ekran Senkron"


def app_dir() -> Path:
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]


SETTINGS_FILE = app_dir() / "ayarlar.json"
LOG_FILE = app_dir() / "gunluk.log"


def load_settings() -> Settings:
    s = Settings()
    try:
        data = json.loads(SETTINGS_FILE.read_text("utf-8"))
        names = {f.name for f in fields(Settings)}
        for k, v in data.items():
            if k in names:
                setattr(s, k, v)
    except FileNotFoundError:
        save_settings(s)
    except (OSError, ValueError) as e:
        logging.warning("ayarlar.json okunamadı, varsayılanlar kullanılıyor: %s", e)
    return s


def save_settings(s: Settings):
    SETTINGS_FILE.write_text(json.dumps(asdict(s), ensure_ascii=False, indent=2), "utf-8")


def setup_logging():
    h = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=512_000, backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[h], format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def single_instance() -> bool:
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\EkranSenkron")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def icon_image(active: bool = True) -> Image.Image:
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([4, 18, 60, 46], 6, fill=(200, 30, 30) if active else (110, 110, 110))
    d.rectangle([10, 24, 54, 40], fill=(20, 20, 20))
    d.polygon([(26, 27), (26, 37), (36, 32)], fill="white")
    return im


def main():
    setup_logging()
    if not single_instance():
        return
    import pystray

    settings = load_settings()
    engine: Engine
    tray: pystray.Icon

    def on_status(msg: str):
        try:
            tray.title = f"{APP}\n{msg}"[:127]
            tray.icon = icon_image(not engine.paused and "LCD" in msg)
        except NameError:
            pass

    engine = Engine(settings, on_status, clips_root=app_dir() / "klipler")

    def pin_clip(name: str):
        settings.pinned_clip = name
        save_settings(settings)
        engine.resync()

    def unpin_clip():
        settings.pinned_clip = ""
        save_settings(settings)
        engine.resync()

    def open_clips(_icon=None, _item=None):
        from .picker import open_picker
        open_picker(root_dir=engine.clips_root, pinned=lambda: settings.pinned_clip, on_pin=pin_clip,
                    on_unpin=unpin_clip, on_save_now=engine.save_current_clip)

    def toggle_auto_wall(_icon, _item):
        settings.auto_save_wallpapers = not settings.auto_save_wallpapers
        save_settings(settings)

    def save_now(_icon, _item):
        clip = engine.save_current_clip()
        if clip and tray.HAS_NOTIFICATION:
            tray.notify(f"Klip kaydedildi: {clip.title}", APP)

    def set_mode(mode, fill=None):
        def _f(_icon, _item):
            settings.mode = mode
            if fill:
                settings.fill = fill
            save_settings(settings)
            engine.resync()
        return _f

    def checked(mode, fill=None):
        return lambda _item: settings.mode == mode and (fill is None or settings.fill == fill)

    def toggle_pause(_icon, _item):
        engine.set_paused(not engine.paused)

    def toggle_panel(_icon, _item):
        settings.stats_panel = not settings.stats_panel
        save_settings(settings)
        if settings.stats_panel and engine.stats is None:
            from .stats import Stats
            engine.stats = Stats()
        elif not settings.stats_panel and engine.stats is not None:
            engine.stats.stop()
            engine.stats = None
        engine.resync()

    def open_log(_icon, _item):
        os.startfile(LOG_FILE)

    def quit_app(icon, _item):
        engine.stop()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem(lambda _i: engine.status, None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Şimdi senkronla", lambda _i, _t: engine.resync(), default=True),
        pystray.MenuItem("Duraklat", toggle_pause, checked=lambda _i: engine.paused),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Klipler…", open_clips),
        pystray.MenuItem("Şu anki 6 saniyeyi kaydet", save_now),
        pystray.MenuItem("Her arka planı otomatik kaydet", toggle_auto_wall,
                         checked=lambda _i: settings.auto_save_wallpapers),
        pystray.MenuItem("Canlıya dön", lambda _i, _t: unpin_clip(), visible=lambda _i: bool(settings.pinned_clip)),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("LCD görünümü", pystray.Menu(
            pystray.MenuItem("Sığdır (kenar rengi)", set_mode("fit", "edge"), checked=checked("fit", "edge"), radio=True),
            pystray.MenuItem("Sığdır (siyah)", set_mode("fit", "black"), checked=checked("fit", "black"), radio=True),
            pystray.MenuItem("Sığdır (bulanık)", set_mode("fit", "blur"), checked=checked("fit", "blur"), radio=True),
            pystray.MenuItem("Doldur (kırp)", set_mode("crop"), checked=checked("crop"), radio=True),
        )),
        pystray.MenuItem("Sistem paneli (CPU/RAM/GPU)", toggle_panel, checked=lambda _i: settings.stats_panel),
        pystray.MenuItem("Günlüğü aç", open_log),
        pystray.MenuItem("Çıkış", quit_app),
    )
    tray = pystray.Icon("EkranSenkron", icon_image(), APP, menu)
    engine.start()
    tray.run()


if __name__ == "__main__":
    main()
