"""Kaydedilmiş döngü klipleri.

Her klip bir klasör: frames.mjpg (art arda JPEG'ler), meta.json (başlık, tarih, fps, renkler,
kare uzunlukları) ve thumb.jpg (önizleme). Kareler LCD'nin ortasındaki görüntüdür; yan paneller
oynatılırken canlı çizilir.
"""
from __future__ import annotations

import io
import json
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image


@dataclass
class Clip:
    path: Path
    title: str
    created: float
    fps: int
    fill: tuple[int, int, int]
    accent: tuple[int, int, int]
    frame_count: int
    source: str = ""
    auto: bool = False

    @property
    def name(self) -> str:
        return self.path.name


def _slug(s: str) -> str:
    s = re.sub(r"[^\w\- ]+", "", s, flags=re.UNICODE).strip().replace(" ", "_")
    return s[:40] or "klip"


def save(root: Path, frames: list[bytes], title: str, fps: int, fill, accent, source: str = "",
         auto: bool = False) -> Clip | None:
    if not frames:
        return None
    root.mkdir(parents=True, exist_ok=True)
    created = time.time()
    folder = root / f"{time.strftime('%Y%m%d-%H%M%S', time.localtime(created))}_{_slug(title)}"
    folder.mkdir(exist_ok=True)
    with open(folder / "frames.mjpg", "wb") as f:
        for fr in frames:
            f.write(fr)
    meta = {"title": title, "created": created, "fps": fps, "fill": list(fill), "accent": list(accent),
            "lengths": [len(fr) for fr in frames], "source": source, "auto": auto}
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), "utf-8")
    thumb = Image.open(io.BytesIO(frames[len(frames) // 2])).convert("RGB")
    thumb.thumbnail((320, 180))
    thumb.save(folder / "thumb.jpg", quality=85)
    return _load_meta(folder)


def _load_meta(folder: Path) -> Clip | None:
    try:
        m = json.loads((folder / "meta.json").read_text("utf-8"))
        return Clip(folder, m.get("title", folder.name), m.get("created", 0), int(m.get("fps", 20)),
                    tuple(m.get("fill", (0, 0, 0))), tuple(m.get("accent", (90, 200, 255))),
                    len(m.get("lengths", [])), m.get("source", ""), bool(m.get("auto", False)))
    except (OSError, ValueError):
        return None


def list_clips(root: Path) -> list[Clip]:
    if not root.is_dir():
        return []
    clips = [c for d in root.iterdir() if d.is_dir() and (c := _load_meta(d))]
    return sorted(clips, key=lambda c: c.created, reverse=True)


def get(root: Path, name: str | None) -> Clip | None:
    if not name:
        return None
    d = root / name
    return _load_meta(d) if d.is_dir() else None


def frames(clip: Clip) -> list[bytes]:
    lengths = json.loads((clip.path / "meta.json").read_text("utf-8"))["lengths"]
    data = (clip.path / "frames.mjpg").read_bytes()
    out, o = [], 0
    for n in lengths:
        out.append(data[o:o + n])
        o += n
    return out


def delete(clip: Clip):
    shutil.rmtree(clip.path, ignore_errors=True)


def prune(root: Path, keep: int, protect: str | None = None):
    """En yeni `keep` klip kalır (sabitlenmiş klip asla silinmez)."""
    for c in list_clips(root)[keep:]:
        if c.name != protect:
            delete(c)
