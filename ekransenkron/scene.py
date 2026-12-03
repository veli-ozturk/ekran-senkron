"""Wallpaper Engine sahnesinin durağan bir görüntüsünü üretir.

Yalnızca resim katmanlarını (objects[].image) scene.json'daki konum, boyut ve ölçekle
birleştirir; parçacık, gölgelendirici efekti, ses görselleştirme ve metin katmanları atlanır.
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from .wepkg import read_pkg, tex_to_image


def _vec(s, n=3, default=0.0):
    if isinstance(s, dict):  # {"value": "...", "user": ...}
        s = s.get("value", "")
    if s is None:
        return [default] * n
    if isinstance(s, (int, float)):
        return [float(s)] * n
    parts = [float(p) for p in str(s).split()]
    return (parts + [default] * n)[:n]


class _Files:
    """Paket içi dosyalar + proje klasörü + Wallpaper Engine'in ortak 'assets' klasörü."""

    def __init__(self, project_dir: Path, pkg: dict[str, bytes]):
        self.project_dir = project_dir
        self.pkg = pkg
        we_root = project_dir
        while we_root.parent != we_root and we_root.name.lower() != "steamapps":
            we_root = we_root.parent
        self.assets = we_root / "common" / "wallpaper_engine" / "assets"

    def get(self, name: str) -> bytes | None:
        name = name.replace("\\", "/")
        if name in self.pkg:
            return self.pkg[name]
        for base in (self.project_dir, self.assets):
            p = base / name
            if p.is_file():
                return p.read_bytes()
        return None


def _texture_for(files: _Files, image_json: str) -> Image.Image | None:
    raw = files.get(image_json)
    if raw is None:
        return None
    model = json.loads(raw)
    mat_name = model.get("material")
    if not mat_name:
        return None
    mat_raw = files.get(mat_name)
    if mat_raw is None:
        return None
    mat = json.loads(mat_raw)
    try:
        tex_name = mat["passes"][0]["textures"][0]
    except (KeyError, IndexError, TypeError):
        return None
    if not tex_name:
        return None
    tex = files.get(f"materials/{tex_name}.tex")
    return tex_to_image(tex) if tex else None


def render_scene(project_dir: str | Path) -> Image.Image | None:
    project_dir = Path(project_dir)
    pkg_path = project_dir / "scene.pkg"
    pkg = read_pkg(pkg_path) if pkg_path.exists() else {}
    files = _Files(project_dir, pkg)
    raw = files.get("scene.json")
    if raw is None:
        return None
    scene = json.loads(raw)
    ortho = scene.get("general", {}).get("orthogonalprojection") or {}
    W, H = int(ortho.get("width", 1920)), int(ortho.get("height", 1080))
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    for obj in scene.get("objects", []):
        if "image" not in obj or obj.get("visible") is False:
            continue
        if isinstance(obj.get("visible"), dict) and obj["visible"].get("value") is False:
            continue
        tex = _texture_for(files, obj["image"])
        if tex is None:
            continue
        ox, oy, _ = _vec(obj.get("origin"))
        sx, sy, _ = _vec(obj.get("scale"), default=1.0)
        w, h = _vec(obj.get("size"), 2, 0.0)
        if not w or not h:
            w, h = tex.size
        dw, dh = max(1, round(w * sx)), max(1, round(h * sy))
        alpha = obj.get("alpha", 1.0)
        if isinstance(alpha, dict):
            alpha = alpha.get("value", 1.0)
        layer = tex.resize((dw, dh), Image.LANCZOS)
        if alpha is not None and float(alpha) < 1:
            a = layer.getchannel("A").point(lambda v: int(v * float(alpha)))
            layer.putalpha(a)
        x = round(ox - dw / 2)
        y = round((H - oy) - dh / 2)  # WE'de y ekseni aşağıdan yukarı
        canvas.alpha_composite(layer, (max(x, 0), max(y, 0)),
                               (max(-x, 0), max(-y, 0)))
    return canvas.convert("RGB")
