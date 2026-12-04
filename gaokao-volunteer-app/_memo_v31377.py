# -*- coding: utf-8 -*-
"""把 v3.13.77 出包事故与加固写入今日工作日志（追加）。"""
import os
import time

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
d = os.path.join(ROOT, ".workbuddy", "memory")
os.makedirs(d, exist_ok=True)
f = os.path.join(d, "2026-09-23.md")

note = """

## 16:05 ★ 出包事故：解释器错版本 → 480MB 废包（已定位、已修、已重出）
- **现象**：`build_win7.py` 被 3.13 venv 启动（我手动这么干的）→ 脚本**只打印一行警告就继续** →
  PyInstaller 用 3.13 打包 → 产物 `_internal` 含 `python313.dll`（EXE 5.0MB，对照 3.8 基线 3.9MB）。
- **铁证（四层校验 [B] 层）**：py38 解包 PYZ，**558/558 模块全报**
  `ValueError: bad marshal data (unknown type code)`；脚本"Python 3.8 不可用"的提示是假象，
  真因是 **PYZ 用 3.13 的 marshal 写的**。A/C/D 三层全绿 —— 只有 [B] 能识破。
- **根因链**：① `build_win7.py` 环境校验只警告不阻断（旧实现） ② 即便事后用 py38 重打，
  TEMP `gaokao_build_win7/dist` 残留的 `python313.dll` 仍被 `copytree(dirs_exist_ok=True)`
  带进交付目录（safe-delete shim 吞掉了 PyInstaller 的清目录 rmtree）。
- **修复（3 处，均在 `build_win7.py`）**：
  1. `_ensure_py38()`：非 3.8 **强制委派**给 `D:/ruanjian/python38/python.exe`；3.8 缺失 → return 1 硬失败。
     ⚠️ 委派**不能用 `os.execv`** —— 本机沙箱实测 execv 切 py38 后子进程**静默退出**
     （无输出、无报错、返回码 0、产物不生成），必须用 `subprocess.call`。
  2. `_purge_dir()`：打包前清理 TEMP dist 残留（真实 rmtree → `cmd rd /s /q` → 逐文件硬删 三级退路）。
  3. `_audit_runtime_dlls()`：产物 `_internal` 必须**恰好** `python38.dll`，发现异版本 DLL 直接剔除，
     剔不掉则判失败拒交付；EXE > 4.5MB 额外告警。
- **新增测试** `tests/test_build_interp_guard_v31377.py`（6 项）：钉住 PY38 常量、禁用 execv、
  3.8 缺失必须硬失败、旧「只警告」文案绝迹、产物不含 `python313.dll`。
- **重出结果**：EXE 3.9MB / `_internal` 仅 `python38.dll` / 目录 446.9MB；
  四层校验 **[A][B][C][D] 全绿**（归档内版本常量 = 3.13.77）；P3 冒烟 **18/18 PASS**。
- **废包处置**：`dist/高考志愿填报助手.bad_py313`（首个 3.13 包）与 `dist/高考志愿填报助手.old10`
  （含残留 DLL 的中间包）留档待删，人工确认后再清。
- **教训**：出包**必须**用 `D:/ruanjian/python38/python.exe build_win7.py` 显式启动（现在守卫会自动纠正），
  且**只有 [B] 层解包能证明解释器版本正确** —— 看体积、看进程启动成功都不算证据。

## 16:00 分片补抓状态（IP 15:50 解封后续跑）
- `_shard_fill.py` v2（DELAY 5.0s）在跑：内蒙古|物理类 40/143 校 / 7min，本组合 +39 条。
- 累计新增 668 条；14 组合 / 2218 校，预计 4h 上下。
- ⚠️ 部分院校请求走本地网关时返 `code=1093/1094`（超时/操作失败）→ 已按「跳过该校」处理并记录校名。
"""

with open(f, "a", encoding="utf-8") as fh:
    fh.write(note)
print("appended ->", f, os.path.getsize(f))
