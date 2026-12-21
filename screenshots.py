"""Снимки только собственных окон, с учебными данными."""

import ctypes
import tkinter as tk
from pathlib import Path

from PIL import ImageGrab

from gui.app import App


def capture(win, name):
    win.geometry("+75+65")
    win.lift()
    win.update()
    win.after(400)
    win.update()
    handle = ctypes.windll.user32.GetParent(win.winfo_id())
    pic = ImageGrab.grab(window=handle)
    pic.save(Path("docs") / (name + ".png"))
    pic.thumbnail((620, 400))
    pic.save(Path("build") / (name + ".png"))


if __name__ == "__main__":
    Path("build").mkdir(exist_ok=True)
    root = tk.Tk()
    app = App(root, None, True)
    capture(root, "feed")
    app.open_selected()
    app.toggle("both")
    capture(root, "reader")
    app.restore()
    app.bookmarks()
    capture(root, "saved")
    root.destroy()
