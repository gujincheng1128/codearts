# -*- coding: utf-8 -*-
"""CoreMixin —— 通用基建

v3.13.74 结构重构：本文件由 data_updater.py（原 6043 行单文件）机械拆解而来，
承载「通用基建：持久化 / 去重 / 合并 / 统计 / 状态查询」，通过 Mixin 注入 DataUpdater —— 对外 API 与调用方式完全不变。
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error  # 显式导入：except 子句直接引用 urllib.error.URLError，不依赖 request 的隐式加载
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

try:
    import orjson
except ImportError:
    orjson = None

from .config import (
    APP_DIR,
    CRAWL_BASE_URLS,
    DATA_FILE,
    DEFAULT_PROVINCE,
    HLJ_PROVINCE_ID,
    USER_DATA_DIR,
)
from .data_loader import save_builtin_data

# 公共基建（常量 / SSL 上下文 / 模块级辅助函数）统一在 data_updater_base 定义，
# 各 Mixin 通过星号导入复用，避免同一份常量在 8 个模块里重复八遍。
from .data_updater_base import *  # noqa: F401,F403


class CoreMixin:
    """通用基建：持久化 / 去重 / 合并 / 统计 / 状态查询

    本 Mixin 不单独实例化，由 ``data_updater.DataUpdater`` 组合继承。
    方法体内的 ``self.xxx`` 调用由 MRO 解析到任意兄弟 Mixin，功能不变。
    """

    def __init__(self, builtin_file: Optional[str] = None, log_callback: Optional[Callable[[str], None]] = None):
        if builtin_file is None:
            builtin_file = str(DATA_FILE)
        self.builtin_file = builtin_file
        self.log_callback = log_callback
        self._canceled = False
        self._progress_callback = None
        # ── 看门狗 / 2026 安全补全状态 ──
        self._watchdog_running = False
        self._watchdog_thread = None
        self._safe_crawl_thread = None
        self._ckpt_path = USER_DATA_DIR / ".crawl_2026_ckpt.txt"
        self._ckpt_done_path = USER_DATA_DIR / ".crawl_2026_done"
        self._watchdog_poll_sec = 60
        self._watchdog_log_lines = []
        # 日志缓冲裁剪偏移（v3.13.75）：已从头部丢弃的条数。GUI 侧用
        # 「base + 下标」的绝对序号判断新增行，避免裁剪后漏行或重复回填。
        self._watchdog_log_base = 0

    def set_progress_callback(self, callback: Callable[[int, int, str], None]):
        self._progress_callback = callback

    def _log(self, msg: str):
        line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"

        if self.log_callback:
            self.log_callback(line)

    def cancel(self):
        self._log("用户请求取消更新")
        self._canceled = True

    def _fetch_html(self, url: str, retries: int = 2, timeout: int = 15) -> Optional[str]:
        for attempt in range(retries):
            if self._canceled:
                return None
            try:
                req = urllib.request.Request(url, headers=_HEADERS)
                with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as resp:
                    return resp.read().decode("utf-8", errors="replace")
            except ConnectionError as e:
                self._log(f"  连接失败({attempt + 1}/{retries}): {str(e)[:60]}")
                if attempt < retries - 1:
                    time.sleep(1)
            except TimeoutError as e:
                self._log(f"  请求超时({attempt + 1}/{retries}): {str(e)[:60]}")
                if attempt < retries - 1:
                    time.sleep(1)
            except (urllib.error.URLError, urllib.error.HTTPError) as e:
                self._log(f"  请求失败({attempt + 1}/{retries}): {str(e)[:60]}")
                if attempt < retries - 1:
                    time.sleep(1)
            except Exception as e:
                self._log(f"  请求异常: {str(e)[:60]}")
                if attempt < retries - 1:
                    time.sleep(1)
        return None

    def _safe_json_get(self, url: str, timeout: int = 10, extra_headers: Optional[dict] = None) -> Optional[dict]:
        """统一的安全 JSON GET：构造请求、发起、解析，失败时返回 None 不抛异常。

        消除各处重复的「构造 Request + urlopen + json.loads」样板代码，
        并对空响应、非 JSON 内容做容错（避免爬虫因单条数据异常而中断）。
        """
        headers = {
            "User-Agent": _USER_AGENT,
            "Accept": "application/json, text/plain, */*",
        }
        if extra_headers:
            headers.update(extra_headers)
        try:
            req = urllib.request.Request(url, headers=headers)
            with _http_transport(req, timeout=timeout, context=_ctx) as resp:
                raw = resp.read()
            if not raw:
                self._log("  JSON 响应为空")
                return None
            text = raw.decode("utf-8", errors="replace")
            return json.loads(text)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ConnectionError, ValueError, UnicodeDecodeError) as e:
            self._log(f"  JSON 请求失败: {str(e)[:60]}")
            return None
        except Exception as e:  # 兜底：任何意外都不应中断爬虫主流程
            self._log(f"  JSON 请求异常: {str(e)[:60]}")
            return None

    def verify_with_gaokao_cn(self, school_name: str, year: int, category: str, score: int, rank: Optional[int]) -> Dict[str, Any]:
        url = f"{CRAWL_BASE_URLS['eol_api']}&local_province_id={HLJ_PROVINCE_ID}&uri=apidata/api/gk/score/special&year={year}&page=1&size=10&local_type_name={urllib.parse.quote(category)}"
        try:
            data = self._safe_json_get(
                url,
                timeout=10,
                extra_headers={"Referer": CRAWL_BASE_URLS["eol_referer"]},
            )
            if data is None:
                return {"verified": False, "reason": "API 无响应或解析失败"}
            if data.get("code") != _EOL_API_SUCCESS:
                return {"verified": False, "reason": f"API错误: {data.get('code')}"}
            # v3.13.100 修复（D10）：{"data": null} 时 data.get("data", {}) 的
            # 默认值不生效（键存在值为 None）→ None.get 抛 AttributeError，
            # 不在下方 except 列表内 → 传播到 phase2 使整轮更新失败。
            # 统一 `or {}` + isinstance 归一。
            api_data = data.get("data") or {}
            items = api_data.get("item", []) if isinstance(api_data, dict) else []
            for item in items:
                if item.get("name", "").strip() == school_name:
                    gaokao_min = item.get("min")
                    gaokao_rank = item.get("min_section")
                    try:
                        gaokao_min = int(gaokao_min) if gaokao_min else None
                    except (ValueError, TypeError):
                        gaokao_min = None
                    try:
                        gaokao_rank = int(gaokao_rank) if gaokao_rank else None
                    except (ValueError, TypeError):
                        gaokao_rank = None
                    score_match = gaokao_min == score if gaokao_min and score else None
                    rank_match = gaokao_rank == rank if gaokao_rank and rank else None
                    return {
                        "verified": True,
                        "score_match": score_match,
                        "rank_match": rank_match,
                        "gaokao_min": gaokao_min,
                        "gaokao_rank": gaokao_rank,
                        "kzy_min": score,
                        "kzy_rank": rank,
                    }
            return {"verified": False, "reason": "未在gaokao.cn找到该校"}
        except (urllib.error.URLError, json.JSONDecodeError, OSError, ValueError,
                TimeoutError, AttributeError) as e:
            return {"verified": False, "reason": str(e)}

    def _convert_item(self, item: Dict) -> Dict:
        local_type = item.get("local_type_name", "") or item.get("sg_name", "") or ""
        category = self._normalize_category(local_type)

        year = item.get("year")
        # v3.13.100 修复（D13）：webfetch_data/*.json（人工保存的 API 响应）
        # 中记录缺 year 字段时 str(None)='None' → 记录进 "None" 年份桶并
        # 持久化，统计/按年查询全部失真。空年份直接丢弃该条（与
        # _merge_kzy_record 的 `if not yr: return 0` 口径一致）。
        if year is None or str(year).strip() == "":
            return None
        min_score = item.get("min")
        if min_score in ("-", "", None):
            min_score = None
        else:
            try:
                min_score = int(min_score)
            except (ValueError, TypeError):
                min_score = None

        min_section = item.get("min_section")
        if min_section in ("-", "", None, 0):
            min_section = None
        else:
            try:
                min_section = int(min_section)
            except (ValueError, TypeError):
                min_section = None

        spname = item.get("spname") or item.get("sp_name") or item.get("major_name") or ""
        school_name = item.get("name", "")
        source = item.get("source", "unknown")

        return {
            "name": school_name,
            "major_name": spname,
            "min": min_score,
            "min_section": min_section,
            "batch": item.get("local_batch_name", "") or item.get("batch", ""),
            "year": year,
            "category": category,
            "source": source,
        }

    def _lookup_rank(self, score_tables: Dict, year: str, category: str, score: Any) -> Optional[int]:
        if score is None or score == "" or score == "-" or score == 0:
            return None
        if not isinstance(score_tables, dict):
            return None
        try:
            score_str = str(int(float(score)))
        except (ValueError, TypeError):
            return None
        year_data = score_tables.get(year)
        if not year_data or not isinstance(year_data, dict):
            return None
        cat_data = year_data.get(category)
        if not cat_data or not isinstance(cat_data, dict):
            return None
        if score_str in cat_data:
            try:
                return int(cat_data[score_str])
            except (ValueError, TypeError):
                return None
        try:
            score_int = int(score_str)
            best_score = None
            best_diff = 999
            for s, _r in cat_data.items():
                try:
                    s_int = int(s)
                    diff = abs(s_int - score_int)
                    if diff < best_diff:
                        best_diff = diff
                        best_score = s
                        if diff == 0:
                            break
                except (ValueError, TypeError):
                    continue
            if best_score and best_diff <= 2:
                try:
                    return int(cat_data[best_score])
                except (ValueError, TypeError):
                    return None
        except (ValueError, TypeError):
            pass
        return None

    def _dedup_items(self, items: List[Dict]) -> List[Dict]:
        if not items or not isinstance(items, list):
            return []
        seen = set()
        result = []
        for item in items:
            if not isinstance(item, dict):
                continue
            key = item.get("id", "") or f"{item.get('name', '')}-{item.get('spname', '')}-{item.get('year', '')}-{item.get('sg_name', '')}"
            if key not in seen:
                seen.add(key)
                result.append(item)
        return result

    def _stats_major_toudang(self, mt: Dict) -> Dict[str, Any]:
        stats = {"total": 0, "schools": set(), "with_rank": 0, "by_year_cat": {}}
        if not isinstance(mt, dict):
            return stats
        for year, year_data in mt.items():
            if not isinstance(year_data, dict):
                continue
            for cat, items in year_data.items():
                if not isinstance(items, list):
                    continue
                stats["total"] += len(items)
                stats["by_year_cat"][(year, cat)] = len(items)
                for item in items:
                    if isinstance(item, dict):
                        stats["schools"].add(item.get("name", ""))
                        if item.get("min_section") not in (None, "", 0):
                            stats["with_rank"] += 1
        return stats

    def _scan_webfetch_files(self, webfetch_dir) -> List[tuple]:

        result = []
        seen_paths = set()
        skip_patterns = ("progress", "test", "curl", "probe", "logic", "signsafe", "filter_config", "login", "school_code", "school_list", "school_name", "schools_flat", "found_static", "api_logic")
        dirs_to_scan = [webfetch_dir]

        project_webfetch = APP_DIR / "webfetch_data"
        if project_webfetch != webfetch_dir:
            dirs_to_scan.append(project_webfetch)
        for d in dirs_to_scan:
            if not d.exists():
                continue
            for filepath in sorted(d.glob("*.json")):
                if str(filepath) in seen_paths:
                    continue
                seen_paths.add(str(filepath))
                name = filepath.name.lower()
                if any(p in name for p in skip_patterns):
                    continue
                year_match = re.search(r"(20\d{2})", filepath.stem)
                year_label = year_match.group(1) if year_match else ""
                result.append((str(filepath), year_label))
        return result

    def _load_scores_file(self, filepath: str) -> List[Dict]:
        try:
            with open(filepath, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
            elif isinstance(data, dict):
                d = data.get("data")
                if isinstance(d, dict):
                    return d.get("item", d.get("list", d.get("newsdata", [])))
                elif isinstance(d, list):
                    return d
            return []
        except (json.JSONDecodeError, OSError, UnicodeDecodeError, ValueError) as e:
            self._log(f"加载文件失败 {filepath}: {e}")
            return []

    def integrate_data(self) -> Dict[str, Any]:
        self._log("开始整合数据到 builtin_data.json...")

        # v3.13.100 修复（D3 数据覆盖丢失）：基线源必须与 phase1/落盘目标一致。
        # phase1 优先读 USER_DATA_DIR/builtin_data.json（累积最新数据）爬取合并
        # 后写回 USER_DATA_DIR；旧写法此处却读 DATA_FILE（APP_DIR 只读打包内置
        # 旧数据，不含 phase1 增量），合并 webfetch 后 _safe_save_builtin 整体
        # 覆盖 USER_DATA_DIR/builtin_data.json → phase1 刚写入的全部增量丢失。
        # 现改为与 phase1 完全一致：USER_DATA_DIR 优先、回退 DATA_FILE。
        try:
            user_data_file = USER_DATA_DIR / "builtin_data.json"
            load_path = str(user_data_file) if user_data_file.exists() else DATA_FILE
            if _HAS_ORJSON:
                with open(load_path, "rb") as f:
                    raw = f.read()
                # v3.13.100 修复（BOM 不对称）：orjson 拒绝 BOM；旧数据可能由
                # persistence 等写入方留下 BOM（utf-8-sig），加载前统一剥除，
                # 与 data_loader.load_builtin_data 的示范做法一致。
                if raw.startswith(b"\xef\xbb\xbf"):
                    raw = raw[3:]
                builtin = orjson.loads(raw)
            else:
                with open(load_path, "r", encoding="utf-8-sig") as f:
                    builtin = json.load(f)
            self._log(f"基线数据: {load_path}")
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
            self._log(f"加载内置数据失败: {e}")
            return {"added_records": 0, "total_records": 0, "schools_by_year": {}, "category_by_year": {}, "file_size_mb": 0, "canceled": False, "error": str(e)}

        if not isinstance(builtin, dict):
            return {"added_records": 0, "total_records": 0, "schools_by_year": {}, "category_by_year": {}, "file_size_mb": 0, "canceled": False, "error": "数据格式异常"}

        score_tables_hlj = builtin.get("score_tables", {}).get("黑龙江", {})
        mt = builtin.setdefault("major_toudang", {}).setdefault("黑龙江", {})

        before_stats = self._stats_major_toudang(mt)
        self._log(f"补全前: {before_stats['total']} 条, {len(before_stats['schools'])} 所院校, 有位次 {before_stats['with_rank']} 条")

        webfetch_dir = USER_DATA_DIR / "webfetch_data"
        score_files = self._scan_webfetch_files(webfetch_dir)
        self._log(f"发现 {len(score_files)} 个候选数据文件")

        all_converted = {}
        stats = {"total": 0, "valid": 0, "invalid": 0, "files_used": 0}

        for idx, (filepath, _year_label) in enumerate(score_files):
            if self._canceled:
                break
            filename = os.path.basename(filepath)
            if self._progress_callback:
                self._progress_callback(idx + 1, len(score_files), f"整合文件 {filename}")

            items = self._load_scores_file(filepath)
            if not items:
                continue
            self._log(f"处理 {filename}: {len(items)} 条记录")
            stats["total"] += len(items)
            stats["files_used"] += 1

            for item in items:
                converted = self._convert_item(item)
                # v3.13.100 修复（D13 配套）：缺 year 的记录被 _convert_item
                # 丢弃（返回 None），此处按无效计数跳过，不再产生 "None" 年份桶。
                if converted is None:
                    stats["invalid"] += 1
                    continue
                if converted["min"] is not None:
                    year = str(converted["year"])
                    category = converted["category"]
                    if converted["min_section"] is None:
                        rank = self._lookup_rank(score_tables_hlj, year, category, converted["min"])
                        if rank is not None:
                            converted["min_section"] = rank
                    if converted["min_section"] is not None:
                        converted["ranks"] = {year: converted["min_section"]}
                    all_converted.setdefault(year, {}).setdefault(category, []).append(converted)
                    stats["valid"] += 1
                else:
                    stats["invalid"] += 1

        self._log(f"解析完成: 文件{stats['files_used']}个, 总{stats['total']}, 有效{stats['valid']}, 无效{stats['invalid']}")

        added = 0
        for year, year_data in all_converted.items():
            for category, items in year_data.items():
                existing = mt.get(year, {}).get(category, [])
                existing_keys = set()
                for e in existing:
                    key = (e.get("name", ""), e.get("major_name", ""), e.get("min", ""), e.get("batch", ""))
                    existing_keys.add(key)
                for item in items:
                    key = (item.get("name", ""), item.get("major_name", ""), item.get("min", ""), item.get("batch", ""))
                    if key not in existing_keys:
                        existing.append(item)
                        existing_keys.add(key)
                        added += 1
                mt.setdefault(year, {})[category] = existing

        self._log(f"新增 {added} 条专业分数数据")

        after_stats = self._stats_major_toudang(mt)
        self._log(f"补全后: {after_stats['total']} 条, {len(after_stats['schools'])} 所院校, 有位次 {after_stats['with_rank']} 条")

        delta_by_year_cat = {}
        all_keys = set(after_stats["by_year_cat"].keys()) | set(before_stats["by_year_cat"].keys())
        for year, cat in all_keys:
            before = before_stats["by_year_cat"].get((year, cat), 0)
            after = after_stats["by_year_cat"].get((year, cat), 0)
            if after != before:
                delta_by_year_cat[f"{year}_{cat}"] = {"before": before, "after": after, "delta": after - before}

        self._log("整合后 major_toudang 统计:")
        total = 0
        schools_by_year = {}
        category_by_year = {}
        for year, year_data in mt.items():
            schools_by_year[year] = set()
            category_by_year[year] = {}
            for cat, items in year_data.items():
                has_rank = sum(1 for i in items if i.get("min_section") is not None and i.get("min_section") != 0)
                total += len(items)
                category_by_year[year][cat] = len(items)
                for item in items:
                    schools_by_year[year].add(item.get("name", ""))
                self._log(f"  {year} {cat}: {len(items)} 条, 有位次: {has_rank}")
            self._log(f"  {year} 院校数: {len(schools_by_year[year])}")
        self._log(f"  总计: {total} 条")

        self._safe_save_builtin(builtin)
        size = os.path.getsize(self.builtin_file)
        self._log(f"文件大小: {size / 1024 / 1024:.1f} MB")

        return {
            "added_records": added,
            "total_records": total,
            "schools_by_year": {k: len(v) for k, v in schools_by_year.items()},
            "category_by_year": category_by_year,
            "file_size_mb": size / 1024 / 1024,
            "canceled": self._canceled,
            "files_used": stats["files_used"],
            "before_total": before_stats["total"],
            "before_schools": len(before_stats["schools"]),
            "before_with_rank": before_stats["with_rank"],
            "after_total": after_stats["total"],
            "after_schools": len(after_stats["schools"]),
            "after_with_rank": after_stats["with_rank"],
            "delta_by_year_cat": delta_by_year_cat,
        }

    def _save_update_history(self, result: Dict[str, Any]):

        history_dir = USER_DATA_DIR / "update_history"
        history_dir.mkdir(parents=True, exist_ok=True)
        history_file = history_dir / "update_history.json"
        history = []
        if history_file.exists():
            try:
                with open(history_file, "r", encoding="utf-8-sig") as f:
                    history = json.load(f)
                if not isinstance(history, list):
                    history = []
            except (json.JSONDecodeError, OSError):
                history = []
        integrate = result.get("integrate_result", {})
        crawl_results = result.get("crawl_results", [])
        crawl_summary = []
        for r in crawl_results:
            src = r.get("source", "")
            crawl_summary.append(
                {
                    "source": src,
                    "year": r.get("year", ""),
                    "school_count": r.get("school_count", 0),
                    "school_score_count": r.get("school_score_count", 0),
                    "major_score_count": r.get("major_score_count", 0),
                }
            )
        update_record = {
            "timestamp": result.get("timestamp", datetime.now().isoformat()),
            "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "sources": result.get("sources", []),
            "canceled": result.get("canceled", False),
            "crawl_summary": crawl_summary,
            "integrate": {
                "added_records": integrate.get("added_records", 0),
                "total_records": integrate.get("total_records", 0),
                "before_total": integrate.get("before_total", 0),
                "after_total": integrate.get("after_total", 0),
                "before_schools": integrate.get("before_schools", 0),
                "after_schools": integrate.get("after_schools", 0),
                "before_with_rank": integrate.get("before_with_rank", 0),
                "after_with_rank": integrate.get("after_with_rank", 0),
                "file_size_mb": integrate.get("file_size_mb", 0),
            },
            "verify_summary": result.get("verify_summary", {}),
        }
        history.insert(0, update_record)
        history = history[:50]
        try:
            with open(history_file, "w", encoding="utf-8") as f:
                json.dump(history, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self._log(f"保存更新历史失败: {e}")

    def get_update_history(self) -> List[Dict[str, Any]]:

        history_file = USER_DATA_DIR / "update_history" / "update_history.json"
        if not history_file.exists():
            return []
        try:
            with open(history_file, "r", encoding="utf-8-sig") as f:
                history = json.load(f)
                return history if isinstance(history, list) else []
        except (json.JSONDecodeError, OSError):
            return []

    def _get_existing_schools_by_year(self, mt: dict) -> Dict[str, set]:
        result = {}
        for year, year_data in mt.items():
            if not isinstance(year_data, dict):
                continue
            schools = set()
            for cat_items in year_data.values():
                if isinstance(cat_items, list):
                    for item in cat_items:
                        if isinstance(item, dict) and item.get("name"):
                            schools.add(item["name"])
            if schools:
                result[year] = schools
        return result

    def run_full_update(self, sources: Optional[List[str]] = None) -> Dict[str, Any]:
        self._canceled = False
        if sources is None:
            sources = ["kzhiyuan.com", "gaokao.cn"]
        self._log(f"=== 开始联网数据更新 (数据源: {', '.join(sources)}) ===")
        self._log(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        crawl_results = []
        all_years = _CRAWL_YEARS_FULL
        if "kzhiyuan.com" in sources:
            crawl_results = self._run_full_update_phase1(all_years)
        verify_summary = {"verified": 0, "mismatch": 0, "failed": 0}
        if "gaokao.cn" in sources and not self._canceled:
            verify_summary = self._run_full_update_phase2()
        if not self._canceled:
            integrate_result = self.integrate_data()
        else:
            integrate_result = {"canceled": True}
        final_result = {
            "sources": sources,
            "crawl_results": crawl_results,
            "integrate_result": integrate_result,
            "verify_summary": verify_summary,
            "canceled": self._canceled,
            "timestamp": datetime.now().isoformat(),
            "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        if not self._canceled:
            self._save_update_history(final_result)
        self._log(f"完成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        self._log("=== 联网数据更新完成 ===")
        return final_result

    def _run_full_update_phase1(self, all_years):
        crawl_results = []
        self._log("[kzhiyuan.com] 开始抓取分数线数据...")

        # 优先从 USER_DATA_DIR 加载（联网更新后数据落盘于此），回退到 self.builtin_file
        # 与 _run_full_update_phase2 保持一致，避免每次都从旧数据开始
        try:
            user_data_file = USER_DATA_DIR / "builtin_data.json"
            load_path = str(user_data_file) if user_data_file.exists() else self.builtin_file
            with open(load_path, "r", encoding="utf-8-sig") as f:
                builtin = json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            self._log(f"数据文件解析失败: {e}")
            builtin = {}
        except (FileNotFoundError, PermissionError) as e:
            self._log(f"数据文件访问失败: {e}")
            builtin = {}
        # v3.13.100 修复（D14）：builtin_data.json 被外部写坏成 list/str 时，
        # 下方 builtin.get(...) 链式调用直接 AttributeError 使 phase1 崩溃。
        # 与 _load_builtin_dict 的 isinstance 防护对齐。
        if not isinstance(builtin, dict):
            self._log(f"数据文件顶层结构异常（{type(builtin).__name__}），按空数据继续")
            builtin = {}

        school_db = builtin.get("school_database", {}).get("all", [])
        existing_mt = builtin.get("major_toudang", {}).setdefault("黑龙江", {})

        schools_by_year = self._get_existing_schools_by_year(existing_mt)
        all_existing = set()
        for s in schools_by_year.values():
            all_existing |= s

        kzy_code_cache = {}
        crawl_cache = {}
        total_records = 0

        try:
            opener = self._new_kzy_session()
        except Exception as e:
            self._log(f"kzy会话建立失败: {str(e)[:60]}")
            opener = None

        # Step 1: 优先更新最新年份 — 对已有院校补缺失年份
        self._log("[Step 1] 优先更新最新年份数据 (2026→2020)...")
        missing_by_year = {}
        year_strs = [str(y) for y in all_years]
        for i, year_str in enumerate(year_strs):
            if i + 1 < len(year_strs):
                prev_year_str = year_strs[i + 1]
                prev_schools = schools_by_year.get(prev_year_str, set())
                cur_schools = schools_by_year.get(year_str, set())
                missing = list((prev_schools - cur_schools) - {""})
                if missing:
                    missing_by_year[year_str] = missing
                    self._log(f"  {year_str}年缺失(相比{prev_year_str}年): {len(missing)}所院校")

        step1_total = sum(len(v) for v in missing_by_year.values())
        task_idx = 0

        if step1_total == 0:
            self._log("  所有年份已是最新，无需补充")
        else:
            for year_str in year_strs:
                missing = missing_by_year.get(year_str, [])
                if not missing:
                    continue
                self._log(f"  补充{year_str}年 {len(missing)}所院校数据...")
                for school_name in missing:
                    if self._canceled:
                        break
                    task_idx += 1
                    if self._progress_callback:
                        self._progress_callback(task_idx, step1_total, f"补充{year_str} {school_name} ({task_idx}/{step1_total})")

                    kzy_code = kzy_code_cache.get(school_name)
                    if not kzy_code and opener:
                        try:
                            kzy_code = self._search_kzy_code_v2(opener, school_name)
                        except Exception as e:
                            self._log(f"  搜索院校代码失败 {school_name}: {str(e)[:80]}")
                            kzy_code = None
                        if kzy_code:
                            kzy_code_cache[school_name] = kzy_code
                        else:
                            continue

                    if kzy_code and opener:
                        try:
                            records = self._crawl_school_v2(opener, kzy_code, school_name)
                            if records:
                                crawl_cache[school_name] = records
                                total_records += len(records)
                        except Exception as e:
                            self._log(f"  爬取院校数据失败 {school_name}: {str(e)[:80]}")

                if self._canceled:
                    break

            self._log(f"  Step1完成: {total_records}条记录")

        # Step 2: 补未覆盖的本科+专科院校
        no_data_count = 0
        new_schools = []
        if not self._canceled:
            self._log("[Step 2] 补充未覆盖的本科+专科院校...")
            for s in school_db:
                if not isinstance(s, dict):
                    continue
                name = s.get("name", "")
                if name not in all_existing:
                    new_schools.append(name)

            self._log(f"  未覆盖院校: {len(new_schools)}所")

            step2_records = 0
            for school_name in new_schools:
                if self._canceled:
                    break
                task_idx += 1
                if self._progress_callback:
                    self._progress_callback(task_idx, step1_total + len(new_schools), f"探测未覆盖 {school_name} ({task_idx}/{step1_total + len(new_schools)})")

                kzy_code = kzy_code_cache.get(school_name)
                if not kzy_code and opener:
                    try:
                        kzy_code = self._search_kzy_code_v2(opener, school_name)
                    except Exception as e:
                        self._log(f"  搜索院校代码失败 {school_name}: {str(e)[:80]}")
                        kzy_code = None
                    if kzy_code:
                        kzy_code_cache[school_name] = kzy_code
                    else:
                        continue

                if kzy_code and opener:
                    try:
                        has = self._probe_has_data_v2(opener, kzy_code)
                    except Exception as e:
                        self._log(f"  探测院校数据失败 {school_name}: {str(e)[:80]}")
                        has = False
                    if not has:
                        no_data_count += 1
                        continue

                    try:
                        records = self._crawl_school_v2(opener, kzy_code, school_name)
                        if records:
                            crawl_cache[school_name] = records
                            step2_records += len(records)
                            total_records += len(records)
                    except Exception as e:
                        self._log(f"  爬取院校数据失败 {school_name}: {str(e)[:80]}")

            self._log(f"  Step2完成: {no_data_count}所无黑龙江数据, {step2_records}条记录")

        crawl_results.append(
            {
                "source": "kzhiyuan.com",
                "year": ", ".join(str(y) for y in all_years),
                "school_count": len(kzy_code_cache),
                "step1_supplemented": step1_total,
                "step2_uncovered_count": len(new_schools) if not self._canceled else 0,
                "step2_no_data": no_data_count if not self._canceled else 0,
                "total_records": total_records,
                "canceled": self._canceled,
            }
        )
        self._log(f"[kzhiyuan.com] 抓取完成: {len(kzy_code_cache)}所院校, {total_records}条记录")

        if crawl_cache:
            tg_a, mt_u = self._merge_crawl_to_builtin(builtin, crawl_cache)
            self._log(f"  合并: toudang_groups+{tg_a}, 位次填充+{mt_u}")

        if save_builtin_data(builtin, compact=True):
            self._log("  已保存到用户数据目录")
        else:
            self._log("  保存失败！")
        return crawl_results

    def _run_full_update_phase2(self):
        self._log("[gaokao.cn] 开始验证校验...")

        try:
            output_file = USER_DATA_DIR / "builtin_data.json"
            if not output_file.exists():
                output_file = self.builtin_file
            with open(output_file, "r", encoding="utf-8-sig") as f:
                builtin = json.load(f)
        except Exception:
            builtin = {}

        mt = builtin.get("major_toudang", {}).get("黑龙江", {})
        verified_count = 0
        mismatch_count = 0
        failed_count = 0
        sample_schools = list(
            {item.get("name", "") for year_data in mt.values() if isinstance(year_data, dict) for cat_items in year_data.values() if isinstance(cat_items, list) for item in cat_items if isinstance(item, dict)}
        )[:30]

        for idx, school_name in enumerate(sample_schools):
            if self._canceled:
                break
            if self._progress_callback:
                self._progress_callback(idx + 1, len(sample_schools), f"gaokao.cn 验证 {school_name} ({idx + 1}/{len(sample_schools)})")

            for year_str in ["2025", "2026"]:
                for category in ["物理类", "历史类"]:
                    items = mt.get(year_str, {}).get(category, [])
                    school_items = [i for i in items if isinstance(i, dict) and i.get("name") == school_name and i.get("major_name") == "院校分数线"]
                    if not school_items:
                        continue
                    item = school_items[0]
                    min_val = item.get("min")
                    try:
                        min_val = int(min_val) if min_val is not None else None
                    except (TypeError, ValueError):
                        min_val = None
                    result = self.verify_with_gaokao_cn(school_name, int(year_str), category, min_val, item.get("min_section"))
                    if result.get("verified"):
                        verified_count += 1
                        if result.get("score_match") is False:
                            mismatch_count += 1
                            self._log(f"  ⚠ {school_name} {year_str}{category}: 快志愿={result['kzy_min']}, 掌上高考={result['gaokao_min']}")
                    else:
                        failed_count += 1
                    break
                break

        verify_summary = {
            "verified": verified_count,
            "mismatch": mismatch_count,
            "failed": failed_count,
            "total_checked": len(sample_schools),
        }
        self._log(f"[gaokao.cn] 验证完成: {verified_count}一致, {mismatch_count}不一致, {failed_count}未找到")
        return verify_summary

    def _load_builtin_dict(self):
        """读取内置数据文件，返回 dict；读取失败或格式异常时返回 None。

        优先从 USER_DATA_DIR 加载（联网更新后数据落盘于此），回退到 self.builtin_file。
        与 _run_full_update_phase2 保持一致，避免每次都从旧数据开始。

        与 _load_builtin() 的区别：本方法用 None 表示失败，便于调用方自行决定
        是中止（return {'error': ...}）还是降级为空数据继续跑。
        """
        try:
            user_data_file = USER_DATA_DIR / "builtin_data.json"
            load_path = str(user_data_file) if user_data_file.exists() else self.builtin_file
            with open(load_path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            self._log(f"加载数据失败: {e}")
            return None
        if not isinstance(data, dict):
            self._log(f"内置数据格式异常（非字典）: {type(data).__name__}")
            return None
        return data

    def _load_builtin(self):
        try:
            user_data_file = USER_DATA_DIR / "builtin_data.json"
            load_path = str(user_data_file) if user_data_file.exists() else self.builtin_file
            with open(load_path, "r", encoding="utf-8-sig") as f:
                return json.load(f)
        except Exception as e:
            self._log(f"加载数据失败: {e}")
            return {"error": str(e)}

    def _load_json_cache(self, name):
        cache_dir = USER_DATA_DIR / "probe_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / f"{name}.json"
        if cache_file.exists():
            try:
                return json.loads(cache_file.read_text(encoding="utf-8-sig"))
            except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
                self._log(f"缓存加载失败({name}): {e}")
        return {}

    def _save_json_cache(self, name, data):
        cache_dir = USER_DATA_DIR / "probe_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / f"{name}.json"
        try:
            cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError as e:
            self._log(f"缓存保存失败({name}): {e}")

    def _load_probe_cache(self):
        return self._load_json_cache("supplement_probe")

    def _save_probe_cache(self, probe):
        self._save_json_cache("supplement_probe", probe)

    def _load_crawl_cache(self):
        return self._load_json_cache("supplement_crawl")

    def _save_crawl_cache(self, cache):
        self._save_json_cache("supplement_crawl", cache)

    def _safe_save_builtin(self, builtin):
        if save_builtin_data(builtin, compact=True):
            self._log("  安全保存builtin_data成功")
        else:
            self._log("保存builtin_data失败！")

    @staticmethod
    def _parse_score_value(val, treat_zero_as_none: bool = False):
        """把任意形态的分数/位次解析为 int；无法解析时返回 None。

        ⚠️ ``treat_zero_as_none`` 只认**整数 0**，字符串 ``'0'`` 一律解析为 0。
        这是既有语义（`tests/test_data_updater.py::test_zero_string_returns_zero`
        与 `tests/test_data_updater_v31329.py::test_parse_section_value_treats_zero_as_none`
        双重锁定），用于区分「官方明确填 0」与「字段缺失」两种状态。

        v3.13.74 曾试图把 ``'0'`` 也判为缺失（源侧常用 ``'0'`` 标记无位次），
        但那样会让位次 0 的记录在合并时被当成"无数据"丢掉 —— 实测触发上述两条
        测试失败。**此处保留原语义，并把原因写进 docstring，避免后人重复这个改动。**
        """
        if val is None or val in ("-", ""):
            return None
        if treat_zero_as_none and val == 0:
            return None
        try:
            return int(float(val))
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _parse_section_value(val):
        """与 ``_parse_score_value`` 同逻辑，仅位次把 0 视为缺失。

        v3.13.74：此处原写成 ``DataUpdater._parse_score_value`` —— 类名硬编码。
        拆分为 Mixin 后 ``DataUpdater`` 不再是本 Mixin 的词法作用域内的名字，
        直接写会因类尚未定义而 NameError；改为引用宿主 Mixin 自身类名，
        既不依赖继承顺序，也让子类 override 仍可生效。
        """
        return CoreMixin._parse_score_value(val, treat_zero_as_none=True)

    def _get_covered_schools(self, builtin, province=DEFAULT_PROVINCE):
        covered = set()
        for key in ["toudang_groups", "major_toudang"]:
            for yd in builtin.get(key, {}).get(province, {}).values():
                if not isinstance(yd, dict):
                    continue
                for entries in yd.values():
                    if not isinstance(entries, list):
                        continue
                    for e in entries:
                        if isinstance(e, dict) and e.get("name"):
                            covered.add(e["name"])
        return covered

    @staticmethod
    def _normalize_category(raw):
        from .utils import normalize_category

        return normalize_category(raw)

    def _dedup_append(self, entries, rec, key_fields=("name", "major_name", "min", "batch"), update_section=True):
        key = tuple(rec.get(k, "" if k != "min" else 0) for k in key_fields)
        for e in entries:
            if isinstance(e, dict):
                ek = tuple(e.get(k, "" if k != "min" else 0) for k in key_fields)
                if ek == key:
                    if update_section and rec.get("min_section") and not e.get("min_section"):
                        e["min_section"] = rec["min_section"]
                    return False
        entries.append(rec)
        return True

    def _dedup_append_nested(self, data, year, category, rec, key_fields=("name", "major_name", "min", "batch")):
        entries = data.setdefault(str(year), {}).setdefault(category, [])
        return self._dedup_append(entries, rec, key_fields=key_fields)

    def _merge_kzy_record(self, mt_prov, tg_prov, rec, mt_dedup, tg_dedup):
        """将一条 kzhiyuan 记录去重并入 major_toudang / toudang_groups。

        使用持久化集合（mt_dedup/tg_dedup）做 O(1) 判重，消除原 ``any()`` 线性扫描的
        O(n²) 开销。调用方须在进入循环前用 :meth:`_seed_dedup_caches` 初始化缓存（覆盖已有数据）。
        返回新增的 major_toudang 条数（0 或 1）。
        """
        yr = str(rec.get("year", ""))
        cat = rec.get("category", "物理类")
        if not yr or rec.get("min") is None:
            return 0
        added = 0

        mt_list = mt_prov.setdefault(yr, {}).setdefault(cat, [])
        mt_key = (rec.get("name", ""), rec.get("major_name", ""), rec.get("min"), rec.get("batch", ""))
        mt_dk = mt_dedup.setdefault((yr, cat), set())
        if mt_key not in mt_dk:
            mt_list.append(rec)
            mt_dk.add(mt_key)
            added += 1

        tg_list = tg_prov.setdefault(yr, {}).setdefault(cat, [])
        tg_key = (rec.get("name", ""), rec.get("min"))
        tg_dk = tg_dedup.setdefault((yr, cat), set())
        if tg_key not in tg_dk:
            tg_list.append({k: rec.get(k) for k in ("name", "min", "min_section", "batch", "source", "province", "category")})
            tg_list[-1]["year"] = yr
            tg_dk.add(tg_key)
        return added

    @staticmethod
    def _seed_dedup_caches(mt_prov, tg_prov):
        """从已有数据构建去重集合缓存（覆盖所有年份/科类），供 O(1) 判重复用。

        返回 ``(mt_dedup, tg_dedup)``：键为 ``(year, category)``，值为已存在记录的去重键集合。
        与原 ``any()``/集合推导式逐次重建相比，缓存只需构建一次，后续每次判重为 O(1)。
        """
        mt_dedup: dict = {}
        tg_dedup: dict = {}
        for yr, yd in mt_prov.items():
            if not isinstance(yd, dict):
                # 非常规结构：仍建立空缓存键，避免后续合并时漏判重复
                mt_dedup[(yr, "物理类")] = set()
                mt_dedup[(yr, "历史类")] = set()
                continue
            for c, entries in yd.items():
                if not isinstance(entries, list):
                    mt_dedup[(yr, c)] = set()
                    continue
                s = set()
                for e in entries:
                    if isinstance(e, dict):
                        s.add((e.get("name", ""), e.get("major_name", ""), e.get("min"), e.get("batch", "")))
                mt_dedup[(yr, c)] = s
        for yr, yd in tg_prov.items():
            if not isinstance(yd, dict):
                tg_dedup[(yr, "物理类")] = set()
                tg_dedup[(yr, "历史类")] = set()
                continue
            for c, entries in yd.items():
                if not isinstance(entries, list):
                    tg_dedup[(yr, c)] = set()
                    continue
                s = set()
                for e in entries:
                    if isinstance(e, dict):
                        s.add((e.get("name", ""), str(e.get("min", ""))))
                tg_dedup[(yr, c)] = s
        return mt_dedup, tg_dedup

    def _append_eol_special_mt(self, mt, mt_dedup, yr, norm_cat, name, sp, ms, mr, batch):
        """构建 eol 专业级记录并去重并入 major_toudang（O(1) 持久化判重）。

        消除 eol_supplement 与 kzhiyuan_supplement 中两处 ~99% 相同代码的重复。
        调用方已初始化 ``mt_dedup``。返回是否新增（True 表示新增一条）。
        """
        rec = {
            "name": name,
            "major_name": sp,
            "min": ms,
            "min_section": mr,
            "batch": batch,
            "year": yr,
            "category": norm_cat,
            "province": "黑龙江",
            "source": "eol_special",
        }
        if ms is not None:
            rec["scores"] = {yr: ms}
        if mr is not None:
            rec["ranks"] = {yr: mr}
        mt_entry = mt.setdefault(yr, {}).setdefault(norm_cat, [])
        dup_key = (name, sp, str(ms), batch)
        dk_set = mt_dedup.setdefault((yr, norm_cat), set())
        if dup_key not in dk_set:
            mt_entry.append(rec)
            dk_set.add(dup_key)
            return True
        return False

    def _append_dedup_tg(self, tg_entry, tg_rec, tg_dedup, cache_key):
        """将已构建的 toudang_groups 记录去重追加（O(1) 持久化判重）。

        ``tg_rec`` 由调用方构建（不同来源字段略有差异）。消除 eol 院校级与
        kzhiyuan eol 院校级两处 toudang_groups 追加代码的重复。返回是否新增。
        去重键对分数做 str() 归一，确保 600 与 '600' 判为同一条。
        """
        dk_set = tg_dedup.setdefault(cache_key, set())
        tg_key = (tg_rec.get("name", ""), str(tg_rec.get("min", "")))
        if tg_key not in dk_set:
            tg_entry.append(tg_rec)
            dk_set.add(tg_key)
            return True
        return False

    def _count_school_levels(self, builtin):
        sdb = builtin.get("school_database", {}).get("all", [])
        if not isinstance(sdb, list):
            return 0, 0
        bk = sum(1 for s in sdb if isinstance(s, dict) and s.get("level") == "本科")
        zk = sum(1 for s in sdb if isinstance(s, dict) and s.get("level") != "本科")
        return bk, zk

    def _log_coverage(self, builtin, province=DEFAULT_PROVINCE):
        bk_c, zk_c = self._count_coverage(builtin, province)
        bk_t, zk_t = self._count_school_levels(builtin)
        self._log(f"覆盖: 本科{bk_c}/{bk_t}, 专科{zk_c}/{zk_t}")
        return bk_c, zk_c, bk_t, zk_t

    def _merge_crawl_to_builtin(self, builtin, crawl_cache):
        tg = builtin.setdefault("toudang_groups", {}).setdefault("黑龙江", {})
        mt = builtin.setdefault("major_toudang", {}).setdefault("黑龙江", {})
        tg_dedup = {}
        for yr, yd in tg.items():
            if not isinstance(yd, dict):
                continue
            for c, entries in yd.items():
                if not isinstance(entries, list):
                    continue
                s = set()
                for e in entries:
                    if isinstance(e, dict):
                        s.add((e.get("name", ""), e.get("batch", ""), e.get("min", 0)))
                tg_dedup[(yr, c)] = s
        tg_added = 0
        for _sn, recs in crawl_cache.items():
            for r in recs:
                y = str(r.get("year", ""))
                c = r.get("category", "物理类")
                if not y or r.get("min") is None:
                    continue
                ex = tg.setdefault(y, {}).setdefault(c, [])
                key = (r.get("name", ""), r.get("batch", ""), r.get("min", 0))
                dk = tg_dedup.setdefault((y, c), set())
                if key in dk:
                    if r.get("min_section"):
                        for e in ex:
                            if isinstance(e, dict) and (e.get("name", ""), e.get("batch", ""), e.get("min", 0)) == key:
                                if not e.get("min_section"):
                                    e["min_section"] = r["min_section"]
                                break
                else:
                    ex.append(r)
                    dk.add(key)
                    tg_added += 1
        self._log(f"  合并到toudang_groups: +{tg_added}条")
        mt_updated = 0
        tg_by_syc = {}
        for yr, yd in tg.items():
            if not isinstance(yd, dict):
                continue
            for cat, entries in yd.items():
                if not isinstance(entries, list):
                    continue
                for e in entries:
                    if not isinstance(e, dict):
                        continue
                    ms = e.get("min_section")
                    if ms:
                        key = (e.get("name", ""), yr, cat)
                        if key not in tg_by_syc:
                            tg_by_syc[key] = []
                        tg_by_syc[key].append((e.get("batch", ""), e.get("min", 0), ms))
        for yr, yd in mt.items():
            if not isinstance(yd, dict):
                continue
            for cat, entries in yd.items():
                if not isinstance(entries, list):
                    continue
                for e in entries:
                    if not isinstance(e, dict):
                        continue
                    if e.get("min_section"):
                        continue
                    sn = e.get("name", "")
                    major = e.get("major_name", "")
                    if not major or not major.strip():
                        continue
                    key = (sn, yr, cat)
                    if key not in tg_by_syc:
                        continue
                    bt = e.get("batch", "")
                    mv = e.get("min", 0)
                    found = False
                    for tbt, tmv, tms in tg_by_syc[key]:
                        if bt and tbt and bt == tbt and mv == tmv:
                            e["min_section"] = tms
                            mt_updated += 1
                            found = True
                            break
                    if not found:
                        for _tbt, tmv, tms in tg_by_syc[key]:
                            if mv == tmv:
                                e["min_section"] = tms
                                mt_updated += 1
                                found = True
                                break
                    if not found:
                        best = min(tg_by_syc[key], key=lambda x: x[1])
                        e["min_section"] = best[2]
                        mt_updated += 1
        self._log(f"  位次填充major_toudang: {mt_updated}条")
        return tg_added, mt_updated

    def _count_coverage(self, builtin, province=DEFAULT_PROVINCE):
        covered = set()
        for key in ["toudang_groups", "major_toudang"]:
            for yd in builtin.get(key, {}).get(province, {}).values():
                if not isinstance(yd, dict):
                    continue
                for entries in yd.values():
                    if not isinstance(entries, list):
                        continue
                    for e in entries:
                        if isinstance(e, dict) and e.get("name"):
                            covered.add(e["name"])
        sdb = builtin.get("school_database", {}).get("all", [])
        bk_c = sum(1 for s in sdb if isinstance(s, dict) and s.get("level") == "本科" and s.get("name") in covered)
        zk_c = sum(1 for s in sdb if isinstance(s, dict) and s.get("level") == "专科" and s.get("name") in covered)
        return bk_c, zk_c

    def fetch_gaokao_cn_supplement(self, years: Optional[List[int]] = None, categories: Optional[List[str]] = None) -> Dict[str, Any]:
        """从gaokao.cn API获取未覆盖院校的专业分数线数据。

        gaokao.cn专业分数线API:
          https://api.eol.cn/gkcx/api/?access_token=&signsafe=&local_province_id={HLJ_PROVINCE_ID}
            &uri=apidata/api/gk/score/special&year={year}&page={page}&size=20
            &local_type_name={category}

        注意: size参数最大20，超过20会返回空数据。API有频率限制，需适当延时。

        Args:
            years: 要获取的年份列表，默认[2026, 2025, 2024]
            categories: 科类列表，默认["物理类", "历史类"]

        Returns:
            补全结果统计
        """
        self._canceled = False
        if years is None:
            years = [2026, 2025, 2024]
        if categories is None:
            categories = ["物理类", "历史类"]

        self._log("=== 从gaokao.cn获取未覆盖院校数据 ===")

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {"error": "内置数据加载失败"}

        covered = self._get_covered_schools(builtin)
        sdb = builtin.get("school_database", {}).get("all", [])
        all_school_names = {s.get("name", "") for s in sdb if isinstance(s, dict)}
        uncovered = all_school_names - covered
        self._log(f"未覆盖院校: {len(uncovered)}所")

        if not uncovered:
            self._log("所有院校已覆盖!")
            return {"completed": True, "new_items": 0, "new_schools": 0}

        all_new_items, total_fetched = self._gaokao_cn_fetch_pages(years, categories, uncovered)

        if self._canceled:
            self._log("用户取消gaokao.cn数据获取")

        if not all_new_items:
            self._log("gaokao.cn无新数据")
            return {"new_items": 0, "new_schools": 0, "canceled": self._canceled}

        added, before = self._gaokao_cn_merge(builtin, uncovered, all_new_items)

        self._log(f"major_toudang: {before} -> {before + added} (+{added})")

        tg_a, mt_u = self._merge_crawl_to_builtin(builtin, {})
        self._safe_save_builtin(builtin)

        bk_c, zk_c, _, _ = self._log_coverage(builtin)

        return {
            "new_items": added,
            "new_schools": len({item.get("name", "") for item in all_new_items if item.get("name", "") in uncovered}),
            "total_fetched": total_fetched,
            "bk_covered": bk_c,
            "zk_covered": zk_c,
            "canceled": self._canceled,
        }

    def _gaokao_cn_fetch_pages(self, years, categories, uncovered):
        all_new_items = []
        total_fetched = 0

        for year in years:
            for category in categories:
                if self._canceled:
                    break
                self._log(f"{year}年 {category}:")
                page = 1
                combo_items = []
                # v3.13.100 修复（D5）：请求失败重试无上限且 page 不前进，
                # 网络长期不通时永久卡死在同一页（eol 模块 v3.13.76 修复过
                # 同型问题，此处是漏网点）。补连续失败计数，达 3 次跳过该组合。
                consecutive_errors = 0
                while not self._canceled:
                    req = urllib.request.Request(_eol_url("apidata/api/gk/score/special", year, page, _EOL_SPECIAL_PAGE_SIZE, category), headers=_EOL_HEADERS)
                    try:
                        with urllib.request.urlopen(req, timeout=30, context=_ctx) as resp:
                            raw = resp.read().decode("utf-8", errors="replace")
                        result = json.loads(raw)
                    except Exception as e:
                        consecutive_errors += 1
                        self._log(f"  请求失败({consecutive_errors}/3): {str(e)[:60]}")
                        if consecutive_errors >= 3:
                            self._log("  连续3次请求失败, 跳过该年份科类组合")
                            break
                        time.sleep(5)
                        continue
                    consecutive_errors = 0

                    if result.get("code") == _EOL_API_RATE_LIMIT:
                        self._log("  API限速, 等待30秒...")
                        time.sleep(30)
                        continue
                    if result.get("code") != "0000":
                        self._log(f"  API错误: {result.get('code')}")
                        break

                    api_data = result.get("data")
                    if isinstance(api_data, dict):
                        items = api_data.get("item", [])
                        total = api_data.get("numFound", 0)
                    elif isinstance(api_data, list) and len(api_data) > 0:
                        items = api_data
                        total = len(api_data)
                    else:
                        if page == 1:
                            self._log("  无数据")
                        break

                    if not isinstance(items, list):
                        items = []
                    items = [i for i in items if isinstance(i, dict)]

                    new_items = [item for item in items if item.get("name", "") in uncovered]
                    combo_items.extend(new_items)
                    total_fetched += len(items)

                    if page == 1:
                        self._log(f"  总记录: {total}, 未覆盖: {len(new_items)}/{len(items)}")
                    elif page % 100 == 0:
                        self._log(f"  第{page}页, 累计未覆盖: {len(combo_items)}")

                    if len(items) < _EOL_SPECIAL_PAGE_SIZE or page * _EOL_SPECIAL_PAGE_SIZE >= total:
                        break
                    page += 1
                    time.sleep(0.5)

                all_new_items.extend(combo_items)
                self._log(f"  {year}年{category}: 未覆盖{len(combo_items)}条")
                time.sleep(1)
        return all_new_items, total_fetched

    def _gaokao_cn_merge(self, builtin, uncovered, all_new_items):
        mt = builtin.setdefault("major_toudang", {}).setdefault("黑龙江", {})
        before = sum(len(entries) for yd in mt.values() if isinstance(yd, dict) for entries in yd.values() if isinstance(entries, list))

        mt_dedup = {}
        for yr, yd in mt.items():
            if not isinstance(yd, dict):
                continue
            for c, entries in yd.items():
                if not isinstance(entries, list):
                    continue
                s = set()
                for e in entries:
                    if isinstance(e, dict):
                        s.add((e.get("name", ""), e.get("major_name", ""), e.get("min", 0), e.get("batch", "")))
                mt_dedup[(yr, c)] = s

        added = 0
        for item in all_new_items:
            name = item.get("name", "").strip()
            if not name or name not in uncovered:
                continue
            local_type = item.get("local_type_name", "") or ""
            cat = self._normalize_category(local_type)
            yr = str(item.get("year", ""))
            min_score = item.get("min")
            if min_score in ("-", "", None):
                continue
            try:
                min_score = int(min_score)
            except (ValueError, TypeError):
                continue
            min_section = item.get("min_section")
            if min_section in ("-", "", None, 0):
                min_section = None
            else:
                try:
                    min_section = int(min_section)
                except (ValueError, TypeError):
                    min_section = None
            spname = item.get("spname", "") or ""
            batch = item.get("local_batch_name", "") or ""
            rec = {"name": name, "major_name": spname, "min": min_score, "min_section": min_section, "batch": batch, "year": yr, "category": cat, "source": "gaokao.cn"}
            ex = mt.setdefault(yr, {}).setdefault(cat, [])
            key = (name, spname, min_score, batch)
            dk_set = mt_dedup.setdefault((yr, cat), set())
            if key in dk_set:
                if min_section:
                    for e in ex:
                        if isinstance(e, dict) and (e.get("name"), e.get("major_name"), e.get("min"), e.get("batch")) == key:
                            if not e.get("min_section"):
                                e["min_section"] = min_section
                            break
            else:
                ex.append(rec)
                dk_set.add(key)
                added += 1
        return added, before

    @staticmethod
    def _rebuild_toudang_groups_from_mt(mt: dict, tg: dict, tg_dedup: dict) -> int:
        """从major_toudang数据重建toudang_groups中缺失的院校投档组记录。

        对每个(院校,年份,科类)取最低分专业作为投档线。
        """
        # 科类归一化：toudang_groups 要求带"类"后缀（综合类/物理类/历史类）
        def _norm_cat(cat: str) -> str:
            if not isinstance(cat, str):
                return "物理类"
            c = cat.strip()
            if c in ("综合",):
                return "综合类"
            if c in ("物理", "理科", "理工"):
                return "物理类"
            if c in ("历史", "文科", "文史"):
                return "历史类"
            # 已是标准形式
            if c in ("综合类", "物理类", "历史类"):
                return c
            # 兼容：含关键字者归一
            if "历史" in c or "文科" in c or "文史" in c:
                return "历史类"
            return "物理类"

        school_year_cat_best = {}
        for year in mt:
            if not isinstance(mt[year], dict):
                continue
            for cat in mt[year]:
                if not isinstance(mt[year][cat], list):
                    continue
                norm_cat = _norm_cat(cat)
                for r in mt[year][cat]:
                    if not isinstance(r, dict):
                        continue
                    name = r.get("name", "")
                    if not name:
                        continue
                    key = (name, year, norm_cat)
                    curr_min = r.get("min", 999)
                    if curr_min is None:
                        curr_min = 999
                    best_min = school_year_cat_best[key].get("min", 999) if key in school_year_cat_best else 999
                    if best_min is None:
                        best_min = 999
                    if key not in school_year_cat_best or curr_min < best_min:
                        school_year_cat_best[key] = r

        added = 0
        for (name, year, cat), best_rec in school_year_cat_best.items():
            norm_cat = _norm_cat(cat)
            if year not in tg:
                tg[year] = {}
            if norm_cat not in tg[year]:
                tg[year][norm_cat] = []

            existing = None
            for r in tg[year][norm_cat]:
                if isinstance(r, dict) and r.get("name") == name:
                    existing = r
                    break

            if not existing:
                tg_rec = {
                    "name": name,
                    "province": best_rec.get("province", "黑龙江"),
                    "local_type_name": norm_cat,
                    "min": best_rec.get("min"),
                    "min_section": best_rec.get("min_section"),
                    "batch": best_rec.get("batch", ""),
                }
                if best_rec.get("ranks"):
                    tg_rec["ranks"] = best_rec["ranks"]
                if best_rec.get("scores"):
                    tg_rec["scores"] = best_rec["scores"]
                elif best_rec.get("min"):
                    tg_rec["scores"] = {year: best_rec["min"]}
                for field in ("code", "city_name", "nature_name", "level"):
                    if best_rec.get(field):
                        tg_rec[field] = best_rec[field]
                if best_rec.get("f985") is not None:
                    tg_rec["f985"] = best_rec["f985"]
                if best_rec.get("f211") is not None:
                    tg_rec["f211"] = best_rec["f211"]

                tg[year][norm_cat].append(tg_rec)
                tgdup_key = (name, str(tg_rec.get("min", "")))
                tg_dk = tg_dedup.setdefault((year, norm_cat), set())
                tg_dk.add(tgdup_key)
                added += 1
            else:
                if not existing.get("min_section") and best_rec.get("min_section"):
                    existing["min_section"] = best_rec["min_section"]
                if not existing.get("ranks") and best_rec.get("ranks"):
                    existing["ranks"] = best_rec["ranks"]
                if not existing.get("city_name") and best_rec.get("city_name"):
                    existing["city_name"] = best_rec["city_name"]
                if not existing.get("nature_name") and best_rec.get("nature_name"):
                    existing["nature_name"] = best_rec["nature_name"]

        return added

    def get_data_status(self) -> Dict[str, Any]:
        """获取当前数据状态报告（含全国多省份）"""
        builtin = self._load_builtin_dict()
        if builtin is None:
            return {"error": "内置数据加载失败"}

        all_mt = builtin.get("major_toudang", {})
        all_tg = builtin.get("toudang_groups", {})

        mt = all_mt.get("黑龙江", {})
        total_records = 0
        schools = set()
        year_cat_counts = {}
        source_counts = {}

        for yr, cats in mt.items():
            year_cat_counts[yr] = {}
            if not isinstance(cats, dict):
                continue
            for cat, recs in cats.items():
                if not isinstance(recs, list):
                    continue
                count = len(recs)
                total_records += count
                year_cat_counts[yr][cat] = count
                for r in recs:
                    if isinstance(r, dict):
                        schools.add(r.get("name", ""))
                        src = r.get("source", "unknown")
                        source_counts[src] = source_counts.get(src, 0) + 1

        sdb = builtin.get("school_database", {}).get("all", [])
        sd_total = len(sdb) if isinstance(sdb, list) else 0
        # v3.13.57 口径统一：未覆盖判定改用 _get_covered_schools（toudang_groups + major_toudang），
        # 此前只用 major_toudang 的院校名，会虚报 10 所「未覆盖」（237 vs 244）。
        covered_names = self._get_covered_schools(builtin)
        missing_schools = [s for s in (sdb if isinstance(sdb, list) else []) if isinstance(s, dict) and s.get("name", "") not in covered_names]
        bk_missing = len([s for s in missing_schools if s.get("level") == "本科"])
        zk_missing = len([s for s in missing_schools if s.get("level") != "本科"])
        # 院校 ID 齐备度（v3.13.55 已全量校正/回填至 2896 所）：有 ID 者才可按校查询
        id_covered = sum(1 for s in (sdb if isinstance(sdb, list) else []) if isinstance(s, dict) and s.get("gaokao_school_id"))
        miss_queryable = sum(1 for s in missing_schools if s.get("gaokao_school_id"))
        miss_no_id = len(missing_schools) - miss_queryable

        tg = all_tg.get("黑龙江", {})
        tg_total = sum(len(recs) for yd in tg.values() if isinstance(yd, dict) for recs in yd.values() if isinstance(recs, list))

        province_stats = {}
        for prov_name in sorted(set(list(all_mt.keys()) + list(all_tg.keys()))):
            prov_mt = all_mt.get(prov_name, {})
            prov_tg = all_tg.get(prov_name, {})
            prov_mt_total = sum(len(recs) for yd in prov_mt.values() if isinstance(yd, dict) for recs in yd.values() if isinstance(recs, list))
            prov_tg_total = sum(len(recs) for yd in prov_tg.values() if isinstance(yd, dict) for recs in yd.values() if isinstance(recs, list))
            prov_years = sorted(yd.keys() if isinstance(yd, dict) else [] for yd in [prov_mt] if isinstance(prov_mt, dict))
            prov_years = sorted({y for y in prov_mt.keys() if isinstance(prov_mt.get(y), dict)})
            prov_cats = set()
            for yd in prov_mt.values():
                if isinstance(yd, dict):
                    prov_cats.update(yd.keys())
            province_stats[prov_name] = {
                "major_toudang": prov_mt_total,
                "toudang_groups": prov_tg_total,
                "years": prov_years,
                "categories": sorted(prov_cats),
            }

        national_mt_total = sum(len(recs) for prov_mt in all_mt.values() if isinstance(prov_mt, dict) for yd in prov_mt.values() if isinstance(yd, dict) for recs in yd.values() if isinstance(recs, list))
        national_tg_total = sum(len(recs) for prov_tg in all_tg.values() if isinstance(prov_tg, dict) for yd in prov_tg.values() if isinstance(yd, dict) for recs in yd.values() if isinstance(recs, list))

        return {
            "version": builtin.get("version", "?"),
            "total_records": total_records,
            "total_schools": len(schools),
            "school_db_total": sd_total,
            "missing_schools": len(missing_schools),
            "bk_missing": bk_missing,
            "zk_missing": zk_missing,
            "gaokao_id_covered": id_covered,
            "gaokao_id_missing": sd_total - id_covered,
            "missing_queryable": miss_queryable,
            "missing_no_id": miss_no_id,
            "toudang_groups_records": tg_total,
            "year_cat_counts": year_cat_counts,
            "source_counts": source_counts,
            "province_count": len(province_stats),
            "national_mt_total": national_mt_total,
            "national_tg_total": national_tg_total,
            "province_stats": province_stats,
        }
