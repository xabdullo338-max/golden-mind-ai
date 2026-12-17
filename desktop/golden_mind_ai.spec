# PyInstaller portable onedir build for Windows.
import os
from PyInstaller.utils.hooks import collect_all

spec_dir = os.path.abspath(SPECPATH)
repo_root = os.path.dirname(spec_dir)

app_datas, app_binaries, app_hiddenimports = collect_all("app")

a = Analysis(
    [os.path.join(spec_dir, "windows_launcher.py")],
    pathex=[repo_root],
    binaries=app_binaries,
    datas=app_datas + [
        (os.path.join(spec_dir, "terminal.html"), "desktop"),
        (os.path.join(spec_dir, ".env.windows.example"), "desktop"),
    ],
    hiddenimports=app_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "tests"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GoldenMindAI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    uac_admin=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="GoldenMindAI",
)
