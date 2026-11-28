# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import sys

root = Path(SPECPATH)
icon = str(root / "assets" / "plasma-magnum.png") if sys.platform == "win32" else None

analysis = Analysis([str(root / "main.py")])
archive = PYZ(analysis.pure)
executable = EXE(
    archive,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="EDOPro-HD-Downloader",
    console=True,
    icon=icon,
)
