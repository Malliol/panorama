import time
from datetime import datetime, timedelta
from pathlib import Path

from gui.app import App, tk
from screenshots import capture
from src.model import Library

r = tk.Tk()
errors = []
r.report_callback_exception = lambda *args: errors.append(str(args[1]))
path = Path("build/preview.json")
Library().save(path)
a = App(r, path)


def wait():
    end = time.time() + 32
    while (a.busy or a.loading) and time.time() < end:
        r.update()
        time.sleep(0.025)
    r.update()
    print(len(a.rows), a.status.cget("text"), errors)


wait()
a.tree.yview_moveto(1)
r.update()
a.bottom()
wait()
a.date.set((datetime.now() - timedelta(days=2)).strftime("%d.%m.%Y"))
a.apply_date()
wait()
assert a.rows and not errors
for _ in range(110):
    r.update()
    time.sleep(0.03)
capture(r, "archive")
a.reset()
a.navigate("feed", "Хабр")
a.open(a.rows[1], a.rows)
for _ in range(130):
    r.update()
    time.sleep(0.03)
capture(r, "news")
a.toggle("both")
capture(r, "focus")
r.destroy()
