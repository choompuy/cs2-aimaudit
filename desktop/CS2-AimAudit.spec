# PyInstaller one-file Windows build. Run from the repository root after `web/dist` exists.
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).resolve().parent

datas = [
    (str(ROOT / "web" / "dist"), "web/dist"),
    (str(ROOT / "i18n"), "i18n"),
    (str(ROOT / "theme"), "theme"),
]
binaries = []
hiddenimports = []
for package in (
    "webview",
    "demoparser2",
    "zstandard",
    "plotly",
    "pandas",
    "numpy",
    "PIL",
    "uvicorn",
    "fastapi",
    "pydantic",
):
    package_datas, package_binaries, package_hidden = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden
package_datas, package_binaries, package_hidden = collect_all("clr_loader")
datas += package_datas
binaries += package_binaries
hiddenimports += package_hidden
hiddenimports += collect_submodules("demoparser2")
hiddenimports += collect_submodules("webview.platforms")
hiddenimports += [
    "sources.steam", "sources.inbox", "sources.http", "sources.model",
    "ui.roundrep", "ui.icons", "mapview", "clr", "clr_loader",
]

analysis = Analysis(
    [str(ROOT / "desktop" / "launcher.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "tests", "IPython", "jupyter"],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="CS2-AimAudit",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
