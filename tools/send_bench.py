"""LCD gönderim hızını ölçer."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image  # noqa: E402

from ekransenkron import fit  # noqa: E402
from ekransenkron.engine import _jpeg  # noqa: E402
from ekransenkron.trlcd import ThermalrightLcd  # noqa: E402

src = sys.argv[1] if len(sys.argv) > 1 else "_inceleme/wewin.jpg"
j = _jpeg(fit.fit_solid(Image.open(src).convert("RGB"), (1280, 480), (20, 0, 0)), 88)
with ThermalrightLcd() as lcd:
    t, acks = time.perf_counter(), 0
    for _ in range(60):
        lcd.send_jpeg(j)
        pass
    dt = (time.perf_counter() - t) / 60 * 1000
    print(f"{len(j) // 1024} KB, gönder {dt:.1f} ms/kare")

