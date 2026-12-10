# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import sys

root = Path(SPECPATH)
icon = str(root / "assets" / "plasma-magnum.png") if sys.platform == "win32" else None

source = root / "src"
analysis = Analysis(
    [str(source / "edopro_hd_downloader" / "__main__.py")],
    pathex=[str(source)],
    datas=[(str(source / "edopro_hd_downloader" / "verified-scans.toml"), "edopro_hd_downloader")],
)
archive = PYZ(analysis.pure)
executable = EXE(
    archive,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="edopro-hd-downloader",
    console=True,
    icon=icon,
)
