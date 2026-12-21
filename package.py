import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path.cwd()
py = root / "build/runtime/python.exe"
result = subprocess.run(
    [
        str(py),
        "-s",
        "-B",
        "-m",
        "pytest",
        "-v",
        "--cov=src",
        "--cov-report=term-missing",
        "--cov-report=html:docs/coverage",
    ],
    stdout=subprocess.PIPE,
    check=True,
    env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"},
)
log = result.stdout.decode("utf8").replace(str(root), ".")
Path("docs/tests.txt").write_text(log, encoding="utf8")
print(log.splitlines()[-1])
subprocess.run([str(py), "-s", "-B", "check_gui.py"], check=True)
for portable in (False, True):
    out = root.parent / ("Panorama-Windows.zip" if portable else "Panorama-Source.zip")
    with ZipFile(out, "w", ZIP_DEFLATED, compresslevel=5) as z:
        for folder in ["src", "gui", "tests", "docs", "data"] + (
            ["build/runtime"] if portable else []
        ):
            for file in Path(folder).rglob("*"):
                if (
                    not file.is_file()
                    or "__pycache__" in file.parts
                    or file.name == ".gitignore"
                ):
                    continue
                name = file.relative_to("build") if folder == "build/runtime" else file
                z.write(file, "Panorama/" + name.as_posix())
        for file in root.iterdir():
            if file.suffix in {".cmd", ".py", ".md", ".txt", ".html", ".ini"}:
                z.write(file, "Panorama/" + file.name)
    print(out.name, out.stat().st_size)
