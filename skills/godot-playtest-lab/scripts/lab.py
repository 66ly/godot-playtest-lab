#!/usr/bin/env python3
"""Thin CLI for the installed skill. Keep cwd so project paths remain intuitive."""

import os
import runpy
import sys
from pathlib import Path


def installation():
    candidates = []
    if os.environ.get("GODOT_PLAYTEST_LAB"):
        candidates.append(Path(os.environ["GODOT_PLAYTEST_LAB"]).expanduser())
    candidates.append(Path(__file__).resolve().parents[3])
    for root in candidates:
        if (root / "playtest/__main__.py").is_file() and (root / "lab.py").is_file():
            return root.resolve()
    raise SystemExit("找不到 GodotPlaytestLab，请将 GODOT_PLAYTEST_LAB 设为安装目录。")


if __name__ == "__main__":
    path = installation()
    if sys.argv[1:] == ["--root"]:
        print(path)
    else:
        runpy.run_path(str(path / "lab.py"), run_name="__main__")
