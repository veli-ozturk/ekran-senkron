"""Kaydedilmiş klipleri hareketli önizlemelerle gösteren seçim penceresi (tkinter)."""
from __future__ import annotations

import ctypes
import io
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable

from PIL import Image, ImageTk

from . import clips

THUMB = (240, 135)
COLS = 4
BG, CARD, SEL, FG, DIM = "#141418", "#1f1f26", "#c8323c", "#f0f0f0", "#9a9aa6"

_open_lock = threading.Lock()
_window: "ClipPicker | None" = None


class ClipPicker:
    def __init__(self, root_dir: Path, pinned: Callable[[], str], on_pin: Callable[[str], None],
                 on_unpin: Callable[[], None], on_save_now: Callable[[], object]):
        self.root_dir, self.pinned = root_dir, pinned
        self.on_pin, self.on_unpin, self.on_save_now = on_pin, on_unpin, on_save_now
        self.tk = tk.Tk()
        self.tk.title("Ekran Senkron – Klipler")
        self.tk.configure(bg=BG)
        # süreç DPI'ye duyarlı: yazıları ve pencereyi ekran ölçeğine göre büyüt
        try:
            dpi = ctypes.windll.user32.GetDpiForSystem()
        except Exception:  # noqa: BLE001
            dpi = 96
        self.scale = dpi / 96
        self.tk.tk.call("tk", "scaling", dpi / 72)
        global THUMB
        THUMB = (int(240 * self.scale), int(135 * self.scale))
        self.tk.geometry(f"{int(1120 * self.scale)}x{int(760 * self.scale)}")
        self.selected: str | None = pinned() or None
        self.anim: dict[str, tuple[list[ImageTk.PhotoImage], tk.Label]] = {}
        self.cards: dict[str, tk.Frame] = {}
        self.tick = 0

        bar = tk.Frame(self.tk, bg=BG)
        bar.pack(fill="x", padx=14, pady=(12, 4))
        style = {"font": ("Bahnschrift", 11), "bg": CARD, "fg": FG, "activebackground": SEL, "activeforeground": FG,
                 "relief": "flat", "padx": 12, "pady": 6, "bd": 0}
        tk.Button(bar, text="LCD'de sürekli oynat", command=self._pin,
                  **{**style, "bg": SEL}).pack(side="left", padx=(0, 6))
        tk.Button(bar, text="Canlıya dön", command=self._unpin, **style).pack(side="left", padx=6)
        tk.Button(bar, text="Şu anki 6 sn'yi kaydet", command=self._save_now, **style).pack(side="left", padx=6)
        tk.Button(bar, text="Sil", command=self._delete, **style).pack(side="right")
        self.info = tk.Label(self.tk, text="", bg=BG, fg=DIM, font=("Bahnschrift", 11), anchor="w")
        self.info.pack(fill="x", padx=16, pady=(2, 0))

        outer = tk.Frame(self.tk, bg=BG)
        outer.pack(fill="both", expand=True, padx=8, pady=8)
        self.canvas = tk.Canvas(outer, bg=BG, highlightthickness=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=self.canvas.yview)
        self.grid = tk.Frame(self.canvas, bg=BG)
        self.grid.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.grid, anchor="nw")
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120), "units"))

        self.reload()
        self._animate()

    # -- liste ---------------------------------------------------------------------
    def reload(self):
        for w in self.grid.winfo_children():
            w.destroy()
        self.anim.clear()
        self.cards.clear()
        items = clips.list_clips(self.root_dir)
        if not items:
            tk.Label(self.grid, text="Henüz kayıtlı klip yok.\nOyunda döngüye geçildiğinde ya da "
                     "\"Şu anki 6 sn'yi kaydet\" ile klip oluşur.", bg=BG, fg=DIM,
                     font=("Bahnschrift", 13), justify="left").grid(padx=20, pady=20)
        for i, c in enumerate(items):
            self._card(c, i // COLS, i % COLS)
        self._refresh_info()

    def _card(self, c: clips.Clip, r: int, col: int):
        f = tk.Frame(self.grid, bg=CARD, padx=6, pady=6, highlightthickness=3, highlightbackground=CARD)
        f.grid(row=r, column=col, padx=6, pady=6, sticky="n")
        # listede durağan küçük resim; hareketli önizleme yalnız seçilen/üzerine gelinen klipte
        try:
            im = Image.open(c.path / "thumb.jpg").convert("RGB")
            im.thumbnail(THUMB)
            imgs = [ImageTk.PhotoImage(im, master=self.tk)]
        except Exception:  # noqa: BLE001
            imgs = []
        lbl = tk.Label(f, bg=CARD, width=THUMB[0], height=THUMB[1])
        if imgs:
            lbl.configure(image=imgs[0])
        lbl.pack()
        lbl.bind("<Enter>", lambda _e, cl=c: self._load_anim(cl))
        when = time.strftime("%d.%m.%Y %H:%M", time.localtime(c.created))
        tag = "otomatik" if c.auto else "elle"
        tk.Label(f, text=c.title[:30], bg=CARD, fg=FG, font=("Bahnschrift", 11, "bold"), anchor="w").pack(fill="x")
        tk.Label(f, text=f"{when} · {c.frame_count / max(1, c.fps):.0f} sn · {tag}", bg=CARD, fg=DIM,
                 font=("Bahnschrift", 9), anchor="w").pack(fill="x")
        for w in (f, lbl, *f.winfo_children()):
            w.bind("<Button-1>", lambda _e, n=c.name: self._select(n))
            w.bind("<Double-Button-1>", lambda _e, n=c.name: (self._select(n), self._pin()))
        self.anim[c.name] = (imgs, lbl)
        self.cards[c.name] = f
        self._paint(c.name)

    def _paint(self, name: str):
        f = self.cards.get(name)
        if not f:
            return
        color = SEL if name == self.selected else ("#d9a441" if name == self.pinned() else CARD)
        f.configure(highlightbackground=color)

    def _load_anim(self, c: clips.Clip):
        """Klibin seyreltilmiş karelerini önizleme için yükler (bir kez)."""
        imgs, lbl = self.anim.get(c.name, ([], None))
        if lbl is None or len(imgs) > 1:
            return
        try:
            raw = clips.frames(c)
            frames = []
            for fr in raw[::max(1, len(raw) // 30)]:
                im = Image.open(io.BytesIO(fr)).convert("RGB")
                im.draft("RGB", (THUMB[0] * 2, THUMB[1] * 2))
                im.thumbnail(THUMB)
                frames.append(ImageTk.PhotoImage(im, master=self.tk))
            if frames:
                self.anim[c.name] = (frames, lbl)
        except Exception:  # noqa: BLE001
            pass

    def _select(self, name: str):
        old, self.selected = self.selected, name
        c = clips.get(self.root_dir, name)
        if c:
            self._load_anim(c)
        for n in (old, name):
            if n:
                self._paint(n)
        self._refresh_info()

    def _refresh_info(self):
        p = self.pinned()
        pc = clips.get(self.root_dir, p) if p else None
        self.info.configure(text=f"LCD şu an: {'klip — ' + pc.title if pc else 'canlı arka plan'}"
                                 f"   ·   {len(self.cards)} klip")
        for n in self.cards:
            self._paint(n)

    def _animate(self):
        self.tick += 1
        for imgs, lbl in self.anim.values():
            if len(imgs) > 1:
                lbl.configure(image=imgs[self.tick % len(imgs)])
        self.tk.after(200, self._animate)

    # -- eylemler --------------------------------------------------------------------
    def _pin(self):
        if not self.selected:
            messagebox.showinfo("Klipler", "Önce bir klip seçin.", parent=self.tk)
            return
        self.on_pin(self.selected)
        self._refresh_info()

    def _unpin(self):
        self.on_unpin()
        self._refresh_info()

    def _delete(self):
        c = clips.get(self.root_dir, self.selected)
        if not c:
            return
        if not messagebox.askyesno("Klipler", f"\"{c.title}\" klibi silinsin mi?", parent=self.tk):
            return
        if c.name == self.pinned():
            self.on_unpin()
        clips.delete(c)
        self.selected = None
        self.reload()

    def _save_now(self):
        c = self.on_save_now()
        if c is None:
            messagebox.showinfo("Klipler", "Kaydedilecek görüntü yok (LCD canlı oynarken deneyin).", parent=self.tk)
            return
        self.selected = c.name
        self.reload()

    def run(self):
        self.tk.mainloop()


def open_picker(**kwargs):
    """Pencereyi ayrı bir iş parçacığında açar; zaten açıksa öne getirir."""
    global _window

    def _run():
        global _window
        try:
            _window = ClipPicker(**kwargs)
            _window.run()
        finally:
            _window = None
            _open_lock.release()

    if not _open_lock.acquire(blocking=False):
        if _window is not None:
            try:
                _window.tk.after(0, lambda: (_window.tk.deiconify(), _window.tk.lift(), _window.tk.focus_force()))
            except Exception:  # noqa: BLE001
                pass
        return
    threading.Thread(target=_run, name="klipler", daemon=True).start()
