# -*- mode: python ; coding: utf-8 -*-
"""
高考志愿填报系统打包配置
"""

import sys
from pathlib import Path

block_cipher = None

a = Analysis(
    ['main_minimal.py'],
    pathex=[],
    binaries=[],
    datas=[('Database', 'Database')],
    hiddenimports=[
        'PIL',
        'PIL.Image',
        'pytesseract',
        'pdf2image',
        'fitz',
        'pandas',
        'openpyxl',
        'fastapi',
        'uvicorn',
        'uvicorn.lifespan.on',
        'starlette',
        'anyio',
        'pydantic',
        'pydantic_core',
        'typing_extensions',
        'sniffio',
        'httpcore',
        'httpx',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='GaokaoVolunteer',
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