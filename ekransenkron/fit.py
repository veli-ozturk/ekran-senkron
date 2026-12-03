"""Bir görseli hedef ekrana kırpmadan sığdırır (bulanık dolgulu) ya da odakla kırpar."""
from __future__ import annotations

from PIL import Image, ImageFilter


def cover(img: Image.Image, size: tuple[int, int], focus_x: float = 0.5, focus_y: float = 0.5) -> Image.Image:
    tw, th = size
    s = max(tw / img.width, th / img.height)
    r = img.resize((max(tw, round(img.width * s)), max(th, round(img.height * s))), Image.LANCZOS)
    x = round((r.width - tw) * focus_x)
    y = round((r.height - th) * focus_y)
    return r.crop((x, y, x + tw, y + th))


def fit_blur(img: Image.Image, size: tuple[int, int], blur: int = 40, dim: float = 0.55) -> Image.Image:
    """Görselin tamamı ortada; boşluklar aynı görselin bulanık, koyulaştırılmış hâliyle dolar."""
    tw, th = size
    small = img.copy()
    small.thumbnail((max(1, tw // 4), max(1, th // 4)))
    bg = cover(small, (max(1, tw // 4), max(1, th // 4))).filter(ImageFilter.GaussianBlur(blur / 4))
    bg = bg.resize((tw, th), Image.BILINEAR).point(lambda v: int(v * dim))
    s = min(tw / img.width, th / img.height)
    fg = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    bg.paste(fg, ((tw - fg.width) // 2, (th - fg.height) // 2))
    return bg


def edge_color(img: Image.Image) -> tuple[int, int, int]:
    """Görselin kenar piksellerinin ortalama rengi (boşluk dolgusu için)."""
    w, h = img.size
    strips = [img.crop((0, 0, w, 2)), img.crop((0, h - 2, w, h)), img.crop((0, 0, 2, h)), img.crop((w - 2, 0, w, h))]
    px = [p for s in strips for p in s.resize((32, 2) if s.width > s.height else (2, 32)).getdata()]
    return tuple(sum(c[i] for c in px) // len(px) for i in range(3))


def fit_solid(img: Image.Image, size: tuple[int, int], color=None) -> Image.Image:
    """Görselin tamamı ortada, keskin; boşluklar düz renk (varsayılan: kenar rengi)."""
    tw, th = size
    bg = Image.new("RGB", size, color or edge_color(img))
    s = min(tw / img.width, th / img.height)
    fg = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    bg.paste(fg, ((tw - fg.width) // 2, (th - fg.height) // 2))
    return bg


def make(img: Image.Image, size: tuple[int, int], mode: str = "fit", focus_x: float = 0.5, fill: str = "edge") -> Image.Image:
    """mode: fit (sığdır) | crop (odaklı kırp); fill: edge (kenar rengi) | black | blur."""
    img = img.convert("RGB")
    if mode == "crop":
        return cover(img, size, focus_x)
    if fill == "blur":
        return fit_blur(img, size)
    return fit_solid(img, size, (0, 0, 0) if fill == "black" else None)
