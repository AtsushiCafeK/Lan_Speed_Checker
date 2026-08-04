# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for LAN Bench.

Reproducible build::

    poetry run pyinstaller build/LANBench.spec

Notes:
- Entry point is ``build/lanbench_entry.py`` (gui.py uses relative imports).
- ``src`` is added to ``pathex`` so the ``lan_speed_checker`` package resolves.
- The ``static`` folder is bundled to ``lan_speed_checker/static`` to match
  ``gui.resource_path``.
- iperf3.exe is intentionally NOT bundled (licensing); users supply it.
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821 (SPECPATH injected by PyInstaller)
SRC = ROOT / "src"
STATIC = SRC / "lan_speed_checker" / "static"

# Collect pywebview (and its Windows backend) plus the pythonnet/clr runtime.
datas, binaries, hiddenimports = [], [], []
for pkg in ("webview", "clr_loader"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

hiddenimports += ["clr", "webview.platforms.winforms", "webview.platforms.edgechromium"]

datas += [(str(STATIC), "lan_speed_checker/static")]


a = Analysis(
    [str(ROOT / "build" / "lanbench_entry.py")],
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
    name="LANBench",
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
