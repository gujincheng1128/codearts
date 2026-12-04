# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['proxy_pool_studio\\launch.py'],
    pathex=['.'],
    binaries=[],
    datas=[('config.toml', '.'), ('assets/default-icon.ico', 'assets')],
    hiddenimports=[],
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
    [],
    exclude_binaries=True,  # onedir: 免解压直�?_internal，杜�?%TEMP% 锁冲突与 C 盘临时写�?
    name='proxy-pool-studio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='assets\\pps-icon.ico',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='proxy-pool-studio',
)
