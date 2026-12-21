"""Проверка работы виджетов и сохранения в изолированной папке."""

from pathlib import Path
from tempfile import TemporaryDirectory

from gui.app import App, tk

with TemporaryDirectory() as temp:
    root = tk.Tk()
    errors = []
    root.report_callback_exception = lambda *args: errors.append(args)
    path = Path(temp) / "temp.json"
    app = App(root, path, True)
    app.demo = False
    app.query.set("лента")
    app.draw()
    assert len(app.rows) == 1
    app.toggle_view()
    root.update()
    assert app.grid.selection() == ("0",)
    app.toggle_view()
    app.open_selected()
    root.update()
    assert app.reader.text.tag_ranges("hit")
    for pane, visible in [
        ("menu", (False, True)),
        ("feed", (False, False)),
        ("both", (True, True)),
        ("both", (False, False)),
    ]:
        app.toggle(pane)
        root.update()
        assert (app.side.winfo_ismapped(), app.middle.winfo_ismapped()) == visible
        assert app.reader.winfo_ismapped() and app.reader.winfo_toplevel() == root
    app.restore()
    root.update()
    app.book(app.reader.a)
    root.update()
    assert app.saved.winfo_toplevel() == root and app.saved.winfo_ismapped()
    app.saved.tags.insert(0, "Тест, проверка")
    app.saved.note.insert(0, "Заметка")
    app.saved.save()
    root.update()
    assert len(app.lib.notes) == 9
    app.saved.by_tags.set(True)
    app.saved.plot()
    assert app.saved.graph.find_all()
    app.lib.export(Path(temp) / "list.json")
    app.reset()
    root.destroy()
    root = tk.Tk()
    app = App(root, path)
    app.navigate("history")
    assert len(app.rows) == 1 and app.lib.notes[app.rows[0].key].note == "Заметка"
    root.destroy()
    assert not errors, errors
    print("GUI OK")
