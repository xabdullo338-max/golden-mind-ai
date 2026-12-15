# PyInstaller portable onedir build for Windows.
from PyInstaller.utils.hooks import collect_all

app_datas, app_binaries, app_hiddenimports = collect_all("app")

a = Analysis(
    ["desktop/windows_launcher.py"],
    pathex=["."],
    binaries=app_binaries,
    datas=app_datas + [
        ("desktop/terminal.html", "desktop"),
        ("desktop/.env.windows.example", "desktop"),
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
