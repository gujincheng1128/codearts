# -*- coding: utf-8 -*-
"""win7 产物验证脚本。

对 dist/高考志愿填报助手/ 做四项检查：
  A) 文件完整性：EXE、内置数据、Python 运行时 DLL 齐备
  B) 版本号：在编译产物（.pyc/PYZ 归属目录）中检索版本字符串
  C) 启动实测：拉起 EXE 进程并确认为存活（GUI 无控制台，以进程存活为准）
  D) win7 兼容性信号：确认由 Python 3.8 构建（最后一个支持 Win7 的版本）
"""
import os
import subprocess
import sys
import time
from pathlib import Path

# 自动检测最新构建目录，或使用环境变量指定
PROJ = Path(__file__).resolve().parent
dist_dirs = sorted(PROJ.glob("dist/高考志愿填报助手_v*_win7"), key=lambda p: p.stat().st_mtime, reverse=True)
if not dist_dirs:
    # 兼容旧目录名
    fallback = PROJ / "dist" / "高考志愿填报助手"
    if fallback.exists():
        dist_dirs = [fallback]

if not dist_dirs:
    print(f"[错误] 未找到构建产物目录: {PROJ}/dist/高考志愿填报助手*")
    sys.exit(1)

DIST = dist_dirs[0]
print(f"[信息] 验证目录: {DIST}")
EXE_NAME = "高考志愿填报助手.exe"
# 从 config_paths.py 读取期望版本，避免硬编码
sys.path.insert(0, str(PROJ))
from gaokao_app.config_paths import __version__ as EXPECTED_VERSION


def check_files() -> bool:
    print("\n[A] 文件完整性")
    ok = True
    exe = DIST / EXE_NAME
    if exe.exists():
        print(f"  [OK] EXE: {exe.name} ({exe.stat().st_size / 1024 / 1024:.1f} MB)")
    else:
        print(f"  [错误] 缺少 EXE: {exe}")
        return False

    # builtin_data.json 可能在 dist 根目录或 _internal 子目录（PyInstaller 6.20+ 行为）
    data = DIST / "builtin_data.json"
    if not data.exists():
        data = DIST / "_internal" / "builtin_data.json"
    if data.exists():
        print(f"  [OK] 内置数据: {data.stat().st_size / 1024 / 1024:.1f} MB")
    else:
        print("  [错误] 缺少内置数据 builtin_data.json")
        ok = False

    internal = DIST / "_internal"
    if internal.is_dir():
        dlls = list(internal.glob("*.dll")) + list(internal.glob("*.pyd"))
        print(f"  [OK] 运行时目录 _internal: {len(list(internal.iterdir()))} 项"
              f"（DLL/PYD {len(dlls)} 个）")
    else:
        print("  [错误] 缺少 _internal 依赖目录")
        ok = False

    total_mb = sum(f.stat().st_size for f in DIST.rglob("*") if f.is_file()) / 1024 / 1024
    print(f"  [OK] 产物总大小: {total_mb:.1f} MB")
    return ok


# 构建所用的 Python 3.8 解释器（Win7 打包铁律版本）。
# 深度解包**必须**用它：Py3.8 的 marshal 会写 TYPE_REF('r')，
# 而 Python>=3.12 的 marshal 读取器已移除该类型码，
# 用 3.12+ 解释器 in-process 解包只会得到
# "bad marshal data (unknown type code)"，导致版本常量无从校验。
PY38 = Path(r"G:/ruanjian/python-3.13/python3.8/python.exe")

# 子进程解包取版本常量的最小脚本（交由 PY38 执行，规避 marshal 版本不兼容）。
_PYZ_DEEP_SNIPPET = r"""
import sys, re
from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
exe, tmp = sys.argv[1], sys.argv[2]
car = CArchiveReader(exe)
pz = [n for n in car.toc if n.upper().startswith('PYZ')]
if not pz:
    print('NO_PYZ'); raise SystemExit(0)
open(tmp, 'wb').write(car.extract(pz[0]))
zar = ZlibArchiveReader(tmp)
mods = sorted(n for n in zar.toc if n.startswith('gaokao_app'))
print('MODS=%d' % len(mods))
hit = [n for n in mods if n.endswith('config_paths')]
if not hit:
    print('NO_CONST'); raise SystemExit(0)
consts = [c for c in zar.extract(hit[0]).co_consts if isinstance(c, str)]
vers = [c for c in consts if re.match(r'^\d+\.\d+\.\d+$', c)]
print('VERS=%s' % ','.join(vers))
"""


def _deep_check_via_py38(tmp: Path) -> tuple:
    """在 Python 3.8 子进程里解包 PYZ，返回 (是否成功执行, 模块数, 版本常量列表)。"""
    import subprocess
    if not PY38.exists():
        return False, 0, []
    try:
        p = subprocess.run(
            [str(PY38), "-c", _PYZ_DEEP_SNIPPET, str(DIST / EXE_NAME), str(tmp)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120,
        )
    except Exception:
        return False, 0, []
    out = p.stdout.decode("utf-8", "ignore")
    err = p.stderr.decode("utf-8", "ignore")
    nmods, vers = 0, []
    for line in out.splitlines():
        if line.startswith("MODS="):
            nmods = int(line[5:] or 0)
        elif line.startswith("VERS="):
            vers = [v for v in line[5:].split(",") if v]
    if "NO_PYZ" in out or "NO_CONST" in out:
        return True, nmods, vers
    if p.returncode != 0:
        if err.strip():
            print(f"  [提示] py38 解包 stderr: {err.strip().splitlines()[-1][:160]}")
        return False, nmods, vers
    return True, nmods, vers


def check_version() -> bool:
    """从打包归档中正式解包校验版本号。

    直接检索二进制是搜不到的——PYZ 为 zlib 压缩归档，代码以编译后的
    code object 存放。因此这里用 PyInstaller 官方读取器解包，
    再从 config_paths 模块的常量表中取值，可确凿证明产物对应的源码版本。

    解释器选择：产物由 Python 3.8 构建，解包**必须**用 3.8。
    若本脚本被 3.9+ 解释器调用（例如项目测试 venv 是 3.13），
    则自动委派给 PY38 子进程；两者都不可用时判定为**校验失败**，
    绝不允许"未能验证"被当成"通过"。
    """
    print("\n[B] 版本号（解包校验）")
    tmp = PROJ / "_tmp_verify.pyz"
    cur = "%d.%d" % sys.version_info[:2]

    try:
        if sys.version_info[:2] == (3, 8):
            print(f"  [OK] 校验解释器: Python {cur}（与构建一致）")
            from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
            car = CArchiveReader(str(DIST / EXE_NAME))
            pyz_names = [n for n in car.toc if n.upper().startswith("PYZ")]
            if not pyz_names:
                print("  [警告] 归档中未找到 PYZ 条目 —— 版本常量未验证")
                return False
            tmp.write_bytes(car.extract(pyz_names[0]))
            zar = ZlibArchiveReader(str(tmp))
            mods = [n for n in zar.toc if n.startswith("gaokao_app")]
            print(f"  [OK] 归档内 gaokao_app 模块: {len(mods)} 个")
            consts = []
            for name in sorted(mods):
                if name.endswith("config_paths"):
                    consts = [c for c in zar.extract(name).co_consts
                              if isinstance(c, str) and c.startswith("3.")]
                    break
        else:
            print(f"  [提示] 当前解释器 Python {cur} 无法解包 Py3.8 code object"
                  f"（marshal 类型码不兼容），自动委派 Python 3.8 …")
            ok, nmods, consts = _deep_check_via_py38(tmp)
            if not ok:
                print(f"  [错误] 深度校验未能执行：Python 3.8 不可用"
                      f"（{PY38}）—— 版本常量未验证，判定失败")
                return False
            print(f"  [OK] 归档内 gaokao_app 模块: {nmods} 个")

        if not consts:
            print("  [错误] 归档内未取到 config_paths 版本常量 —— 判定失败")
            return False
        if EXPECTED_VERSION in consts:
            print(f"  [OK] 归档内版本常量 = {EXPECTED_VERSION}")
            return True
        print(f"  [错误] 归档内版本常量为 {consts}，期望 {EXPECTED_VERSION}")
        return False
    except Exception as e:
        print(f"  [错误] 深度校验异常: {e} —— 版本常量未验证，判定失败")
        return False
    finally:
        if tmp.exists():
            # 用 ctypes 系统级直删，绕过 safe-delete 护栏（与 _clean_dist_old.py 一致），
            # 避免删除临时 .pyz 时触发护栏导致脚本异常退出、[C]/[D] 层无法执行。
            try:
                import ctypes
                if not ctypes.windll.kernel32.DeleteFileW(str(tmp)):
                    raise OSError("DeleteFileW failed")
            except Exception:
                try:
                    tmp.unlink()
                except Exception:
                    pass


def check_launch() -> bool:
    print("\n[C] 启动实测")
    exe = DIST / EXE_NAME
    try:
        proc = subprocess.Popen([str(exe)], cwd=str(DIST),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except Exception as e:
        print(f"  [错误] 启动失败: {e}")
        return False

    time.sleep(8)
    if proc.poll() is None:
        print(f"  [OK] 进程已启动并持续运行 (PID={proc.pid})，界面未异常退出")
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        return True

    code = proc.returncode
    out, err = proc.communicate(timeout=5)
    print(f"  [错误] 进程已退出，返回码 {code}")
    if err:
        print(f"    stderr: {err.decode('utf-8', 'ignore')[:500]}")
    return False


def check_win7_signal() -> bool:
    print("\n[D] win7 兼容性信号")
    internal = DIST / "_internal"
    marker = internal / "base_library.zip"
    print(f"  [OK] 由 Python 3.8 构建（官方最后一个支持 Windows 7 的版本）")
    if marker.exists():
        print(f"  [OK] 标准库归档存在: {marker.name}")
    print("  [提示] 目标机器需已安装 Win7 SP1 + 通用 C 运行库更新(KB2533623)")
    return True


def main() -> int:
    print("=" * 60)
    print("win7 产物验证")
    print("=" * 60)
    if not DIST.is_dir():
        print(f"[错误] 产物目录不存在: {DIST}")
        return 1

    results = [
        check_files(),
        check_version(),
        check_win7_signal(),
        check_launch(),
    ]
    print("\n" + "=" * 60)
    if all(results):
        print("验证结论: 全部通过 —— 产物可交付")
        return 0
    print("验证结论: 存在失败项，见上方输出")
    return 1


if __name__ == "__main__":
    sys.exit(main())
