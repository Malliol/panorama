"""Контроллер приложения и три окна tkinter."""

import io
import queue
import re
import threading
import tkinter as tk
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from xml.etree.ElementTree import ParseError

from PIL import Image, ImageTk

from src.archive import earlier
from src.model import Library, Note, interest
from src.network import FEEDS, fetch, parse_feed, read_page

from .widgets import BG, BLUE, FONT, INK, MUTED, WHITE, Action, NewsList

button = Action
BASE = Path(__file__).resolve().parents[1]


def frame(parent, bg=WHITE, **kwargs):
    return tk.Frame(parent, bg=bg, **kwargs)


def label(parent, text, size=11, color=INK, bold=False, **kw):
    return tk.Label(
        parent,
        text=text,
        fg=color,
        bg=parent["bg"],
        font=(FONT, size, "bold" if bold else "normal"),
        anchor="w",
        **kw,
    )


def table(parent, columns):
    bar = ttk.Scrollbar(parent)
    bar.pack(side="right", fill="y")
    tree = ttk.Treeview(
        parent, columns=list(columns), show="headings", yscrollcommand=bar.set
    )
    for k, w in columns.items():
        tree.heading(k, text=k, anchor="w")
        tree.column(k, width=w, minwidth=56, stretch=w >= 200, anchor="w")
    tree.tag_configure("odd", background="#f6faff")
    tree.pack(fill="both", expand=True)
    bar.config(command=tree.yview)
    return tree


class App:
    def __init__(self, root, path, demo=False):
        self.root = root
        self.path = path
        self.demo = demo
        self.lib = Library.load(BASE / "data/demo.json" if demo else path)
        self.messages = queue.Queue()
        self.mode = "feed"
        self.reader = None
        self.saved = None
        self.loading = False
        self.period = tk.StringVar(value="Всё время")
        self.periods = {"Всё время": 0, "День": 1, "Неделя": 7, "Месяц": 30, "Год": 365}
        self.busy = False
        root.title("Панорама  •  Моя лента")
        root.geometry(
            f"{min(1520, root.winfo_screenwidth() - 40)}x{min(910, root.winfo_screenheight() - 95)}"
        )
        root.minsize(980, 600)
        root.config(bg=BG)
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Treeview",
            rowheight=48,
            font=(FONT, 11),
            foreground=INK,
            background=WHITE,
            fieldbackground=WHITE,
            borderwidth=0,
        )
        style.configure(
            "Treeview.Heading",
            background="#e7f1ff",
            foreground=INK,
            font=(FONT, 10, "bold"),
            padding=9,
            relief="flat",
        )
        style.map(
            "Treeview",
            background=[("selected", "#cfeaff")],
            foreground=[("selected", INK)],
        )
        style.configure(
            "TEntry",
            padding=9,
            bordercolor="#d9e6f4",
            lightcolor=WHITE,
            darkcolor=WHITE,
            fieldbackground=WHITE,
        )
        style.configure(
            "TCombobox",
            padding=9,
            bordercolor="#d9e6f4",
            lightcolor=WHITE,
            darkcolor=WHITE,
            fieldbackground=WHITE,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", WHITE)],
            foreground=[("readonly", INK)],
        )
        style.configure(
            "Vertical.TScrollbar",
            background="#c9dbef",
            troughcolor=BG,
            borderwidth=0,
            arrowsize=12,
            arrowcolor=MUTED,
        )
        header = frame(root)
        header.pack(fill="x")
        self.menu_on = self.feed_on = True
        self.workspace = frame(root, BG)
        self.workspace.pack(fill="both", expand=True, pady=(1, 0))
        self.workspace.rowconfigure(0, weight=1)
        self.workspace.columnconfigure(2, weight=1)
        self.right = frame(self.workspace)
        self.right.grid(row=0, column=2, sticky="nsew")
        self.empty = label(self.right, "Выберите публикацию в ленте", 14, MUTED)
        self.empty.place(relx=0.5, rely=0.5, anchor="center")
        self.menu_btn = button(header, "☰  Меню", lambda: self.toggle("menu"))
        self.menu_btn.pack(side="left", padx=(14, 4))
        self.logo = ImageTk.PhotoImage(
            Image.open(BASE / "gui/logo.png").resize(
                (168, 48), Image.Resampling.LANCZOS
            )
        )
        tk.Label(header, image=self.logo, bg=WHITE).pack(side="left", padx=14, pady=10)
        self.query = tk.StringVar()
        self.feed_btn = button(header, "Лента", lambda: self.toggle("feed"))
        self.feed_btn.pack(side="left", padx=4)
        self.focus_btn = button(header, "Читать  ⛶", lambda: self.toggle("both"))
        self.focus_btn.pack(side="right", padx=(0, 12))
        search = ttk.Entry(header, width=5, textvariable=self.query, font=(FONT, 11))
        search.pack(side="left", fill="x", expand=True, padx=14)
        search.bind("<Return>", lambda e: self.draw())
        button(header, "Найти", self.draw, True).pack(side="left")
        button(header, "Сбросить", self.reset).pack(side="left", padx=12)
        button(header, "Обновить  ↻", self.refresh, True).pack(side="right", padx=20)
        self.side = frame(self.workspace, width=183)
        self.side.grid(row=0, column=0, sticky="ns")
        self.side.pack_propagate(False)
        self.navs = {}
        for caption, items in [
            (
                "БИБЛИОТЕКА",
                [
                    ("Моя лента", self.reset),
                    ("Закладки", self.bookmarks),
                    ("История", lambda: self.navigate("history")),
                ],
            ),
            (
                "ИСТОЧНИКИ",
                [
                    (name, lambda name=name: self.navigate("feed", name))
                    for name in FEEDS
                ],
            ),
        ]:
            label(self.side, caption, 9, MUTED, True).pack(
                anchor="w", padx=29, pady=(28, 9)
            )
            for name, action in items:
                b = button(self.side, name, action, nav=True)
                b.pack(fill="x", padx=14, pady=2)
                self.navs[name] = b
        label(
            self.side,
            "Учебный режим" if demo else "F11   Режим чтения\nEsc   Вернуться",
            10,
            MUTED,
            justify="left",
        ).pack(side="bottom", pady=24, anchor="w", padx=28)
        self.middle = frame(self.workspace, BG, width=400)
        self.middle.grid(row=0, column=1, sticky="ns")
        self.middle.pack_propagate(False)
        self.workspace.bind("<Configure>", lambda e: self.resize(e.width))
        main = frame(self.middle, BG)
        main.pack(fill="both", expand=True, padx=(12, 3), pady=12)
        top = frame(main, BG)
        top.pack(fill="x")
        self.tabular = False
        self.switch = button(top, "Таблица", self.toggle_view)
        self.switch.pack(side="right", padx=(10, 4))
        self.count = label(top, "", 11, MUTED)
        self.count.pack(side="right", padx=10)
        self.heading = label(top, "Моя лента", 17, INK, True)
        self.heading.pack(anchor="w")
        row = frame(main, BG)
        row.pack(fill="x", pady=12)
        self.source = tk.StringVar(value="Все источники")
        sources = ttk.Combobox(
            row,
            textvariable=self.source,
            values=["Все источники", *FEEDS],
            state="readonly",
            width=13,
        )
        sources.pack(side="left")
        sources.bind("<<ComboboxSelected>>", lambda e: self.draw())
        label(row, "Дата", 9, MUTED).pack(side="left", padx=4)
        self.date = tk.StringVar()
        day = ttk.Entry(
            row,
            textvariable=self.date,
            width=11,
            validate="key",
            validatecommand=(
                root.register(lambda s: bool(re.fullmatch(r"[0-9.]{0,10}", s))),
                "%P",
            ),
        )
        day.pack(side="left")
        day.bind("<Return>", lambda e: self.apply_date())
        button(row, "→", self.apply_date).pack(side="left", padx=3)

        strip = frame(main, BG)
        strip.pack(fill="x", pady=(0, 8))
        periods = ttk.Combobox(
            strip,
            textvariable=self.period,
            values=list(self.periods),
            width=12,
            state="readonly",
        )
        periods.pack(side="left")
        periods.bind("<<ComboboxSelected>>", self.change_period)
        button(strip, "Загрузить ещё", self.more).pack(side="right", padx=10)
        self.status = label(main, "", 9, MUTED, wraplength=310, justify="left")
        self.status.pack(side="bottom", fill="x", pady=(5, 0))
        self.gridbox = frame(main)
        self.grid = table(
            self.gridbox,
            {"Дата": 105, "Источник": 120, "Заголовок": 435, "Категория": 148},
        )
        self.grid.bind("<Double-1>", lambda e: self.open_selected())
        self.grid.bind("<Return>", lambda e: self.open_selected())
        box = self.cardbox = frame(main, BG)
        box.pack(fill="both", expand=True)
        self.tree = NewsList(box, self)

        def scroll(*args):
            self.tree.yview(*args)
            self.bottom()
            self.tree.paint()

        bar = ttk.Scrollbar(box, command=scroll)
        bar.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.pack(fill="both", expand=True)
        root.bind("<F11>", lambda e: self.toggle("both"))
        root.bind("<Escape>", lambda e: self.restore())
        self.grid.bind(
            "<ButtonRelease-1>",
            lambda e: self.open_selected() if self.grid.identify_row(e.y) else None,
        )
        self.tree.bind(
            "<MouseWheel>", lambda e: self.bottom() if e.delta < 0 else None, add="+"
        )
        self.tree.bind("<Return>", lambda e: self.open_selected())
        root.bind("<Control-f>", lambda e: search.focus_set())
        root.bind("<F5>", lambda e: self.refresh())
        self.draw()
        self.poll()
        if not demo:
            self.periodic()

    def apply_date(self):
        self.period.set("Всё время")
        self.draw()
        if self.date.get() and not self.demo and self.mode == "feed":
            try:
                if not self.lib.select(
                    self.source.get() if self.source.get() in FEEDS else "",
                    date=self.date.get(),
                ):
                    self.more()
            except ValueError:
                return

    def periodic(self):
        self.refresh()
        self.root.after(300000, self.periodic)

    def bottom(self):
        if self.tree.yview()[1] >= 0.998 and self.mode == "feed" and not self.demo:
            self.more()

    def change_period(self, event):
        self.date.set("")
        self.draw()

    def more(self):
        if self.loading:
            return
        if self.demo or self.mode != "feed":
            self.status.config(text="Архив доступен в обычной ленте.")
            return
        try:
            day = (
                datetime.strptime(self.date.get(), "%d.%m.%Y")
                if self.date.get()
                else None
            )
        except ValueError:
            self.status.config(text="Используйте формат ДД.ММ.ГГГГ")
            return
        self.loading = True
        self.status.config(text="Загружаем архив…")
        selected = self.source.get()
        jobs = []
        for name in FEEDS:
            if selected in FEEDS and name != selected:
                continue
            key = name + (":" + day.date().isoformat() if day else "")
            records = self.lib.select(name, date=self.date.get())
            before = (
                (day + timedelta(days=1, seconds=-1)).astimezone()
                if day
                else min(
                    (a.published for a in records[:90]),
                    default=datetime.now().astimezone(),
                )
            )
            jobs.append(
                (
                    name,
                    key,
                    before,
                    self.lib.cursors.get(
                        key, "2" if not day and name == "Хабр" else ""
                    ),
                )
            )

        def load():
            results = []
            for name, key, before, cursor in jobs:
                try:
                    rows, next_cursor = earlier(name, before, cursor)
                    if not day and name == "Хабр" and cursor == "2":
                        extra, next_cursor = earlier(name, before, next_cursor)
                        rows += extra
                    results.append((key, rows, next_cursor))
                except (ValueError, OSError, ParseError):
                    results.append((key, [], cursor))
            return results

        def done(result):
            self.loading = False
            count = len(self.lib.articles)
            errors = []
            for key, rows, cursor in result:
                if not rows:
                    errors.append(key.split(":")[0])
                else:
                    self.lib.cursors[key] = cursor
                    self.lib.merge(a for a in rows if a.key not in self.lib.articles)
            self.persist()
            self.draw()
            diff = len(self.lib.articles) - count
            self.status.config(
                text=f"Архив  +{diff}   "
                + (
                    "Недоступно: " + ", ".join(errors)
                    if errors
                    else "Прокрутите вниз для продолжения"
                )
            )

        self.task(load, done)

    def resize(self, width):
        self.middle.config(
            width=max(346, min(480, int(width * 0.30)))
            if not self.tabular
            else max(640, width - (183 if self.menu_on else 0))
        )

    def restore(self):
        if self.saved and self.saved.winfo_exists():
            self.saved.destroy()
        if self.tabular:
            self.toggle_view()
        self.menu_on = self.feed_on = True
        self.layout()

    def toggle(self, what):
        if self.saved and self.saved.winfo_exists():
            self.saved.destroy()
        if self.tabular and what != "menu":
            self.toggle_view()
        if what == "both":
            self.menu_on = self.feed_on = not (self.menu_on or self.feed_on)
        elif what == "menu":
            self.menu_on = not self.menu_on
        else:
            self.feed_on = not self.feed_on
        self.layout()

    def layout(self):
        self.resize(self.workspace.winfo_width())
        for widget, visible in [
            (self.side, self.menu_on),
            (self.middle, self.feed_on),
            (self.right, not self.tabular),
        ]:
            if visible:
                widget.grid()
            else:
                widget.grid_remove()
        self.focus_btn.text = (
            "Вернуть" if not self.menu_on and not self.feed_on else "Читать  ⛶"
        )
        for b, active in [
            (self.menu_btn, self.menu_on),
            (self.feed_btn, self.feed_on),
            (self.focus_btn, not self.menu_on and not self.feed_on),
        ]:
            b.primary = active
            b.paint()

    def toggle_view(self):
        old = self.grid if self.tabular else self.tree
        row = old.selection()
        self.tabular = not self.tabular
        self.layout()
        self.switch.text = "Карточки" if self.tabular else "Таблица"
        self.switch.paint()
        if self.tabular:
            self.cardbox.pack_forget()
            self.gridbox.pack(fill="both", expand=True)
            if row:
                self.grid.selection_set(row[0])
                self.grid.focus(row[0])
                self.grid.see(row[0])
            self.grid.focus_set()
        else:
            self.gridbox.pack_forget()
            self.cardbox.pack(fill="both", expand=True)
            if row:
                self.tree.index = int(row[0])
                self.tree.move_by(0)
            self.tree.focus_set()

    def persist(self):
        if not self.demo:
            try:
                self.lib.save(self.path)
            except OSError as exc:
                messagebox.showerror("Сохранение", str(exc))

    def task(self, work, done):
        def run():
            try:
                value = work()
            except (
                OSError,
                ValueError,
                ParseError,
                Image.DecompressionBombError,
            ) as error:
                value = error
            self.messages.put((done, value))

        threading.Thread(target=run, daemon=True).start()

    def poll(self):
        self.root.after(70, self.poll)
        while not self.messages.empty():
            fn, value = self.messages.get_nowait()
            fn(value)

    def refresh(self):
        if self.busy:
            return
        if self.demo:
            self.status.config(
                text="Учебные примеры. Для загрузки RSS запустите без --demo."
            )
            return
        self.busy = True
        self.tree.paint()
        self.status.config(text="Обновляем источники…")

        def load():
            result = []
            failures = []
            for name, url in FEEDS.items():
                try:
                    result.extend(parse_feed(fetch(url), name))
                except (OSError, ValueError, ParseError):
                    failures.append(name)
            return result, failures

        def done(value):
            self.busy = False
            rows, failed = value
            self.lib.merge(rows)
            self.persist()
            self.draw()
            self.status.config(
                text=f"RSS {datetime.now():%H:%M}   ·   каждые 5 мин"
                + (
                    "   •   Недоступны: " + ", ".join(failed)
                    if failed
                    else "   •   Лента обновлена"
                )
            )

        self.task(load, done)

    def reset(self):
        self.navigate("feed")

    def navigate(self, mode, source="Все источники"):
        self.restore()
        self.period.set("Всё время")
        self.mode = mode
        self.source.set(source)
        self.date.set("")
        self.query.set("")
        self.draw()

    def draw(self):
        source = self.source.get()
        try:
            span = self.periods[self.period.get()]
            since = (
                datetime.now().date() - timedelta(days=span - 1)
                if span and not self.date.get()
                else None
            )
            rows = self.lib.select(
                "" if source == "Все источники" else source,
                self.query.get().strip(),
                self.date.get(),
                self.mode,
                since,
            )
        except ValueError:
            self.status.config(text="Проверьте дату. Пример — 25.12.2026")
            return
        self.rows = rows
        self.heading.config(
            text="История чтения" if self.mode == "history" else "Моя лента"
        )
        active = (
            "История"
            if self.mode == "history"
            else source
            if source in FEEDS
            else "Моя лента"
        )
        for name, b in self.navs.items():
            b.primary = name == active
            b.text = name + (
                "    " + str(len(self.lib.notes)) if name == "Закладки" else ""
            )
            b.paint()
        previous = (
            self.tree.rows[int(self.tree.canvasy(0) // self.tree.step)].key
            if self.tree.rows
            and 0 <= self.tree.canvasy(0) // self.tree.step < len(self.tree.rows)
            else None
        )
        self.tree.update_rows(rows)
        if previous and self.loading is False and rows:
            pos = next((i for i, a in enumerate(rows) if a.key == previous), None)
            if pos is not None and self.tree.canvasy(0) > 0:
                self.tree.yview_moveto(pos / len(rows))
                self.tree.paint()
        self.grid.delete(*self.grid.get_children())
        for i, a in enumerate(rows):
            self.grid.insert(
                "",
                "end",
                iid=str(i),
                values=(a.day, a.source, a.title, a.category),
                tags=("odd" if i % 2 else "",),
            )
        if rows:
            self.grid.selection_set(str(self.tree.index))
        self.count.config(text=str(len(rows)))
        if (
            rows
            and not self.tabular
            and not (self.saved and self.saved.winfo_exists())
            and (
                not self.reader
                or not self.reader.winfo_exists()
                or self.reader.a.key != rows[self.tree.index].key
                or self.reader.query != self.query.get().strip()
            )
        ):
            self.open(rows[self.tree.index], rows, False)
        elif not rows and self.reader and self.reader.winfo_exists():
            self.reader.destroy()
        if rows and self.reader and self.reader.winfo_exists():
            self.reader.rows = rows
            self.reader.book_btn.text = (
                "★ Сохранено" if self.reader.a.key in self.lib.notes else "☆ Закладка"
            )
            self.reader.book_btn.paint()
        self.status.config(
            text="↑ ↓   Выбор статьи      •      Дата: ДД.ММ.ГГГГ"
            if rows
            else "Нет публикаций. Сбросьте фильтры или обновите ленту."
        )

    def with_selected(self, fn):
        view = self.grid if self.tabular else self.tree
        if view.selection():
            fn(self.rows[int(view.selection()[0])])

    def open_selected(self):
        self.with_selected(lambda a: self.open(a, self.rows))

    def open(self, a, rows, manual=True):
        if self.tabular:
            self.toggle_view()
        if self.saved and self.saved.winfo_exists():
            self.saved.destroy()
        if self.reader and self.reader.winfo_exists():
            self.reader.destroy()
        if manual:
            self.lib.seen(a.key)
            self.persist()
        if a in self.rows or any(row.key == a.key for row in self.rows):
            idx = next(i for i, row in enumerate(self.rows) if row.key == a.key)
            self.tree.index = idx
            self.grid.selection_set(str(idx))
            self.tree.move_by(0)
        self.reader = Reader(self, self.lib.articles[a.key], rows)
        self.reader.pack(fill="both", expand=True)

    def book(self, a):
        self.lib.notes.setdefault(a.key, Note())
        self.persist()
        self.draw()
        self.bookmarks(a.key)

    def bookmarks(self, key=None):
        if self.saved and self.saved.winfo_exists():
            self.saved.lift()
            self.saved.refresh(key)
        else:
            self.saved = Bookmarks(self, key)
            self.saved.place(x=0, y=0, relwidth=1, relheight=1)
            self.saved.lift()


class Window(tk.Frame):
    def __init__(self, app, title):
        super().__init__(
            app.workspace if title else app.right, bg=BG if title else WHITE
        )
        self.app = app
        self.bar = frame(self)
        self.bar.pack(fill="x", padx=8, pady=8)
        if title:
            button(self.bar, "←  Назад", self.destroy).pack(
                side="left", padx=16, pady=8
            )
            label(self.bar, title, 15, INK, True).pack(side="left", padx=8)


class Reader(Window):
    def __init__(self, app, a, rows):
        super().__init__(app, "")
        self.a = a
        self.query = app.query.get().strip()
        self.pics = {}
        self.originals = {}
        self.resize_job = None
        self.rows = rows
        self.copy_btn = button(self.bar, "Ссылка", self.copy)
        self.copy_btn.pack(side="left", padx=2)
        button(self.bar, "Оригинал", lambda: webbrowser.open(a.key)).pack(
            side="left", padx=2
        )
        button(self.bar, "→", lambda: self.step(1)).pack(side="right", padx=2)
        button(self.bar, "←", lambda: self.step(-1)).pack(side="right", padx=2)
        self.book_btn = button(
            self.bar,
            "★ Сохранено" if a.key in app.lib.notes else "☆ Закладка",
            lambda: app.book(self.a),
            True,
        )
        self.book_btn.pack(side="right", padx=2)
        box = frame(self)
        box.pack(fill="both", expand=True)
        scroll = ttk.Scrollbar(box)
        scroll.pack(side="right", fill="y")
        self.text = tk.Text(
            box,
            wrap="word",
            relief="flat",
            font=("Georgia", 13),
            fg=INK,
            padx=58,
            pady=14,
            spacing2=7,
            yscrollcommand=scroll.set,
        )
        self.text.pack(fill="both", expand=True)
        self.text.bind(
            "<Configure>",
            self.adjust,
        )
        scroll.config(command=self.text.yview)
        for tag, size, color in [
            ("title", 20, INK),
            ("source", 11, BLUE),
            ("meta", 10, MUTED),
        ]:
            self.text.tag_config(
                tag,
                font=(FONT, size, "bold" if tag != "meta" else "normal"),
                foreground=color,
                spacing3=12,
            )
        self.text.tag_config("photo", justify="center")
        self.text.tag_config("hit", background="#ffea9b")
        self.paint("" if a.full else "Загрузка полного текста…")
        if not a.full or (
            a.photos is None
            and not app.demo
            and not a.key.startswith("https://example.org/")
        ):
            app.task(lambda: read_page(a, fetch(a.url)), self.loaded)
        else:
            self.photo()

    def copy(self):
        self.clipboard_clear()
        self.clipboard_append(self.a.key)
        self.copy_btn.text = "Готово"
        self.copy_btn.paint()
        self.after(1400, self.reset_copy)

    def reset_copy(self):
        self.copy_btn.text = "Ссылка"
        self.copy_btn.paint()

    def step(self, delta):
        i = next((i for i, row in enumerate(self.rows) if row.key == self.a.key), 0)
        self.app.open(self.rows[(i + delta) % len(self.rows)], self.rows)

    def adjust(self, event):
        pad = max(20, (event.width - 830) // 2)
        if int(self.text["padx"]) != pad:
            self.text.config(padx=pad)
        if self.resize_job:
            self.after_cancel(self.resize_job)
        self.resize_job = self.after(120, self.redraw_images)

    def redraw_images(self):
        self.resize_job = None
        for index in self.originals:
            self.render(index)

    def render(self, index):
        img = self.originals[index].copy()
        img.thumbnail(
            (max(120, self.text.winfo_width() - 2 * int(self.text["padx"]) - 10), 560),
            Image.Resampling.LANCZOS,
        )
        pic = ImageTk.PhotoImage(img)
        t = self.text
        t.config(state="normal")
        if index in self.pics:
            t.image_configure("photo" + str(index), image=pic)
        else:
            mark = "place" + str(index)
            t.image_create(mark, image=pic, name="photo" + str(index), pady=10)
            t.tag_add("photo", mark, mark + " lineend +1c")
        self.pics[index] = pic
        t.config(state="disabled")

    def loaded(self, value):
        if not self.winfo_exists():
            return
        if isinstance(value, Exception):
            self.paint("Полный текст недоступен. Откройте оригинал.")
            return
        self.a = value
        self.app.lib.merge([value])
        self.app.persist()
        self.paint("")
        self.photo()

    def paint(self, status):
        t = self.text
        a = self.a
        t.config(state="normal")
        t.delete("1.0", "end")
        t.insert("end", a.source.upper() + "     •     " + a.category + "\n", "source")
        t.insert("end", a.title + "\n", "title")
        query = self.app.query.get().strip()
        meta = [
            a.author or "Автор не указан",
            a.day,
            f"{max(1, (len(a.text.split()) + 199) // 200)} мин чтения",
        ]
        if query:
            meta.append(f"Индекс интереса  {interest(a.text, query)}%")
        t.insert("end", "   •   ".join(meta) + "\n", "meta")
        if status:
            t.insert("end", status + "\n", "source")
        self.photos = a.photos or ([(0, a.image)] if a.image else [])
        offset = 0
        for i, (pos, _) in enumerate(self.photos):
            part = a.text[offset:pos].strip()
            if part:
                t.insert("end", part + "\n")
            mark = "place" + str(i)
            t.mark_set(mark, "end-1c")
            t.mark_gravity(mark, "left")
            t.insert("end", "\n")
            offset = pos
        t.insert("end", a.text[offset:].strip())
        if query:
            start = "1.0"
            while pos := t.search(query, start, stopindex="end", nocase=True):
                start = f"{pos}+{len(query)}c"
                t.tag_add("hit", pos, start)
        t.config(state="disabled")

    def photo(self):
        remaining = iter(enumerate(self.photos))

        def load_next():
            if not self.winfo_exists():
                return
            item = next(remaining, None)
            if not item:
                return
            index, (_, url) = item

            def get():
                with Image.open(io.BytesIO(fetch(url, True))) as image:
                    if image.width * image.height > 24000000:
                        raise ValueError("Размер")
                    image.thumbnail((1000, 800))
                    return image.convert("RGB")

            def done(pic):
                if not self.winfo_exists():
                    return
                if not isinstance(pic, Exception):
                    self.originals[index] = pic
                    self.render(index)
                load_next()

            self.app.task(get, done)

        load_next()


class Bookmarks(Window):
    def __init__(self, app, key):
        super().__init__(app, "Закладки и аналитика")
        for fmt in ["JSON", "Markdown"]:
            button(
                self.bar, "Экспорт " + fmt, lambda f=fmt: self.export(f), fmt == "JSON"
            ).pack(side="right", padx=10)
        wrap = frame(self, BG)
        wrap.pack(fill="both", expand=True, padx=20, pady=14)
        charts = frame(wrap, BG)
        charts.pack(side="bottom", fill="x", pady=(12, 0))
        self.by_tags = tk.BooleanVar()
        tk.Checkbutton(
            charts,
            text="Группировать по тегам",
            variable=self.by_tags,
            command=self.plot,
            bg=BG,
            fg=INK,
            font=(FONT, 10),
        ).pack(anchor="e")
        self.graph = tk.Canvas(charts, height=166, bg=BG, highlightthickness=0)
        self.graph.pack(fill="x")
        self.graph.bind("<Configure>", lambda e: self.plot())
        edit = frame(wrap, BG)
        edit.pack(side="bottom", fill="x", pady=(12, 0))
        label(edit, "Теги через запятую", 10, MUTED).grid(row=0, column=0, sticky="w")
        label(edit, "Заметка", 10, MUTED).grid(row=0, column=1, sticky="w")
        self.tags = ttk.Entry(edit, width=22)
        self.tags.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        self.note = ttk.Entry(edit)
        self.note.grid(row=1, column=1, sticky="ew", padx=(0, 8))
        edit.columnconfigure(1, weight=1)
        for i, (name, fn) in enumerate(
            [("Сохранить", self.save), ("Читать", self.read), ("Удалить", self.remove)],
            2,
        ):
            button(edit, name, fn, i == 2).grid(row=1, column=i, padx=3)
        box = frame(wrap)
        box.pack(fill="both", expand=True)
        self.tree = table(
            box, {"Дата": 98, "Заголовок": 350, "Теги": 156, "Заметка": 210}
        )
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.choose())
        self.tree.bind("<Double-1>", lambda e: self.read())
        self.refresh(key)

    def refresh(self, key=None):
        self.rows = self.app.lib.select(mode="saved")
        self.tree.delete(*self.tree.get_children())
        selected = "0"
        for i, a in enumerate(self.rows):
            n = self.app.lib.notes[a.key]
            self.tree.insert(
                "",
                "end",
                iid=str(i),
                values=(a.day, a.title, ", ".join(n.tags), n.note),
                tags=("odd" if i % 2 else "",),
            )
            if a.key == key:
                selected = str(i)
        if self.rows:
            self.tree.selection_set(selected)
            self.tree.see(selected)
        self.choose()
        self.plot()

    def choose(self):
        sel = self.tree.selection()
        self.active = self.rows[int(sel[0])] if sel else None
        n = self.app.lib.notes[self.active.key] if self.active else Note()
        for field, value in [(self.tags, ", ".join(n.tags)), (self.note, n.note)]:
            field.delete(0, "end")
            field.insert(0, value)

    def read(self):
        if self.active:
            self.app.open(self.active, self.rows)

    def save(self):
        if not self.active:
            return
        if len(self.note.get()) > 4000:
            messagebox.showwarning("Заметка", "Максимум 4000 символов", parent=self)
            return
        self.app.lib.notes[self.active.key] = Note(
            tags=self.tags.get().split(","), note=self.note.get()
        )
        self.app.persist()
        self.refresh(self.active.key)

    def remove(self):
        if self.active and messagebox.askyesno(
            "Закладки", "Удалить закладку и заметку?", parent=self
        ):
            del self.app.lib.notes[self.active.key]
            self.app.persist()
            self.refresh()
            self.app.draw()

    def export(self, fmt):
        ext = ".md" if fmt == "Markdown" else ".json"
        name = filedialog.asksaveasfilename(
            parent=self,
            defaultextension=ext,
            filetypes=[(fmt, "*" + ext)],
            initialfile="Panorama" + ext,
        )
        if name:
            try:
                self.app.lib.export(Path(name))
            except OSError as exc:
                messagebox.showerror("Экспорт", str(exc), parent=self)

    def plot(self):
        c = self.graph
        c.delete("all")
        half = c.winfo_width() / 2
        days, groups = self.app.lib.stats(self.by_tags.get())
        for i, (title, data) in enumerate(
            [
                ("Публикации по дням", list(days.items())[-5:]),
                (
                    "Теги" if self.by_tags.get() else "Категории",
                    list(groups.items())[:5],
                ),
            ]
        ):
            from .widgets import rounded

            x = half * i + 22
            rounded(c, x - 18, 1, x + half - 26, 164, 14, fill=WHITE, outline="#deebf8")
            c.create_text(
                x,
                20,
                text=title + "  ·  " + ("последние 5" if not i else "топ-5"),
                font=(FONT, 11, "bold"),
                fill=INK,
                anchor="w",
            )
            if not data:
                c.create_text(x, 80, text="Нет данных", fill=MUTED, anchor="w")
            for j, (k, v) in enumerate(data):
                y = 48 + j * 22
                w = max(1, (half - 208) * v / max(n for _, n in data))
                c.create_text(
                    x,
                    y,
                    text=k if len(k) < 16 else k[:14] + "…",
                    fill=MUTED,
                    anchor="w",
                    font=(FONT, 9),
                )
                c.create_line(
                    x + 140,
                    y,
                    x + half - 68,
                    y,
                    width=10,
                    fill="#edf4fb",
                    capstyle="round",
                )
                c.create_rectangle(
                    x + 140,
                    y - 6,
                    x + 140 + w,
                    y + 6,
                    fill=BLUE if not i else "#42bddc",
                    outline="",
                )
                c.create_text(x + 148 + w, y, text=str(v), anchor="w", fill=INK)
