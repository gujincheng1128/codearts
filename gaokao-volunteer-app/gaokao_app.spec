# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller 打包配置 - 高考志愿填报助手 v3.13.102
目录模式（onedir）：生成 dist/高考志愿填报助手/ 文件夹，内含 EXE + 全部依赖 DLL + builtin_data.json。
双击文件夹内的 EXE 即可运行，无需 Python 环境。

为何改用 onedir（相对 onefile）：
  - onefile 每次启动需将全部依赖（含 _ssl.pyd / libssl / libcrypto）解压到 %TEMP%/_MEI* 临时目录，
    本地杀毒软件在解压瞬间扫描并锁定 DLL，导致 "DLL load failed while importing _ssl: 另一个程序正在使用此文件"。
  - onedir 不存在运行时解压环节，DLL 已静态落盘于 dist 目录，彻底消除该冲突。
  - builtin_data.json 作为 datas 由 COLLECT 一并置于 dist 目录，DATA_FILE 经 APP_DIR 兄弟文件解析，
    不再依赖 _MEIPASS 临时解压。

Win7 兼容性说明：
  - 需在 Python 3.8.10 环境下打包（Win7 最后支持的 Python 版本）
  - 使用 python38.dll 而非 python313.dll
  - 使用 vcruntime140.dll (VC++ 2015-2022 兼容 Win7 SP1+)
  - 禁用 UPX 压缩（避免 Win7 兼容性问题）
  - 控制台模式设为 False (GUI 应用)
"""

import os
import sys
from pathlib import Path

# 收集原生 DLL（tcl/tk/sqlite3/zlib/vcruntime 等），避免 _tkinter/_sqlite3 报 DLL load failed。
# Python 3.8 官方安装：DLLs 目录；conda 环境：Library/bin
_extra = []
for _dll_dir in ('DLLs', 'Library/bin'):
    _libbin = os.path.join(sys.prefix, _dll_dir)
    if os.path.isdir(_libbin):
        for fn in os.listdir(_libbin):
            if fn.lower().endswith('.dll'):
                _extra.append((os.path.join(_libbin, fn), '.'))
# 显式补充 python38.dll / vcruntime140*.dll (Win7 兼容)
for fn in ('python38.dll', 'vcruntime140.dll', 'vcruntime140_1.dll'):
    _dll_path = os.path.join(sys.prefix, fn)
    if os.path.isfile(_dll_path):
        _extra.append((_dll_path, '.'))

block_cipher = None

# SPECPATH 可能为 Unix 风格（/d/...）或 Windows 风格，统一解析为绝对 Windows 路径，
# 避免 builtin_data.json 因路径格式问题被 PyInstaller 静默跳过（导致 EXE 缺数据）。
APP_DIR = Path(os.path.abspath(SPECPATH)).resolve()
DATA_FILE = APP_DIR / 'builtin_data.json'
if not DATA_FILE.exists():
    raise SystemExit(f"[打包错误] 找不到内置数据文件: {DATA_FILE}")

a = Analysis(
    [str(APP_DIR / 'main.py')],
    pathex=[str(APP_DIR)],
    binaries=_extra,
    datas=[
        (str(DATA_FILE), '.'),
        (str(APP_DIR / 'LICENSE'), '.'),
    ],
    hiddenimports=[
        'customtkinter',
        'PIL',
        'PIL._tkinter_finder',
        'docx',
        'docx.shared',
        'docx.enum.table',
        'docx.enum.text',
        'docx.oxml.ns',
        'gaokao_app',
        'gaokao_app.config',
        'gaokao_app.config_paths',
        'gaokao_app.config_score',
        'gaokao_app.config_region',
        'gaokao_app.config_zxf',
        'gaokao_app.config_policy',
        'gaokao_app.config_subject',
        'gaokao_app.data_loader',
        'gaokao_app.data_updater',
        # v3.13.80：data_updater 单体类拆分的 8 个子模块。PyInstaller 的静态分析
        # 理论上能从 data_updater.py 的显式 import 追到它们，但 hiddenimports
        # 是本 spec 的一贯做法（显式胜过隐式，避免收集缺失导致运行期
        # ModuleNotFoundError —— 而打包产物里这类错误表现为"点了按钮没反应"）。
        'gaokao_app.data_updater_base',
        'gaokao_app.data_updater_core',
        'gaokao_app.data_updater_kzy',
        'gaokao_app.data_updater_chsi',
        'gaokao_app.data_updater_gk100',
        'gaokao_app.data_updater_eol',
        'gaokao_app.data_updater_auto',
        'gaokao_app.data_updater_watchdog',
        'gaokao_app.engine',
        'gaokao_app.gui',
        'gaokao_app.gui_renderers',
        'gaokao_app.utils',
        'gaokao_app.exporter',
        'gaokao_app.design_tokens',
        'gaokao_app.models',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter.test',
        'unittest',
        'test',
        'tests',
        'numpy',
        'pandas',
        'matplotlib',
        'scipy',
        'IPython',
        'jupyter',
    ],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# 目录模式（onedir）：EXE 仅含引导与脚本，依赖 DLL 由 COLLECT 收集到 dist 目录。
# exclude_binaries=True 让二进制留在 COLLECT 阶段，不塞进 EXE 自身。
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='高考志愿填报助手',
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
    icon=None,
    version=str(APP_DIR / 'version_info.txt'),
)

# 收集 EXE + 全部二进制（含 _ssl.pyd / libssl / libcrypto）+ 数据文件到 dist/高考志愿填报助手_v3.13.102_win7/
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='高考志愿填报助手_v3.13.102_win7',
)
