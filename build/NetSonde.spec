# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for NetSonde.

Reproducible build::

    poetry run pyinstaller build/NetSonde.spec

Notes:
- Entry point is ``build/netsonde_entry.py`` (gui.py uses relative imports).
- ``src`` is added to ``pathex`` so the ``netsonde`` package resolves.
- The ``static`` folder is bundled to ``netsonde/static`` to match
  ``gui.resource_path``.
- iperf3.exe is intentionally NOT bundled (licensing); users supply it.
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821 (SPECPATH injected by PyInstaller)
SRC = ROOT / "src"
STATIC = SRC / "netsonde" / "static"

# Collect pywebview (and its Windows backend) plus the pythonnet/clr runtime.
datas, binaries, hiddenimports = [], [], []
for pkg in ("webview", "clr_loader"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

hiddenimports += ["clr", "webview.platforms.winforms", "webview.platforms.edgechromium"]

datas += [(str(STATIC), "netsonde/static")]


a = Analysis(
    [str(ROOT / "build" / "netsonde_entry.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="NetSonde",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # --windowed
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
