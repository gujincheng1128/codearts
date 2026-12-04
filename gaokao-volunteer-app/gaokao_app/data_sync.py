# -*- coding: utf-8 -*-
"""
数据同步模块
用于项目目录与用户数据目录的双向同步
支持 builtin_data.json、crawl_progress_sync.json 等关键文件
"""

import json
import logging
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Dict  # 模块级函数注解用到 Dict；旧代码漏导入导致 import 即 NameError

from .config import USER_DATA_DIR

# 配置日志
# v3.13.95 修复（问题7）：旧代码在 import 时执行 logging.basicConfig，
# 会给 root logger 挂 StreamHandler 并改级别，污染宿主（GUI）的日志配置。
# 改为仅创建本模块自己的 logger。
logger = logging.getLogger(__name__)

# 路径配置
# 旧代码硬编码 D: 盘（项目实际已迁到 G:），导致整模块路径解析失效且不可移植。
# 改为基于 __file__ 计算项目根：gaokao_app/data_sync.py 的 parent.parent。
# v3.13.100 修复（F-8）：PyInstaller 打包后 __file__ 位于 %TEMP%\_MEIxxxx\
# 临时解包目录，PROJECT_DIR 每次运行都不同且内容为解包副本——同步机制整体
# 失效甚至把临时目录内容同步出去。frozen 时改从 sys.executable（exe 所在
# 目录）推导，与 backup_cleanup 的 frozen 分支防护对称。
if getattr(sys, "frozen", False):
    PROJECT_DIR = Path(sys.executable).resolve().parent
else:
    PROJECT_DIR = Path(__file__).resolve().parent.parent
# v3.13.95 修复（问题8）：USER_DATA_DIR 与 config_paths.py 重复定义是漂移隐患
# （任何一处单独修改都会导致同步脚本写错目录），统一从 config 导入。

# 关键同步文件
SYNC_FILES = [
    "builtin_data.json",

    "crawl_2026_ckpt.txt",
    "crawl_2026_done",
    "version_info.txt",
]

# 需要特殊路径处理的文件
SPECIAL_FILES = {
    "master_schools.json": {
        "project": "gaokao_app/master_schools.json",
        "user": "master_schools.json",
    },
}

# 目录同步
SYNC_DIRS = [
    "dist/高考志愿填报助手",
    "data/admission_plans",
    "data/score_tables",
]


def get_file_hash(filepath: Path) -> str:
    """计算文件哈希值。文件不存在或读取失败（被其他进程占用/瞬间消失）返回空串。"""
    import hashlib
    if not filepath.exists():
        return ""
    try:
        hasher = hashlib.md5()
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                hasher.update(chunk)
        return hasher.hexdigest()
    except OSError as e:
        logger.warning(f"读取文件哈希失败 {filepath}: {e}")
        return ""


def get_project_path(fname: str) -> Path:
    """获取项目目录下的文件路径（处理特殊路径）"""
    if fname in SPECIAL_FILES:
        return PROJECT_DIR / SPECIAL_FILES[fname]["project"]
    return PROJECT_DIR / fname


def get_user_path(fname: str) -> Path:
    """获取用户数据目录下的文件路径（处理特殊路径）"""
    if fname in SPECIAL_FILES:
        return USER_DATA_DIR / SPECIAL_FILES[fname]["user"]
    return USER_DATA_DIR / fname


def sync_file(src: Path, dst: Path, dry_run: bool = False) -> bool:
    """同步单个文件：如果源文件更新则复制到目标。

    v3.13.100 修复（F-9）：224MB 的 builtin_data.json 直接 copy2 覆盖目标，
    复制中途断电/被杀会留下半截 JSON → 引擎启动数据全空且被反复解析。
    改为写 .tmp 成功后 os.replace 原子替换，与 data_loader 的写盘体系一致。
    """
    if not src.exists():
        logger.warning(f"源文件不存在: {src}")
        return False

    if not dst.exists():
        if not dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            _atomic_copy(src, dst)
            logger.info(f"新建文件: {dst}")
        return True

    # 比较修改时间和大小
    src_stat = src.stat()
    dst_stat = dst.stat()

    if src_stat.st_mtime > dst_stat.st_mtime + 1 or src_stat.st_size != dst_stat.st_size:
        if not dry_run:
            _atomic_copy(src, dst)
            logger.info(f"更新文件: {dst} (源: {src_stat.st_mtime:.0f}, 目标: {dst_stat.st_mtime:.0f})")
        return True

    return False


def _atomic_copy(src: Path, dst: Path) -> None:
    """原子复制：先写同目录 .tmp 再 os.replace，中断不损坏目标文件。"""
    tmp_path = Path(str(dst) + ".tmp")
    try:
        shutil.copy2(src, tmp_path)
        os.replace(tmp_path, dst)
    except OSError:
        try:
            if tmp_path.exists():
                os.remove(tmp_path)
        except OSError:
            pass
        raise


def sync_project_to_user(dry_run: bool = False) -> Dict:
    """项目目录 -> 用户数据目录"""
    results = {"synced": [], "skipped": [], "errors": []}

    for fname in SYNC_FILES:
        src = get_project_path(fname)
        dst = get_user_path(fname)

        try:
            if sync_file(src, dst, dry_run):
                results["synced"].append(fname)
            else:
                results["skipped"].append(fname)
        except Exception as e:
            logger.error(f"同步 {fname} 失败: {e}")
            results["errors"].append({"file": fname, "error": str(e)})

    # 同步目录
    for dname in SYNC_DIRS:
        src_dir = PROJECT_DIR / dname
        dst_dir = USER_DATA_DIR / dname

        if src_dir.exists():
            try:
                if not dry_run:
                    # v3.13.95 修复（问题6）：旧实现先 rmtree 目标再 copytree，
                    # copytree 中途失败（磁盘满/超长路径/权限）会让目标处于
                    # "旧数据已删、新数据不完整"状态且无法恢复。改用增量覆盖，
                    # 失败时旧数据仍完整保留。
                    shutil.copytree(src_dir, dst_dir, dirs_exist_ok=True)
                results["synced"].append(dname)
            except Exception as e:
                logger.error(f"同步目录 {dname} 失败: {e}")
                results["errors"].append({"dir": dname, "error": str(e)})

    return results


def sync_user_to_project(dry_run: bool = False) -> Dict:
    """用户数据目录 -> 项目目录（仅特定文件，如 crawl_2026_ckpt.txt）"""
    results = {"synced": [], "skipped": [], "errors": []}

    # 仅同步爬虫进度文件
    progress_files = [
        "crawl_2026_ckpt.txt",
        "crawl_2026_done",
    ]

    for fname in progress_files:
        src = get_user_path(fname)
        dst = get_project_path(fname)

        try:
            if sync_file(src, dst, dry_run):
                results["synced"].append(fname)
            else:
                results["skipped"].append(fname)
        except Exception as e:
            logger.error(f"反向同步 {fname} 失败: {e}")
            results["errors"].append({"file": fname, "error": str(e)})

    return results


def bidirectional_sync(dry_run: bool = False) -> Dict:
    """双向同步：优先以更新时间较新的为准"""
    results = {"project_to_user": {}, "user_to_project": {}, "conflicts": []}

    for fname in SYNC_FILES:
        src_p = get_project_path(fname)
        dst_u = get_user_path(fname)

        if not src_p.exists() and not dst_u.exists():
            continue

        # v3.13.95 修复（问题5）：循环体加逐文件异常隔离——文件被其他进程
        # 独占锁定（Windows 常见）或 exists() 检查后瞬间消失（TOCTOU）时抛
        # OSError，旧代码会让本轮同步立即中断，排在其后的所有文件永远
        # 得不到同步（活锁）。失败记录到 conflicts 并继续处理其余文件。
        try:
            # 比较哈希值
            hash_p = get_file_hash(src_p) if src_p.exists() else ""
            hash_u = get_file_hash(dst_u) if dst_u.exists() else ""

            if hash_p == hash_u:
                continue

            # 比较修改时间（stat 前 exists 检查存在 TOCTOU 窗口，一并纳入 try 防护）
            time_p = src_p.stat().st_mtime if src_p.exists() else 0
            time_u = dst_u.stat().st_mtime if dst_u.exists() else 0

            if time_p > time_u:
                # 必须透传 dry_run：旧代码漏传导致 dry_run=True 仍真实复制文件，
                # 预演模式破坏数据（与另两个 sync_* 函数的行为不一致）。
                if sync_file(src_p, dst_u, dry_run=dry_run):
                    results["project_to_user"][fname] = "updated"
            elif time_u > time_p:
                if sync_file(dst_u, src_p, dry_run=dry_run):
                    results["user_to_project"][fname] = "updated"
            else:
                # 哈希不同但修改时间相近，记录冲突
                results["conflicts"].append({
                    "file": fname,
                    "project_hash": hash_p[:8] if hash_p else "missing",
                    "user_hash": hash_u[:8] if hash_u else "missing",
                    "project_time": time_p,
                    "user_time": time_u,
                })
        except OSError as e:
            logger.error(f"双向同步 {fname} 失败: {e}")
            results["conflicts"].append({"file": fname, "error": str(e)})

    return results


def auto_sync_loop(interval: int = 300, dry_run: bool = False):
    """自动同步循环（用于后台运行）"""
    logger.info(f"启动自动同步循环，间隔 {interval} 秒")
    while True:
        try:
            logger.info("开始双向同步...")
            result = bidirectional_sync(dry_run)

            total_synced = len(result["project_to_user"]) + len(result["user_to_project"])
            if total_synced > 0:
                logger.info(f"同步完成: 项目->用户 {len(result['project_to_user'])}, 用户->项目 {len(result['user_to_project'])}")
                if result["conflicts"]:
                    logger.warning(f"发现 {len(result['conflicts'])} 个冲突文件")

            if dry_run:
                break

            time.sleep(interval)

        except KeyboardInterrupt:
            logger.info("用户中断，停止同步循环")
            break
        except Exception as e:
            logger.error(f"同步循环异常: {e}")
            time.sleep(interval)


def verify_sync() -> Dict:
    """验证同步状态"""
    results = {"consistent": [], "inconsistent": [], "missing": []}

    for fname in SYNC_FILES:
        src = PROJECT_DIR / fname
        dst = USER_DATA_DIR / fname

        if not src.exists() and not dst.exists():
            results["missing"].append(fname)
            continue

        if not src.exists() or not dst.exists():
            results["missing"].append(f"缺失: {fname} (项目:{src.exists()}, 用户:{dst.exists()})")
            continue

        hash_p = get_file_hash(src)
        hash_u = get_file_hash(dst)

        if hash_p == hash_u:
            results["consistent"].append(fname)
        else:
            results["inconsistent"].append({
                "file": fname,
                "project_hash": hash_p[:16],
                "user_hash": hash_u[:16],
            })

    return results


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "verify":
        result = verify_sync()
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif len(sys.argv) > 1 and sys.argv[1] == "auto":
        auto_sync_loop()
    else:
        # 单次双向同步
        result = bidirectional_sync()
        print(json.dumps(result, ensure_ascii=False, indent=2))
