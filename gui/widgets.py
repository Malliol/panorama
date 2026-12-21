"""Элементы управления и лента с загрузкой только видимых обложек."""

import io
import tkinter as tk
from tkinter.font import Font

from PIL import Image, ImageDraw, ImageOps, ImageTk

from src.network import fetch

BLUE = "#146de2"
INK = "#122c4d"
MUTED = "#57708c"
SKY = "#e6f1ff"
BG = "#f3f7fc"
WHITE = "#ffffff"
FONT = "Segoe UI"


def rounded(canvas, x, y, right, bottom, r, **options):
    points = [
        x + r,
        y,
        right - r,
        y,
        right,
        y,
        right,
        y + r,
        right,
        bottom - r,
        right,
        bottom,
        right - r,
        bottom,
        x + r,
        bottom,
        x,
        bottom,
        x,
        bottom - r,
        x,
        y + r,
        x,
        y,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=16, **options)


class Action(tk.Canvas):
    def __init__(self, parent, text, action, primary=False, nav=False):
        self.font = Font(family=FONT, size=11 if nav else 10, weight="bold")
        super().__init__(
            parent,
            width=self.font.measure(text) + 32,
            height=43 if nav else 38,
            bg=parent["bg"],
            highlightthickness=0,
            cursor="hand2",
            takefocus=True,
        )
        self.text, self.primary, self.nav = text, primary, nav
        self.hover = False
        for event in ("<Enter>", "<Leave>", "<FocusIn>", "<FocusOut>", "<Configure>"):
            self.bind(event, self.paint)
        for event in ("<Button-1>", "<Return>", "<space>"):
            self.bind(event, lambda e: action())

    def paint(self, event=None):
        if event and event.type == tk.EventType.Enter:
            self.hover = True
        if event and event.type == tk.EventType.Leave:
            self.hover = False
        self.delete("all")
        hot = self.hover or self.focus_get() == self
        fill = (
            ("#1056bd" if hot else BLUE)
            if self.primary
            else ("#d5e8ff" if hot else WHITE if self.nav else SKY)
        )
        color = WHITE if self.primary else INK if self.nav else "#125cb6"
        w, h = self.winfo_width(), self.winfo_height()
        rounded(self, 0, 0, w, h, 11, fill=fill)
        self.create_text(
            15 if self.nav else w / 2,
            h / 2,
            text=self.text,
            font=self.font,
            fill=color,
            anchor="w" if self.nav else "center",
        )


def cover(url):
    with Image.open(io.BytesIO(fetch(url, True))) as image:
        if image.width * image.height > 24000000:
            raise ValueError("Размер")
        image.draft("RGB", (320, 200))
        tile = ImageOps.fit(
            image.convert("RGB"), (76, 64), method=Image.Resampling.LANCZOS
        )
        mask = Image.new("L", tile.size)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, 75, 63), radius=10, fill=255)
        tile.putalpha(mask)
        return tile


class NewsList(tk.Canvas):
    step = 120

    def __init__(self, parent, app):
        super().__init__(
            parent,
            bg=BG,
            highlightthickness=0,
            takefocus=True,
            cursor="hand2",
            yscrollincrement=20,
        )
        self.app = app
        self.images = {}
        self.pending = set()
        self.rows = []
        self.index = 0
        self.hover = -1
        self.head = Font(family=FONT, size=11, weight="bold")
        self.bind("<Configure>", lambda e: self.paint())
        self.bind("<Button-1>", self.select_row)
        self.bind("<Motion>", self.motion)
        self.bind("<Leave>", lambda e: self.motion(None))
        self.bind("<MouseWheel>", self.wheel)
        self.bind("<Up>", lambda e: self.move_by(-1))
        self.bind("<Down>", lambda e: self.move_by(1))

    def wheel(self, e):
        self.yview_scroll(-int(e.delta / 120) * 3, "units")
        self.motion(e)
        self.paint()

    def move_by(self, step):
        self.index = max(0, min(self.index + step, len(self.rows) - 1))
        y = self.index * self.step
        if y < self.canvasy(0) or y + self.step > self.canvasy(self.winfo_height()):
            self.yview_moveto(self.index / max(1, len(self.rows)))
        self.paint()
        if step:
            self.app.open_selected()

    def motion(self, event):
        index = int(self.canvasy(event.y) // self.step) if event else -1
        if index != self.hover:
            self.hover = index
            self.paint()

    def select_row(self, event):
        self.focus_set()
        i = int(self.canvasy(event.y) // self.step)
        if 0 <= i < len(self.rows):
            self.index = i
            self.paint()
            self.app.open_selected()

    def selection(self):
        return (str(self.index),) if self.rows else ()

    def update_rows(self, rows):
        previous = self.rows[self.index].key if self.rows else None
        self.rows = rows
        self.index = next((i for i, a in enumerate(rows) if a.key == previous), 0)
        self.configure(scrollregion=(0, 0, 1, len(rows) * self.step))
        if not rows or rows[self.index].key != previous:
            self.yview_moveto(0)
        self.paint()

    def load(self, url):
        if url in self.pending or len(self.pending) >= 3:
            return
        self.pending.add(url)

        def done(pic):
            self.pending.discard(url)
            self.images[url] = (
                None if isinstance(pic, Exception) else ImageTk.PhotoImage(pic)
            )
            if len(self.images) > 80:
                self.images.pop(next(iter(self.images)))
            self.paint()

        self.app.task(lambda: cover(url), done)

    def paint(self):
        self.delete("all")
        w = self.winfo_width() - 8
        if w < 200:
            return
        if not self.rows:
            self.create_text(
                w / 2,
                80,
                text="Загружаем ленту…" if self.app.busy else "Нет публикаций",
                fill=MUTED,
                font=(FONT, 15),
            )
            return
        start = max(0, int(self.canvasy(0) // self.step))
        for i in range(
            start, min(len(self.rows), start + self.winfo_height() // self.step + 2)
        ):
            a = self.rows[i]
            y = i * self.step + 2
            active = i == self.index
            rounded(
                self,
                2,
                y,
                w,
                y + 107,
                16,
                fill="#fafdff" if active else "#eaf3ff" if self.hover == i else WHITE,
                outline=BLUE if active else "#dfe9f3",
                width=2 if active else 1,
            )
            accent = "#0869ca" if a.source == "РИА Новости" else "#007d85"
            x = 15
            if a.image:
                if a.image not in self.images:
                    self.load(a.image)
                if self.images.get(a.image):
                    self.create_image(
                        w - 91, y + 35, anchor="nw", image=self.images[a.image]
                    )
            self.create_oval(x, y + 20, x + 8, y + 28, fill=accent, outline="")
            name = self.create_text(
                x + 16,
                y + 24,
                text=a.source,
                fill=accent,
                font=(FONT, 10, "bold"),
                anchor="w",
            )
            right = self.bbox(name)[2]
            self.create_text(
                right + 12,
                y + 24,
                text=a.day[:5] + "  ·  " + a.published.strftime("%H:%M"),
                font=(FONT, 10),
                fill=MUTED,
                anchor="w",
            )
            category = a.category[:23] + ("…" if len(a.category) > 23 else "")
            self.create_text(
                w - 22,
                y + 24,
                text=("★ " if a.key in self.app.lib.notes else "")
                + (
                    (category if len(category) <= 12 else category[:11] + "…")
                    if w > 390
                    else ""
                ),
                fill=BLUE,
                font=(FONT, 10, "bold"),
                anchor="e",
            )
            title = a.title
            available = w - x - (100 if self.images.get(a.image) else 15)
            for line in range(3):
                n = len(title)
                if self.head.measure(title) > available:
                    lo, hi = 1, n
                    while lo + 1 < hi:
                        mid = (lo + hi) // 2
                        if self.head.measure(title[:mid] + "…") <= available:
                            lo = mid
                        else:
                            hi = mid
                    n = title.rfind(" ", 0, lo)
                    if n < 1:
                        n = lo
                self.create_text(
                    x,
                    y + 48 + line * 21,
                    text=title[:n] + ("…" if line == 2 and n < len(title) else ""),
                    anchor="w",
                    fill=INK,
                    font=self.head,
                )
                title = title[n:].strip()
                if not title:
                    break
