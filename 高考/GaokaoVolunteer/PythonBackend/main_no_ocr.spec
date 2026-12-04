# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main_no_ocr.py'],
    pathex=[],
    binaries=[],
    datas=[('Database', 'Database')],
    hiddenimports=['pandas', 'openpyxl', 'fastapi', 'uvicorn', 'starlette', 'anyio', 'pydantic'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='main_no_ocr',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
