"""
高考志愿填报助手 - 数据加载与持久化

负责加载内置院校数据、用户导入数据，以及扫描用户数据目录下额外的 JSON 文件。
所有 IO 操作均带异常防护，失败时返回安全空值并记录日志，避免程序崩溃。
"""
from __future__ import annotations


import json
import logging
import os

try:
    import orjson
    _HAS_ORJSON = True
except ImportError:
    _HAS_ORJSON = False


from .config import DATA_FILE, USER_DATA_DIR

logger = logging.getLogger(__name__)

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
                data = orjson.loads(f.read())
        else:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        if not isinstance(data, dict):
            logger.warning("内置数据格式异常（非字典）: %s", type(data).__name__)
            return _empty_data()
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
        with open(user_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
        logger.error("加载用户数据失败: %s", e)
        return {}


def save_user_data(data: dict) -> bool:
    """持久化用户数据，返回是否保存成功。"""
    if not isinstance(data, dict):
        logger.warning("save_user_data 入参非字典，已忽略")
        return False
    user_file = USER_DATA_DIR / "user_admission.json"
    try:
        USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(user_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except OSError as e:
        logger.error("保存用户数据失败: %s", e)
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


def load_extra_json_files(province: str, category: str, match_fn) -> list:
    """扫描用户数据目录下所有 JSON 文件（user_admission.json 除外），提取匹配记录。

    单个文件解析失败不影响其他文件，保证容错性。
    """
    results: list[dict] = []
    for json_file in USER_DATA_DIR.glob("*.json"):
        if json_file.name == "user_admission.json":
            continue
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            results.extend(_extract_matching_records(data, province, category, match_fn))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
            logger.warning("跳过无法解析的文件 %s: %s", json_file.name, e)
            continue
    return results


def save_builtin_data(data: dict, compact: bool = False) -> bool:
    """原子写入内置数据到用户数据目录，返回是否保存成功。优先使用 orjson 加速。"""
    if not isinstance(data, dict):
        logger.warning("save_builtin_data 入参非字典，已忽略")
        return False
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
        else:
            indent = None if compact else 2
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=indent)
        os.replace(tmp_path, str(output_path))
        return True
    except (PermissionError, OSError) as e:
        logger.error("保存内置数据失败: %s", e)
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
