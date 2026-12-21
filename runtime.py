"""Сборка переносимой среды из стандартной установки Python для Windows."""

import shutil
import subprocess
import sys
from pathlib import Path

src = Path(sys.base_prefix)
dst = Path("build/runtime")
dst.mkdir(parents=True, exist_ok=True)
for name in [
    "python.exe",
    "pythonw.exe",
    "LICENSE.txt",
    "python*.dll",
    "vcruntime*.dll",
]:
    for file in src.glob(name):
        shutil.copy2(file, dst)
for name in ["DLLs", "tcl", "Lib"]:
    shutil.copytree(
        src / name,
        dst / name,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(
            "site-packages",
            "__pycache__",
            "test",
            "tests",
            "idlelib",
            "ensurepip",
            "*.pdb",
        ),
    )
subprocess.run(
    [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--no-compile",
        "--only-binary=:all:",
        "--target",
        str(dst / "Lib/site-packages"),
        "-r",
        "requirements.txt",
    ],
    check=True,
)
