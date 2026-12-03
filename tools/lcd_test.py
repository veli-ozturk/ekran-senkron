"""Thermalright LCD'ye test karesi gönderir ve cihazın yanıtlarını yazdırır (TRCC kapalı olmalı).

Kullanım: python -I tools/lcd_test.py [jpeg_dosyası] [saniye]
"""
import io
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from ekransenkron.trlcd import ThermalrightLcd  # noqa: E402


def frame(n: int) -> bytes:
    img = Image.new("RGB", (1280, 480), (20, 110, 60))
    d = ImageDraw.Draw(img)
    d.text((80, 150), f"EKRAN SENKRON {n:03d}", font=ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 96), fill="white")
    d.rectangle([0, 0, 1279, 479], outline="yellow", width=8)
    d.text((20, 10), "sol ust", font=ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 36), fill="yellow")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


fixed = Path(sys.argv[1]).read_bytes() if len(sys.argv) > 1 and sys.argv[1] != "-" else None
seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 15

with ThermalrightLcd() as lcd:
    print("bağlandı, seri:", lcd.serial)
    t0, n = time.time(), 0
    while time.time() - t0 < seconds:
        lcd.send_jpeg(fixed or frame(n))
        n += 1
        r = lcd.dev.read(513, 30)
        if r and n < 5:
            print("yanıt:", bytes(r[:24]).hex(" "))
        time.sleep(0.05)
    print("gönderilen kare:", n)
