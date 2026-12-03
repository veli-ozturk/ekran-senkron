"""Wallpaper Engine sahnesinin durağan bir görüntüsünü üretir.

Yalnızca resim katmanlarını (objects[].image) scene.json'daki konum, boyut ve ölçekle
birleştirir; parçacık, gölgelendirici efekti, ses görselleştirme ve metin katmanları atlanır.
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from .wepkg import read_pkg, tex_to_image

Image.MAX_IMAGE_PIXELS = None  # bazı sahnelerde çok büyük (güvenilir, yerel) dokular var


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

    def get(self, name: str | None) -> bytes | None:
        if not name or not isinstance(name, str):
            return None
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
        if not obj.get("image") or obj.get("visible") is False:
            continue
        if isinstance(obj.get("visible"), dict) and obj["visible"].get("value") is False:
            continue
        try:
            tex = _texture_for(files, obj["image"])
        except Exception:  # noqa: BLE001 - desteklenmeyen doku: yalnız bu katmanı atla
            tex = None
        if tex is None:
            continue
        ox, oy, _ = _vec(obj.get("origin"))
        sx, sy, _ = _vec(obj.get("scale"), default=1.0)
        w, h = _vec(obj.get("size"), 2, 0.0)
        if not w or not h:
            w, h = tex.size
        dw, dh = abs(w * sx), abs(h * sy)
        if dw < 1 or dh < 1:
            continue
        x0 = ox - dw / 2
        y0 = (H - oy) - dh / 2  # WE'de y ekseni aşağıdan yukarı
        # Yalnız tuvalde görünen bölgeyi işle (taşan/çok büyük katmanlar için)
        vx0, vy0 = max(0.0, x0), max(0.0, y0)
        vx1, vy1 = min(float(W), x0 + dw), min(float(H), y0 + dh)
        if vx1 - vx0 < 1 or vy1 - vy0 < 1:
            continue
        fx, fy = tex.width / dw, tex.height / dh
        src = (int((vx0 - x0) * fx), int((vy0 - y0) * fy),
               max(int((vx0 - x0) * fx) + 1, int(round((vx1 - x0) * fx))),
               max(int((vy0 - y0) * fy) + 1, int(round((vy1 - y0) * fy))))
        out_w, out_h = int(round(vx1 - vx0)), int(round(vy1 - vy0))
        if out_w < 1 or out_h < 1:
            continue
        layer = tex.crop(src).resize((out_w, out_h), Image.LANCZOS)
        alpha = obj.get("alpha", 1.0)
        if isinstance(alpha, dict):
            alpha = alpha.get("value", 1.0)
        if alpha is not None and float(alpha) < 1:
            layer.putalpha(layer.getchannel("A").point(lambda v: int(v * float(alpha))))
        dx, dy = int(round(vx0)), int(round(vy0))
        layer = layer.crop((0, 0, min(out_w, W - dx), min(out_h, H - dy)))
        canvas.alpha_composite(layer, (dx, dy))
    return canvas.convert("RGB")
