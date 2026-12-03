"""Thermalright USB LCD (VID 0416, PID 5302, 1280x480) sürücüsü.

Protokol TRCC'nin TRCC.exe (UCDevice, FormCZTV) ve UsbHid.dll dosyalarından çıkarıldı
(kendi cihazımızla birlikte çalışabilirlik için):
  - Arabirim 0, HID. Her çıkış raporu 513 bayt: rapor kimliği 0x00 + 512 bayt veri.
  - El sıkışma: DA DB DC DD, [12]=1. Yanıt (rapor kimliği dahil): [1:5]=DA DB DC DD, [13]=1,
    [17]=16 ise [21:37] seri numarası.
  - Kare: 20 baytlık başlık (DA DB DC DD | u32 2 | genişlik u16 | yükseklik u16 | u32 2 | jpeg uzunluğu u32)
    + JPEG verisi; 512 baytlık raporlara bölünerek gönderilir. JPEG 450 000 baytın altında olmalı.
"""
from __future__ import annotations

import struct
import threading
import time

import hid

VID, PID = 0x0416, 0x5302
MAGIC = bytes([0xDA, 0xDB, 0xDC, 0xDD])
REPORT = 512
MAX_JPEG = 450_000
FRAME_GAP = 0.02  # saniye; kare gönderiminden sonra cihaza çözme süresi


class LcdError(RuntimeError):
    pass


class ThermalrightLcd:
    def __init__(self, width: int = 1280, height: int = 480):
        self.width, self.height = width, height
        self.dev: hid.device | None = None
        self.serial = ""
        self._lock = threading.Lock()

    # -- bağlantı -----------------------------------------------------------
    def open(self) -> None:
        infos = [d for d in hid.enumerate(VID, PID) if d["interface_number"] == 0]
        if not infos:
            raise LcdError("Thermalright LCD bulunamadı (0416:5302).")
        dev = hid.device()
        try:
            dev.open_path(infos[0]["path"])
        except OSError as e:
            raise LcdError(f"LCD açılamadı: {e}") from e
        self.dev = dev
        self._handshake()

    def close(self) -> None:
        if self.dev is not None:
            self.dev.close()
            self.dev = None

    def _write(self, payload: bytes) -> None:
        buf = b"\x00" + payload + b"\x00" * (REPORT - len(payload))
        if self.dev.write(buf) < 0:
            raise LcdError("LCD'ye yazılamadı (bağlantı koptu mu?).")

    def _handshake(self) -> None:
        pkt = bytearray(20)
        pkt[0:4] = MAGIC
        pkt[12] = 1
        self._write(bytes(pkt))
        deadline = time.time() + 2
        while time.time() < deadline:
            resp = bytes(self.dev.read(REPORT + 1, 200))
            if not resp:
                continue
            # Windows'ta hidapi rapor kimliğini düşürebilir; iki hizalamayı da dene.
            for off in (0, 1):
                r = resp[off:]
                if r[0:4] == MAGIC and len(r) > 16 and r[12] == 1:
                    if r[16] == 16 and len(r) >= 36:
                        self.serial = r[20:36].hex().upper()
                    return
        raise LcdError("LCD el sıkışmaya yanıt vermedi.")

    # -- kare gönderme --------------------------------------------------------
    def send_jpeg(self, jpeg: bytes) -> None:
        if len(jpeg) >= MAX_JPEG:
            raise LcdError(f"JPEG çok büyük ({len(jpeg)} bayt); kaliteyi düşürün.")
        data = MAGIC + struct.pack("<IHHII", 2, self.width, self.height, 2, len(jpeg)) + jpeg
        with self._lock:
            for i in range(0, len(data), REPORT):
                self._write(data[i:i + REPORT])
            # Cihazın yanıtlarını boşalt; okunmayınca kareler gösterilmeyebiliyor.
            # Cihaz onay göndermez ama JPEG'i çözmek için süreye ihtiyaç duyar; kareler arası
            # bu boşluk olmadan arka arkaya gelen kareler hiç gösterilmiyor (deneyle bulundu).
            time.sleep(FRAME_GAP)

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *exc):
        self.close()
