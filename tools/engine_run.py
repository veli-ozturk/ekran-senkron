"""Motoru tepsisiz çalıştırır. Kullanım: engine_run.py [saniye] [zorla_dosya]"""
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ekransenkron import engine as eng  # noqa: E402
from ekransenkron.wallpaper import Selection  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 20
if len(sys.argv) > 2 and sys.argv[2] != "-":
    f = Path(sys.argv[2])
    eng.current_selection = lambda *_a, **_k: Selection(f, f.parent)
if len(sys.argv) > 3:  # "a-b": a. ile b. saniyeler arası tam ekran oyun varmış gibi davran
    a, b = (float(x) for x in sys.argv[3].split("-"))
    _t0 = time.time()
    eng.fullscreen_active = lambda: a <= time.time() - _t0 <= b

e = eng.Engine(eng.Settings())
print("ffmpeg:", e.ffmpeg)
t0 = time.time()
sent = [0]
orig = e.lcd.send_jpeg


def counting(j):
    sent[0] += 1
    orig(j)


e.lcd.send_jpeg = counting
e.start()
time.sleep(secs)
e.stop()
print(f"durum: {e.status} | gönderilen kare: {sent[0]} ({sent[0] / secs:.1f}/sn)")
