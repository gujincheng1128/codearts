# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('/d/CodeArts/gz/gaokao-volunteer-app/builtin_data.json', '.')],
    hiddenimports=['customtkinter', 'PIL', 'PIL._tkinter_finder', 'docx', 'docx.shared', 'docx.enum.table', 'docx.enum.text', 'docx.oxml.ns', 'gaokao_app', 'gaokao_app.config', 'gaokao_app.config_paths', 'gaokao_app.config_score', 'gaokao_app.config_region', 'gaokao_app.config_zxf', 'gaokao_app.config_policy', 'gaokao_app.config_subject', 'gaokao_app.data_loader', 'gaokao_app.data_updater', 'gaokao_app.engine', 'gaokao_app.gui', 'gaokao_app.gui_renderers', 'gaokao_app.utils', 'gaokao_app.exporter', 'gaokao_app.design_tokens', 'gaokao_app.models'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['numpy', 'pandas', 'matplotlib', 'scipy'],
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
    name='高考志愿填报助手',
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
