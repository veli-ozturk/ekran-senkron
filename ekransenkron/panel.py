"""LCD'nin yanlarındaki boşluklara canlı sistem paneli çizer."""
from __future__ import annotations

import colorsys
from dataclasses import dataclass
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .stats import Snapshot, cpu_name

_CPU_NAME = cpu_name()

FONT = "C:/Windows/Fonts/bahnschrift.ttf"
WHITE = (245, 245, 245, 255)
GREY = (175, 175, 180, 255)


@lru_cache(maxsize=32)
def font(size: int, weight: str = "Regular") -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(FONT, size)
    try:
        f.set_variation_by_name(weight)
    except Exception:  # noqa: BLE001 - değişken yazı tipi desteklenmiyorsa normal kalsın
        pass
    return f


def accent_from(img: Image.Image) -> tuple[int, int, int]:
    """Görselin en canlı renk tonundan parlak bir vurgu rengi üretir."""
    small = img.convert("RGB").resize((48, 27))
    hues, weight = [], 0.0
    for r, g, b in small.getdata():
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if s > 0.35 and v > 0.3:
            w = s * v
            hues.append((h, w))
            weight += w
    if not hues:
        return (90, 200, 255)
    # dairesel ortalama (kırmızı 0/1 sınırında doğru çalışsın)
    import math

    x = sum(math.cos(2 * math.pi * h) * w for h, w in hues) / weight
    y = sum(math.sin(2 * math.pi * h) * w for h, w in hues) / weight
    h = (math.atan2(y, x) / (2 * math.pi)) % 1.0
    r, g, b = colorsys.hsv_to_rgb(h, 0.65, 1.0)
    return int(r * 255), int(g * 255), int(b * 255)


@dataclass
class Block:
    label: str
    value: str
    unit: str
    sub: str
    hist: list[float]
    hist_max: float = 100.0


def _spark(d: ImageDraw.ImageDraw, box, hist, hmax, accent):
    x0, y0, x1, y1 = box
    if len(hist) < 2:
        return
    n = len(hist)
    pts = [(x0 + (x1 - x0) * i / (60 - 1) + (x1 - x0) * (60 - n) / (60 - 1), y1 - (y1 - y0) * min(v, hmax) / hmax)
           for i, v in enumerate(hist)]
    d.polygon(pts + [(pts[-1][0], y1), (pts[0][0], y1)], fill=accent + (55,))
    d.line(pts, fill=accent + (255,), width=2)
    d.line([(x0, y1), (x1, y1)], fill=(255, 255, 255, 40), width=1)


def _block(d: ImageDraw.ImageDraw, x, y, w, h, b: Block, accent):
    pad = 14
    d.text((x + pad, y + 12), " ".join(b.label), font=font(22, "SemiBold"), fill=accent + (255,))
    big = font(88, "Bold")
    unit = font(34, "SemiBold")
    # çok geniş değerlerde (ör. "100") büyük yazıyı sığacak kadar küçült
    size = 88
    while size > 56 and d.textlength(b.value, font=font(size, "Bold")) + d.textlength(b.unit, font=unit) + 6 > w - 2 * pad:
        size -= 4
    big = font(size, "Bold")
    d.text((x + pad - 3, y + 30 + (88 - size)), b.value, font=big, fill=WHITE)
    vw = d.textlength(b.value, font=big)
    d.text((x + pad + vw + 4, y + 70), b.unit, font=unit, fill=GREY)
    _spark(d, (x + pad, y + 140, x + w - pad, y + 186), b.hist, b.hist_max, accent)
    d.text((x + pad, y + 196), b.sub, font=font(20, "Regular"), fill=GREY)


def _fmt(v, nd=0):
    return "–" if v is None else (f"{v:.{nd}f}")


def blocks_for(s: Snapshot) -> tuple[list[Block], list[Block]]:
    left = [
        Block("CPU", _fmt(s.cpu), "%", _CPU_NAME, s.cpu_hist),
        Block("RAM", _fmt(100 * s.ram_used / s.ram_total if s.ram_total else None), "%",
              f"{s.ram_used:.1f} / {s.ram_total:.0f} GB", s.ram_hist),
    ]
    right = [
        Block("GPU", _fmt(s.gpu), "%", f"{_fmt(s.gpu_power)} W · {_fmt(s.gpu_clock)} MHz", s.gpu_hist),
        Block("GPU ISI", _fmt(s.gpu_temp), "°C",
              f"VRAM {_fmt(s.vram_used, 1)} / {_fmt(s.vram_total, 0)} GB", s.temp_hist, 100.0),
    ]
    return left, right


def render_side(width: int, height: int, blocks: list[Block], accent) -> Image.Image:
    im = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    bh = height // len(blocks)
    for i, b in enumerate(blocks):
        _block(d, 0, i * bh, width, bh, b, accent)
        if i:
            d.line([(16, i * bh), (width - 16, i * bh)], fill=(255, 255, 255, 35), width=1)
    return im


_side_cache: dict = {}


def _sides(snap: Snapshot, side: int, H: int, accent):
    key = (id(snap), side, H, accent)
    hit = _side_cache.get("key")
    if hit != key:
        left, right = blocks_for(snap)
        _side_cache.update(key=key, left=render_side(side, H, left, accent), right=render_side(side, H, right, accent))
    return _side_cache["left"], _side_cache["right"]


def compose(center: Image.Image, size: tuple[int, int], fill, snap: Snapshot | None, accent) -> Image.Image:
    """Ortaya görüntüyü, yanlara (yer varsa) paneli koyar. fill: renk ya da hazır arka plan görseli.

    Paneller veri değişince (saniyede bir) çizilir, aradaki karelerde önbellekten kullanılır.
    """
    W, H = size
    canvas = fill.copy() if isinstance(fill, Image.Image) else Image.new("RGB", size, fill)
    x = (W - center.width) // 2
    canvas.paste(center, (x, (H - center.height) // 2))
    side = x
    if snap is not None and side >= 150:
        lp, rp = _sides(snap, side, H, accent)
        canvas.paste(lp, (0, 0), lp)
        canvas.paste(rp, (W - side, 0), rp)
    return canvas
