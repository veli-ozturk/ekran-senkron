"""Klipler penceresini test klasörüyle açar, ekran görüntüsünü alır, kapatır."""
import ctypes
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ctypes.windll.shcore.SetProcessDpiAwareness(2)
from PIL import ImageGrab  # noqa: E402

from ekransenkron import clips, picker  # noqa: E402

root = Path(sys.argv[1])
state = {"pinned": ""}
p = picker.ClipPicker(root, lambda: state["pinned"], lambda n: state.update(pinned=n),
                      lambda: state.update(pinned=""), lambda: None)
first = clips.list_clips(root)[0].name


def shoot():
    time.sleep(1.5)
    p.tk.after(0, lambda: p._select(first))
    time.sleep(1.0)
    p.tk.after(0, p._pin)
    time.sleep(1.0)
    p.tk.update()
    x, y = p.tk.winfo_rootx(), p.tk.winfo_rooty()
    w, h = p.tk.winfo_width(), p.tk.winfo_height()
    ImageGrab.grab((x, y, x + w, y + h), all_screens=True).save(sys.argv[2])
    print("sabit:", state["pinned"] == first)
    p.tk.after(0, p.tk.destroy)


threading.Thread(target=shoot, daemon=True).start()
p.run()
