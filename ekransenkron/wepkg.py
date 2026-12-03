"""Wallpaper Engine scene.pkg ve .tex okuyucu (yalnız okuma).

pkg: "PKGVxxxx" sürüm dizgesi, dosya sayısı, (ad, ofset, uzunluk) tablosu, ardından veri.
tex: "TEXV0005" / "TEXI0001" başlıkları, biçim ve boyutlar, "TEXB000n" kap, mipmap listesi.
"""
from __future__ import annotations

import io
import struct
from dataclasses import dataclass
from pathlib import Path


def _u32(b: bytes, o: int) -> int:
    return struct.unpack_from("<I", b, o)[0]


def _pstr(b: bytes, o: int) -> tuple[str, int]:
    n = _u32(b, o)
    return b[o + 4:o + 4 + n].decode("utf-8", "replace"), o + 4 + n


def read_pkg(path: str | Path) -> dict[str, bytes]:
    data = Path(path).read_bytes()
    _ver, o = _pstr(data, 0)
    count = _u32(data, o)
    o += 4
    entries = []
    for _ in range(count):
        name, o = _pstr(data, o)
        off, ln = struct.unpack_from("<II", data, o)
        o += 8
        entries.append((name, off, ln))
    base = o
    return {name: data[base + off:base + off + ln] for name, off, ln in entries}


def _cstr(b: bytes, o: int) -> tuple[str, int]:
    end = b.index(b"\x00", o)
    return b[o:end].decode("ascii", "replace"), end + 1


@dataclass
class TexInfo:
    fmt: int
    flags: int
    tex_w: int
    tex_h: int
    img_w: int
    img_h: int
    container: str
    image_format: int
    mip_count: int


def tex_to_image(tex: bytes):
    """Bir .tex dosyasının en büyük mipmap'ini PIL Image olarak döndürür (desteklenmezse None)."""
    from PIL import Image

    o = 0
    magic, o = _cstr(tex, o)
    magic2, o = _cstr(tex, o)
    if not magic.startswith("TEXV") or not magic2.startswith("TEXI"):
        return None
    fmt, flags, tw, th, iw, ih, _unk = struct.unpack_from("<7I", tex, o)
    o += 28
    cont, o = _cstr(tex, o)
    image_count = _u32(tex, o)
    o += 4
    image_format = -1
    if cont in ("TEXB0003", "TEXB0004"):
        image_format = struct.unpack_from("<i", tex, o)[0]
        o += 4
    if cont == "TEXB0004":
        o += 4  # isVideoMp4
    mip_count = _u32(tex, o)
    o += 4
    # ilk mipmap = en büyük
    mw, mh = struct.unpack_from("<II", tex, o)
    o += 8
    compressed = 0
    dec_size = 0
    if cont in ("TEXB0002", "TEXB0003", "TEXB0004"):
        compressed, dec_size = struct.unpack_from("<iI", tex, o)
        o += 8
    size = _u32(tex, o)
    o += 4
    payload = tex[o:o + size]
    if compressed == 1:
        import lz4.block  # type: ignore

        payload = lz4.block.decompress(payload, uncompressed_size=dec_size)
    # Gömülü bir resim dosyası (PNG/JPEG) ise doğrudan aç
    if payload[:4] == b"\x89PNG" or payload[:2] == b"\xff\xd8":
        img = Image.open(io.BytesIO(payload))
        img.load()
        return img.convert("RGBA")
    if fmt == 0:  # RGBA8888
        img = Image.frombytes("RGBA", (mw, mh), payload[: mw * mh * 4])
    elif fmt in (4, 6, 7):  # DXT5, DXT3, DXT1
        codec = {4: "DXT5", 6: "DXT3", 7: "DXT1"}[fmt]
        n = {"DXT1": 1, "DXT3": 2, "DXT5": 3}[codec]
        img = Image.frombytes("RGBA", (mw, mh), payload, "bcn", n)
    else:
        return None
    if iw and ih and (iw, ih) != (mw, mh):
        img = img.crop((0, 0, min(iw, mw), min(ih, mh)))
    return img.convert("RGBA")
