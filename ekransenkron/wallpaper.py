"""Wallpaper Engine'de ana monitörde seçili arka planı bulur ve kaynağını hazırlar."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

log = logging.getLogger(__name__)

DEFAULT_WE = Path(r"C:\Program Files (x86)\Steam\steamapps\common\wallpaper_engine")
VIDEO_EXT = {".mp4", ".webm", ".mkv", ".avi", ".mov", ".wmv"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp"}


@dataclass(frozen=True)
class Selection:
    file: Path          # config.json'daki dosya (scene.pkg, scene.json, .mp4, index.html ...)
    project_dir: Path

    @property
    def kind(self) -> str:
        ext = self.file.suffix.lower()
        if ext in VIDEO_EXT:
            return "video"
        if ext in IMAGE_EXT:
            return "image"
        if ext in (".pkg", ".json") and ((self.project_dir / "scene.pkg").exists() or self.file.name == "scene.json"):
            return "scene"
        return "other"

    @property
    def title(self) -> str:
        try:
            return json.loads((self.project_dir / "project.json").read_text("utf-8")).get("title", self.project_dir.name)
        except Exception:
            return self.file.stem


def config_path(we_dir: Path = DEFAULT_WE) -> Path:
    return we_dir / "config.json"


_key_state: dict[str, dict] = {}  # durum dosyası yolu -> {"seen": {anahtar: dosya}, "prefer": anahtar}


def _pick_key(candidates: dict[str, str], monitor: str, state_path: Path | None) -> str:
    """Monitörün kendi kaydı ile grubunun kaydı arasından güncel olanı seçer.

    Klon/yayılma düzeninde WE yeni seçimi bazen grup anahtarına, bazen MonitorN'e yazar; öteki
    eskide kalır ve yapıdan hangisinin geçerli olduğu anlaşılmaz. Bu yüzden en son değişen
    anahtar kazanır; tercih, yeniden başlatmada kaybolmasın diye diske yazılır.
    """
    if len(candidates) == 1:
        return next(iter(candidates))
    path = str(state_path) if state_path else ""
    st = _key_state.get(path)
    if st is None:
        st = {"seen": {}, "prefer": ""}
        if state_path:
            try:
                st.update(json.loads(state_path.read_text("utf-8")))
            except (OSError, ValueError):
                pass
        _key_state[path] = st
    seen = st["seen"]
    changed = [k for k, f in candidates.items() if k in seen and seen[k] != f]
    groups = [k for k in candidates if k != monitor]
    if changed:
        prefer = next((k for k in changed if k != monitor), changed[0])  # ikisi birden değiştiyse grup
    elif st.get("prefer") in candidates:
        prefer = st["prefer"]
    else:
        prefer = groups[0]  # ilk görüş: grup (klon/yayılma düzeni)
    dirty = prefer != st.get("prefer") or any(seen.get(k) != f for k, f in candidates.items())
    if prefer != st.get("prefer"):
        log.info("WE seçimi '%s' kaydından okunuyor", prefer)
    st["prefer"] = prefer
    seen.update(candidates)
    if dirty and state_path:
        try:
            state_path.write_text(json.dumps(st, ensure_ascii=False, indent=1), "utf-8")
        except OSError as e:
            log.debug("seçim durumu yazılamadı: %s", e)
    return prefer


def current_selection(we_dir: Path = DEFAULT_WE, monitor: str = "Monitor0",
                      state_path: Path | None = None) -> Selection | None:
    try:
        cfg = json.loads(config_path(we_dir).read_text("utf-8-sig"))
    except (OSError, ValueError) as e:
        log.warning("config.json okunamadı: %s", e)
        return None
    user = os.environ.get("USERNAME", "")
    blocks = [cfg.get(user)] + [v for k, v in cfg.items() if k != user and isinstance(v, dict)]
    for b in blocks:
        try:
            wc = b["general"]["wallpaperconfig"]
            sel = wc["selectedwallpapers"]
        except (TypeError, KeyError):
            continue
        # Monitör bir gruptaysa (klon/yayılma düzeni) seçim grubun ya da monitörün anahtarında olabilir.
        candidates = {monitor: (sel.get(monitor) or {}).get("file")}
        groups = ((wc.get("profile") or {}).get("groups") or {})
        for gid, g in groups.items():
            if monitor in (g or {}).get("monitors", []) and gid in sel:
                candidates[gid] = (sel.get(gid) or {}).get("file")
                break
        candidates = {k: f for k, f in candidates.items() if f}
        key = _pick_key(candidates, monitor, state_path) if candidates else monitor
        entry = sel.get(key) or next(iter(sel.values()), None)
        if entry and entry.get("file"):
            f = Path(entry["file"])
            return Selection(f, f.parent)
    return None


def preview_image(sel: Selection) -> Image.Image | None:
    try:
        meta = json.loads((sel.project_dir / "project.json").read_text("utf-8"))
        p = sel.project_dir / meta.get("preview", "preview.jpg")
        if p.exists():
            im = Image.open(p)
            im.seek(0)
            return im.convert("RGB")
    except Exception as e:  # noqa: BLE001
        log.debug("önizleme yok: %s", e)
    return None


def still_image(sel: Selection) -> Image.Image | None:
    """Durağan kaynak: sahne → katman birleştirme; resim → kendisi; diğerleri → önizleme."""
    kind = sel.kind
    if kind == "scene":
        from .scene import render_scene
        try:
            img = render_scene(sel.project_dir)
            if img is not None:
                return img
        except Exception as e:  # noqa: BLE001
            log.warning("sahne birleştirilemedi (%s), önizleme kullanılacak: %s", sel.title, e)
    if kind == "image" and sel.file.exists():
        return Image.open(sel.file).convert("RGB")
    return preview_image(sel)
