"""
高考志愿填报助手 - 数据加载与持久化

负责加载内置院校数据、用户导入数据，以及扫描用户数据目录下额外的 JSON 文件。
所有 IO 操作均带异常防护，失败时返回安全空值并记录日志，避免程序崩溃。
"""
from __future__ import annotations

import json
import logging
import os
import threading

try:
    import orjson
    _HAS_ORJSON = True
except ImportError:
    _HAS_ORJSON = False


from .config import DATA_FILE, USER_DATA_DIR

logger = logging.getLogger(__name__)

# v3.13.95 修复（问题1/2）：save_user_data / save_builtin_data 的临时文件名
# 是固定路径且写-替换无锁。GUI 中多个爬虫后台任务可在不同线程并发落盘，
# 两个线程同写同一个 .tmp 会导致 builtin_data.json 被半截内容替换（数据损坏）。
# 模块级互斥锁串行化所有持久化写入，是修复该竞态的最小可靠手段。
_SAVE_LOCK = threading.Lock()

# 启动时确保用户数据目录存在（忽略权限错误，写入时会重试）
try:
    USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
except OSError as e:
    logger.warning("创建用户数据目录失败（将在写入时重试）: %s", e)


def load_builtin_data() -> dict:
    """加载内置数据文件 builtin_data.json，缺失或损坏时返回空数据结构。优先使用 orjson 加速。"""
    if not DATA_FILE.exists():
        logger.warning("内置数据文件不存在: %s", DATA_FILE)
        return _empty_data()
    try:
        if _HAS_ORJSON:
            with open(DATA_FILE, "rb") as f:
                raw = f.read()
            # orjson 拒绝 UTF-8 BOM；解析前剥离，避免整份数据被当成损坏而静默返回空结构
            if raw[:3] == b"\xef\xbb\xbf":
                raw = raw[3:]
            data = orjson.loads(raw)
        else:
            with open(DATA_FILE, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
        if not isinstance(data, dict):
            logger.warning("内置数据格式异常（非字典）: %s", type(data).__name__)
            return _empty_data()
        # 关键顶层键兜底：JSON 合法但缺失某个顶层键时，下游直接取值会触发 KeyError。
        # 这里仅对缺失键补默认值，绝不覆盖已有数据，确保行为向后兼容。
        for key, default in _empty_data().items():
            data.setdefault(key, default)
        # 同步数据版本号到当前代码版本，消除数据文件与代码版本间的差距
        from .config_paths import __version__
        data["version"] = __version__
        return data
    except FileNotFoundError as e:
        logger.error("内置数据文件未找到: %s", e)
        return _empty_data()
    except (json.JSONDecodeError, ValueError) as e:
        logger.error("内置数据JSON解析失败: %s", e)
        return _empty_data()
    except UnicodeDecodeError as e:
        logger.error("内置数据编码错误: %s", e)
        return _empty_data()
    except OSError as e:
        logger.error("加载内置数据IO错误: %s", e)
        return _empty_data()


def load_user_data() -> dict:
    """加载用户导入数据，文件不存在或损坏时返回空字典。"""
    user_file = USER_DATA_DIR / "user_admission.json"
    if not user_file.exists():
        return {}
    try:
        with open(user_file, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
        logger.error("加载用户数据失败: %s", e)
        return {}


def save_user_data(data: dict) -> bool:
    """持久化用户数据（原子写入：先写 .tmp → replace 替换），返回是否保存成功。

    失败时不会破坏旧文件（除非磁盘完全不可写），并记录详细错误日志。
    """
    if not isinstance(data, dict):
        logger.warning("save_user_data 入参非字典(type=%s)，已忽略", type(data).__name__)
        return False
    user_file = USER_DATA_DIR / "user_admission.json"
    tmp_path = str(user_file) + ".tmp"
    # v3.13.95：写-替换全程持锁，防止多线程并发写同一 .tmp（见 _SAVE_LOCK 说明）
    with _SAVE_LOCK:
        try:
            USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
            # 先写临时文件 + fsync，确保数据落盘后再替换
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    # 部分网络文件系统不支持 fsync，忽略不应导致整个写入失败
                    pass
            os.replace(tmp_path, str(user_file))
            return True
        except PermissionError as e:
            logger.error("保存用户数据失败（权限不足）: %s", e)
            _cleanup_tmp(tmp_path)
            return False
        except OSError as e:
            logger.error("保存用户数据失败（IO错误）: %s", e)
            _cleanup_tmp(tmp_path)
            return False
        except (TypeError, ValueError) as e:
            # 序列化失败（含不可 JSON 序列化的对象）
            logger.error("保存用户数据失败（JSON序列化错误）: %s", e)
            _cleanup_tmp(tmp_path)
            return False


def _extract_matching_records(data, province: str, category: str, match_fn) -> list:
    """从 list 或 dict 结构中提取匹配指定省份科类的记录。"""
    if isinstance(data, list):
        return [d for d in data if isinstance(d, dict) and match_fn(d, province, category)]
    if isinstance(data, dict):
        return [
            d for v in data.values()
            if isinstance(v, list)
            for d in v
            if isinstance(d, dict) and match_fn(d, province, category)
        ]
    return []


# v3.13.100 修复（F-1 严重性能）：load_extra_json_files 的"扫描所有 JSON"
# 需要排除系统自身文件——save_builtin_data 恰恰把 224MB 的 builtin_data.json
# 写到 USER_DATA_DIR，master_schools.json（852KB）也会被同步过去。旧写法
# 把它们当"用户导入数据"反复全量解析（纯 json.load 解析 224MB 约 10~30s、
# GB 级内存峰值），且该调用发生在引擎的缓存锁持锁块内，会阻塞所有查询
# 线程（生成方案时 UI 假死）。
_EXTRA_SCAN_EXCLUDE = {
    "user_admission.json",
    "builtin_data.json",
    "master_schools.json",
    "update_history.json",
    "user_preferences.json",
}


def load_extra_json_files(province: str, category: str, match_fn) -> list:
    """扫描用户数据目录下所有 JSON 文件（排除系统文件），提取匹配记录。

    单个文件解析失败不影响其他文件，保证容错性。
    """
    results: list[dict] = []
    for json_file in USER_DATA_DIR.glob("*.json"):
        if json_file.name in _EXTRA_SCAN_EXCLUDE or json_file.name.endswith(".tmp"):
            continue
        try:
            with open(json_file, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            results.extend(_extract_matching_records(data, province, category, match_fn))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
            logger.warning("跳过无法解析的文件 %s: %s", json_file.name, e)
            continue
    return results


def save_builtin_data(data: dict, compact: bool = False) -> bool:
    """原子写入内置数据到用户数据目录，返回是否保存成功。优先使用 orjson 加速。

    保存时自动将 ``version`` 字段同步为当前代码版本 ``__version__``，
    消除数据文件版本与代码版本之间的差距。
    """
    if not isinstance(data, dict):
        logger.warning("save_builtin_data 入参非字典，已忽略")
        return False
    from .config_paths import __version__
    data["version"] = __version__
    # v3.13.95：写-替换全程持锁，防止多线程并发写同一 .tmp（见 _SAVE_LOCK 说明）
    with _SAVE_LOCK:
        try:
            USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
            output_path = USER_DATA_DIR / "builtin_data.json"
            tmp_path = str(output_path) + ".tmp"
            if _HAS_ORJSON:
                opts = orjson.OPT_SERIALIZE_NUMPY | orjson.OPT_NON_STR_KEYS
                if not compact:
                    opts |= orjson.OPT_INDENT_2
                with open(tmp_path, "wb") as f:
                    f.write(orjson.dumps(data, option=opts))
                    # v3.13.100 修复（F-2）：224MB 大文件写+替换以分钟计，
                    # 无 fsync 时断电/崩溃可能留下"os.replace 元数据已持久化
                    # 而文件数据未落盘"的半截/空文件 → 引擎启动数据全空。
                    # 与 save_user_data 的 flush+fsync 防护对齐。
                    f.flush()
                    os.fsync(f.fileno())
            else:
                indent = None if compact else 2
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=indent)
                    f.flush()
                    os.fsync(f.fileno())
            os.replace(tmp_path, str(output_path))
            return True
        except (PermissionError, OSError) as e:
            logger.error("保存内置数据失败: %s", e)
            _cleanup_tmp(str(USER_DATA_DIR / "builtin_data.json.tmp"))
            return False
        except TypeError as e:
            # v3.13.74 加固：orjson.dumps 对不支持的类型（set / 自定义对象 / 含 NaN 的浮点）
            # 抛的是 TypeError，而非 json 抛的 ValueError。此前未捕获 → 写入 builtin_data
            # 遇到脏字段会直接崩掉整条「联网更新」链路。这里降级为失败返回，
            # 与 json 后端的 ValueError 口径一致。
            logger.error("保存内置数据失败（存在不可序列化的值）: %s", e)
            _cleanup_tmp(str(USER_DATA_DIR / "builtin_data.json.tmp"))
            return False


def _cleanup_tmp(tmp_path: str):
    """安全删除临时文件，忽略不存在的文件。"""
    try:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    except OSError:
        pass


def _empty_data() -> dict:
    """返回内置数据缺失时的安全空结构。"""
    return {
        "provinces": {},
        "iqr_thresholds": {},
        "score_thresholds": {},
        "inflation": {},
        "subject_major": {},
        "sample_data": {"admission": {}, "schools": []},
        "score_tables": {},
        "school_database": {},
    }
