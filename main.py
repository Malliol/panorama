import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from gui.app import App

if __name__ == "__main__":
    root = tk.Tk()
    path = (
        Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Panorama" / "library.json"
    )
    try:
        app = App(root, path, "--demo" in sys.argv)
    except (ValueError, OSError) as exc:
        messagebox.showerror("Панорама", f"Не удалось открыть данные: {exc}")
        root.destroy()
    else:
        root.mainloop()
