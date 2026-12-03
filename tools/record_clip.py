"""Bir Wallpaper Engine arka planını adından bulup gizli pencerede oynatır ve 6 sn klibini kaydeder.

Kullanım: python -I tools/record_clip.py "jinx" [klip_klasoru]
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image  # noqa: E402

from ekransenkron import clips, fit, panel, wewindow  # noqa: E402
from ekransenkron.engine import LCD_SIZE, _jpeg  # noqa: E402
from ekransenkron.wallpaper import DEFAULT_WE  # noqa: E402

query = sys.argv[1].lower()
out_root = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[1] / "uygulama" / "klipler"
workshop = DEFAULT_WE.parent.parent / "workshop" / "content" / "431960"

hits = []
for d in workshop.iterdir():
    try:
        meta = json.loads((d / "project.json").read_text("utf-8"))
    except Exception:  # noqa: BLE001
        continue
    if query in meta.get("title", "").lower():
        hits.append((meta["title"], d / meta.get("file", "scene.json"), d))
if not hits:
    sys.exit(f"'{query}' adında arka plan bulunamadı")
for title, file, d in hits:
    if file.name == "scene.json" and (d / "scene.pkg").exists():
        file = d / "scene.pkg"
    print("kaydediliyor:", title, "|", file)
    name = "EkranSenkronKayit"
    h = wewindow.open_in_window(DEFAULT_WE / "wallpaper64.exe", file, (1280, 720), name=name)
    if not h:
        print("  pencere açılamadı")
        continue
    wewindow.mute_wallpaper_engine()
    cap = wewindow.WindowCapture(h)
    seq, frames, t0, first = 0, [], time.time(), None
    while time.time() - t0 < 9.5:
        f, seq2 = cap.latest(seq)
        if f is not None:
            seq = seq2
            data, w, hh = f
            img = Image.frombuffer("RGBA", (w, hh), data, "raw", "BGRA", 0, 1).convert("RGB")
            if time.time() - t0 >= 3.0:  # açılış/kararma kısmını atla
                first = first or img
                s = min(LCD_SIZE[0] / img.width, LCD_SIZE[1] / img.height)
                c = img.resize((round(img.width * s), round(img.height * s)), Image.BILINEAR, reducing_gap=2.0)
                frames.append((time.time(), _jpeg(c, 90)))
        time.sleep(0.01)
    cap.stop()
    wewindow.close_window(name)
    if len(frames) < 5:
        print("  yeterli kare gelmedi")
        continue
    fps = (len(frames) - 1) / (frames[-1][0] - frames[0][0])
    clip = clips.save(out_root, [b for _t, b in frames], title, round(fps), fit.edge_color(first),
                      panel.accent_from(first), str(file), auto=False)
    print(f"  kaydedildi: {clip.name} ({clip.frame_count} kare, {fps:.0f} fps)")
