"""JPEG dosyasının işaretçilerini ve örnekleme bilgisini yazdırır."""
import io
import struct
import sys
from pathlib import Path

NAMES = {0xC0: "SOF0 (baseline)", 0xC1: "SOF1", 0xC2: "SOF2 (progressive)", 0xC4: "DHT", 0xDB: "DQT",
         0xDD: "DRI", 0xDA: "SOS", 0xE0: "APP0", 0xE1: "APP1", 0xFE: "COM"}


def info(data: bytes) -> list[str]:
    out, i = [], 2
    while i < len(data):
        if data[i] != 0xFF:
            break
        m = data[i + 1]
        ln = struct.unpack(">H", data[i + 2:i + 4])[0]
        seg = data[i + 4:i + 2 + ln]
        s = f"{NAMES.get(m, hex(m))} len={ln}"
        if m in (0xC0, 0xC1, 0xC2):
            h, w, nc = struct.unpack(">HHB", seg[1:6])
            comps = [f"id{seg[6 + 3 * k]}:{seg[7 + 3 * k] >> 4}x{seg[7 + 3 * k] & 15}" for k in range(nc)]
            s += f" {w}x{h} {' '.join(comps)}"
        if m == 0xDD:
            s += f" restart={struct.unpack('>H', seg[:2])[0]}"
        out.append(s)
        if m == 0xDA:
            break
        i += 2 + ln
    return out


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print("==", p)
        print("\n".join(info(Path(p).read_bytes())))
    if len(sys.argv) == 1:
        from PIL import Image
        b = io.BytesIO()
        Image.new("RGB", (1280, 480), "green").save(b, "JPEG", quality=90)
        print("== PIL varsayılan")
        print("\n".join(info(b.getvalue())))
