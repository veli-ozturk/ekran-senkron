"""LCD el sıkışma yanıtını ham olarak yazdırır."""
import time

import hid

d = [x for x in hid.enumerate(0x0416, 0x5302) if x["interface_number"] == 0][0]
print("rapor boyutu bilgisi yok; yol:", d["path"])
dev = hid.device()
dev.open_path(d["path"])
pkt = bytearray(513)
pkt[1:5] = bytes([0xDA, 0xDB, 0xDC, 0xDD])
pkt[13] = 1
print("yazilan:", dev.write(bytes(pkt)))
t = time.time()
while time.time() - t < 2:
    r = dev.read(1024, 200)
    if r:
        r = bytes(r)
        print(len(r), "bayt:")
        for i in range(0, min(len(r), 64), 16):
            print(f"{i:3d}: {r[i:i + 16].hex(' ')}")
dev.close()
