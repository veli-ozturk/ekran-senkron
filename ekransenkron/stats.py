"""Canlı sistem verileri (saniyede bir): işlemci, RAM, NVIDIA ekran kartı."""
from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field

import psutil

log = logging.getLogger(__name__)
HISTORY = 60


@dataclass
class Snapshot:
    cpu: float = 0.0
    ram_used: float = 0.0       # GB
    ram_total: float = 0.0      # GB
    gpu: float | None = None
    gpu_temp: float | None = None
    vram_used: float | None = None   # GB
    vram_total: float | None = None  # GB
    gpu_power: float | None = None   # W
    gpu_clock: int | None = None     # MHz
    cpu_hist: list[float] = field(default_factory=list)
    ram_hist: list[float] = field(default_factory=list)
    gpu_hist: list[float] = field(default_factory=list)
    temp_hist: list[float] = field(default_factory=list)


class Stats:
    def __init__(self, period: float = 1.0):
        self.period = period
        self._lock = threading.Lock()
        self._snap = Snapshot()
        self._hist = {k: deque(maxlen=HISTORY) for k in ("cpu", "ram", "gpu", "temp")}
        self._stop = threading.Event()
        self._nv = None
        try:
            import pynvml

            pynvml.nvmlInit()
            self._nv = (pynvml, pynvml.nvmlDeviceGetHandleByIndex(0))
        except Exception as e:  # noqa: BLE001
            log.info("NVIDIA verisi yok: %s", e)
        psutil.cpu_percent(None)
        self._t = threading.Thread(target=self._run, name="stats", daemon=True)
        self._t.start()

    def stop(self):
        self._stop.set()

    def snapshot(self) -> Snapshot:
        with self._lock:
            return self._snap

    def _run(self):
        while not self._stop.wait(self.period):
            s = Snapshot()
            s.cpu = psutil.cpu_percent(None)
            vm = psutil.virtual_memory()
            s.ram_used, s.ram_total = (vm.total - vm.available) / 2**30, vm.total / 2**30
            if self._nv:
                nv, h = self._nv
                try:
                    s.gpu = float(nv.nvmlDeviceGetUtilizationRates(h).gpu)
                    s.gpu_temp = float(nv.nvmlDeviceGetTemperature(h, 0))
                    m = nv.nvmlDeviceGetMemoryInfo(h)
                    s.vram_used, s.vram_total = m.used / 2**30, m.total / 2**30
                    s.gpu_power = nv.nvmlDeviceGetPowerUsage(h) / 1000
                    s.gpu_clock = nv.nvmlDeviceGetClockInfo(h, 0)
                except Exception as e:  # noqa: BLE001
                    log.debug("NVML okunamadı: %s", e)
            self._hist["cpu"].append(s.cpu)
            self._hist["ram"].append(100 * s.ram_used / max(s.ram_total, 1))
            self._hist["gpu"].append(s.gpu or 0.0)
            self._hist["temp"].append(s.gpu_temp or 0.0)
            s.cpu_hist, s.ram_hist = list(self._hist["cpu"]), list(self._hist["ram"])
            s.gpu_hist, s.temp_hist = list(self._hist["gpu"]), list(self._hist["temp"])
            with self._lock:
                self._snap = s
