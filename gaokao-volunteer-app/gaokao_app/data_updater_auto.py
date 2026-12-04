# -*- coding: utf-8 -*-
"""AutoMixin —— 自动补全编排

v3.13.74 结构重构：本文件由 data_updater.py（原 6043 行单文件）机械拆解而来，
承载「自动补全编排（多源接力 + 断点续跑）」，通过 Mixin 注入 DataUpdater —— 对外 API 与调用方式完全不变。
"""

from __future__ import annotations

import time
from typing import Any, Dict

try:
    import orjson
except ImportError:
    orjson = None


# 公共基建（常量 / SSL 上下文 / 模块级辅助函数）统一在 data_updater_base 定义，
# 各 Mixin 通过星号导入复用，避免同一份常量在 8 个模块里重复八遍。
from .data_updater_base import *  # noqa: F401,F403


class AutoMixin:
    """自动补全编排（多源接力 + 断点续跑）

    本 Mixin 不单独实例化，由 ``data_updater.DataUpdater`` 组合继承。
    方法体内的 ``self.xxx`` 调用由 MRO 解析到任意兄弟 Mixin，功能不变。
    """

    def run_auto_supplement(self, max_rounds: int = 0, max_per_round: int = 8) -> Dict[str, Any]:
        """自动补全未覆盖院校数据，从kzhiyuan.com爬取黑龙江省录取分数。

        Args:
            max_rounds: 最大轮次，0=持续运行直到全部探测或用户取消
            max_per_round: 每轮探测院校数量

        Returns:
            补全结果统计
        """
        self._canceled = False
        self._log("=== 开始自动数据补全 ===")
        self._log(f"每轮探测: {max_per_round}所院校")

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {"error": "内置数据加载失败", "canceled": False}

        mt = builtin.setdefault("major_toudang", {}).setdefault("黑龙江", {})
        tg = builtin.setdefault("toudang_groups", {}).setdefault("黑龙江", {})

        sdb, uncovered = self._auto_supplement_prepare(mt, tg, builtin)

        probe = self._load_probe_cache()
        crawl_cache = self._load_crawl_cache()

        if len(probe) >= len(uncovered):
            return self._auto_supplement_all_probed(builtin, crawl_cache, probe, uncovered)

        bk_count = sum(1 for x in uncovered if x[2] == "本科")
        zk_count = sum(1 for x in uncovered if x[2] == "专科")
        self._log(f"未覆盖: {len(uncovered)}所 (本科{bk_count}, 专科{zk_count}), 已探测{len(probe)}所")

        total_new_records, total_new_schools, round_num = self._auto_supplement_run_loop(builtin, crawl_cache, probe, sdb, uncovered, max_rounds, max_per_round)

        if not self._canceled and len(probe) >= len(uncovered):
            self._auto_supplement_chsi_gk_followup()

        has_d, no_d, no_c, bk_has, zk_has, total_rec = self._auto_supplement_stats(probe, uncovered)

        bk_c, zk_c = self._count_coverage(builtin)

        result = {
            "completed": len(probe) >= len(uncovered),
            "canceled": self._canceled,
            "rounds": round_num,
            "total_probed": len(probe),
            "total_uncovered": len(uncovered),
            "has_data": has_d,
            "has_data_bk": bk_has,
            "has_data_zk": zk_has,
            "no_data": no_d,
            "no_code": no_c,
            "remaining": len(uncovered) - len(probe),
            "total_records_crawled": total_rec,
            "new_records": total_new_records,
            "new_schools": total_new_schools,
            "bk_covered": bk_c,
            "zk_covered": zk_c,
        }

        self._log(f"=== 自动补全{'取消' if self._canceled else '完成'} ===")
        self._log(f"探测: {len(probe)}/{len(uncovered)}, 有数据: {has_d}(本{bk_has}专{zk_has}), 无数据: {no_d}, 无code: {no_c}, 剩余: {result['remaining']}")
        self._log(f"累计爬取: {total_rec}条, 本次新增: {total_new_records}条/{total_new_schools}所")
        self._log_coverage(builtin)

        return result

    def _auto_supplement_prepare(self, mt, tg, builtin):
        existing = set()
        for yd in list(mt.values()) + list(tg.values()):
            if not isinstance(yd, dict):
                continue
            for v in yd.values():
                if not isinstance(v, list):
                    continue
                for i in v:
                    if isinstance(i, dict):
                        existing.add(i.get("name", ""))

        sdb = builtin.get("school_database", {}).get("all", [])
        uncovered = []
        queryable = {}  # 校名 → 是否带 gaokao_school_id（可按校查询）
        for s in sdb:
            if not isinstance(s, dict):
                continue
            name = s.get("name", "")
            if name and name not in existing:
                uncovered.append((name, s.get("province", ""), s.get("level", "")))
                queryable[name] = bool(s.get("gaokao_school_id"))

        priority = ["黑龙江", "吉林", "辽宁", "河北", "山东", "河南", "湖北", "湖南", "广东", "四川"]

        def _sort_key(x):
            p = _norm_province_key(x[1])
            # v3.13.57 修正：原第三维写作 ``x[2] == '本科'``，False(专科) 反而排在
            # True(本科) 之前 → 自动补全每轮都先啃专科院校、把本科挤到最后。
            # 现改为「本科优先 → 优先省份 → 可按校查询(有 gaokao_school_id) → 校名」；
            # 无 ID 者（已停办/独立学院，2026 权威库查无此名）沉底，避免反复白跑。
            return (0 if x[2] == "本科" else 1, 0 if p in priority else 1, priority.index(p) if p in priority else 99, 0 if queryable.get(x[0]) else 1, x[0])

        uncovered.sort(key=_sort_key)
        no_id = sum(1 for x in uncovered if not queryable.get(x[0]))
        bk_n = sum(1 for x in uncovered if x[2] == "本科")
        self._log(f"未覆盖院校: {len(uncovered)}所 (本科{bk_n} + 专科{len(uncovered) - bk_n}); 可按校查询{len(uncovered) - no_id}所, 无院校ID {no_id}所已置底")
        return sdb, uncovered

    def _auto_supplement_all_probed(self, builtin, crawl_cache, probe, uncovered):
        self._log("所有院校已探测完毕(kzhiyuan)!")
        if crawl_cache:
            tg_a, mt_u = self._merge_crawl_to_builtin(builtin, crawl_cache)
            self._safe_save_builtin(builtin)
            crawl_cache.clear()
            self._save_crawl_cache(crawl_cache)
        self._log("尝试从gaokao.chsi.com.cn补充未覆盖院校数据...")
        try:
            chsi_result = self.fetch_chsi_supplement()
            self._log(f"chsi补充: +{chsi_result.get('new_items', 0)}条, +{chsi_result.get('new_schools', 0)}所院校")
        except Exception as e:
            self._log(f"chsi补充失败: {str(e)[:60]}")
        self._log("尝试从gaokao.cn补充未覆盖院校数据...")
        try:
            gk_result = self.fetch_gaokao_cn_supplement()
            self._log(f"gaokao.cn补充: +{gk_result.get('new_items', 0)}条, +{gk_result.get('new_schools', 0)}所院校")
        except Exception as e:
            self._log(f"gaokao.cn补充失败: {str(e)[:60]}")
        return {"completed": True, "total_probed": len(probe)}

    def _auto_supplement_run_loop(self, builtin, crawl_cache, probe, sdb, uncovered, max_rounds, max_per_round):
        total_new_records = 0
        total_new_schools = 0
        round_num = 0
        fail_count = 0
        opener = None
        session_school_count = 0

        while not self._canceled:
            if max_rounds > 0 and round_num >= max_rounds:
                self._log(f"已达到最大轮次({max_rounds})")
                break

            remaining = len(uncovered) - len(probe)
            if remaining <= 0:
                self._log("所有院校探测完毕!")
                break

            round_num += 1
            self._log(f"--- 第{round_num}轮 (剩余{remaining}所) ---")

            try:
                opener = self._new_kzy_session()
                session_school_count = 0
            except Exception as e:
                fail_count += 1
                self._log(f"会话建立失败: {str(e)[:60]}")
                if fail_count >= 3:
                    self._log("连续3次会话失败，等待5分钟...")
                    time.sleep(300)
                    fail_count = 0
                else:
                    time.sleep(90)
                continue

            round_new = 0
            round_schools = 0
            cnt = 0
            rate_limited = False
            probe_dirty = False  # probe 变更标志，批量写盘避免频繁 IO

            # 建立 院校名 -> kzy_code 索引，替代每轮 O(N) 线性扫描 sdb（消除 O(N²)）
            name_to_kzy_code: Dict[str, str] = {}
            for s in sdb:
                if isinstance(s, dict) and s.get("name") and s.get("kzy_code"):
                    name_to_kzy_code[str(s["name"])] = str(s["kzy_code"])

            for name, prov, level in uncovered:
                if self._canceled:
                    break
                if name in probe or cnt >= max_per_round:
                    continue
                cnt += 1

                if self._progress_callback:
                    self._progress_callback(cnt, max_per_round, f"[{level}]{name}({prov})")

                code = None
                # O(1) 索引查找，替代原 for s in sdb 线性扫描
                code = name_to_kzy_code.get(name)

                if not code:
                    try:
                        code = self._search_kzy_code_v2(opener, name)
                    except Exception as e:
                        self._log(f"  限流/异常: {str(e)[:50]}")
                        rate_limited = True
                        break

                if not code:
                    probe[name] = {"has_data": False, "reason": "no_code", "level": level, "province": prov}
                    self._log(f"  [{level}]{name}({prov}): 无code")
                    probe_dirty = True
                    time.sleep(2)
                    continue

                try:
                    has = self._probe_has_data_v2(opener, code)
                except Exception as e:
                    self._log(f"  探测失败 {name}: {str(e)[:50]}")
                    rate_limited = True
                    break

                if not has:
                    probe[name] = {"has_data": False, "kzy_code": code, "level": level, "province": prov}
                    self._log(f"  [{level}]{name}({prov}): 无黑龙江数据")
                    probe_dirty = True
                    time.sleep(2)
                    continue

                self._log(f"  [{level}]{name}({prov}): 有数据! 爬取中...")
                try:
                    records = self._crawl_school_v2(opener, code, name)
                except Exception as e:
                    self._log(f"  爬取失败 {name}: {str(e)[:50]}")
                    rate_limited = True
                    break

                if records:
                    # 累加/写缓存只做一次：旧代码在批量保存块前后各写一遍，
                    # 导致 round_schools 加倍（每5所就触发"每10所"保存）、
                    # 日志条数翻倍，且 clear() 后立刻写回使清空形同虚设。
                    crawl_cache[name] = records
                    round_new += len(records)
                    round_schools += 1
                    self._log(f"    爬取 {len(records)} 条记录")

                    # 每累积 10 所写一次 probe + builtin，避免整文件 235MB 反复序列化
                    if round_schools % 10 == 0:
                        if probe_dirty:
                            self._save_probe_cache(probe)
                            probe_dirty = False
                        tg_a, mt_u = self._merge_crawl_to_builtin(builtin, crawl_cache)
                        self._safe_save_builtin(builtin)
                        crawl_cache.clear()
                        self._save_crawl_cache(crawl_cache)
                        self._log(f"  批量保存{round_new}条新增数据(toudang_groups+{tg_a}, 位次填充+{mt_u})")
                    total_new_records += len(records)
                    total_new_schools += 1
                    probe[name] = {"has_data": True, "kzy_code": code, "records": len(records), "level": level, "province": prov}
                    self._log(f"  -> {len(records)}条记录")
                else:
                    probe[name] = {"has_data": True, "kzy_code": code, "records": 0, "level": level, "province": prov}
                    self._log("  -> 0条记录")
                self._save_crawl_cache(crawl_cache)
                probe_dirty = True
                time.sleep(2)

                session_school_count += 1
                if session_school_count >= 50:
                    self._log("  刷新会话...")
                    try:
                        opener = self._new_kzy_session()
                        session_school_count = 0
                    except Exception as e:
                        self._log(f"  刷新会话失败: {str(e)[:50]}")
                        rate_limited = True
                        break

            # 轮次结束：仅在有未刷盘的脏数据时才写入，避免整文件 235MB 重复序列化
            builtin_dirty = round_new > 0 and crawl_cache
            if probe_dirty:
                self._save_probe_cache(probe)
                probe_dirty = False
            if builtin_dirty:
                tg_a, mt_u = self._merge_crawl_to_builtin(builtin, crawl_cache)
                self._safe_save_builtin(builtin)
                crawl_cache.clear()
                self._save_crawl_cache(crawl_cache)
                self._log(f"本轮保存{round_new}条新增数据(toudang_groups+{tg_a}, 位次填充+{mt_u})")

            fail_count = 0 if not rate_limited else fail_count + 1
            wait = 60 if rate_limited else 30
            if fail_count >= 3:
                wait = 180
                fail_count = 0

            if not self._canceled and (max_rounds <= 0 or round_num < max_rounds):
                self._log(f"等待{wait}秒后开始下一轮...")
                for _ in range(wait):
                    if self._canceled:
                        break
                    time.sleep(1)
        # 循环结束前刷盘剩余脏数据（canceled 或正常结束均保证进度不丢失）
        if probe_dirty:
            self._save_probe_cache(probe)
        if crawl_cache:
            tg_a, mt_u = self._merge_crawl_to_builtin(builtin, crawl_cache)
            self._safe_save_builtin(builtin)
            crawl_cache.clear()
            self._save_crawl_cache(crawl_cache)
            self._log(f"最终保存{tg_a + mt_u}条新增数据(toudang_groups+{tg_a}, 位次填充+{mt_u})")
        return total_new_records, total_new_schools, round_num

    def _auto_supplement_chsi_gk_followup(self):
        self._log("kzhiyuan探测完毕, 尝试从gaokao.chsi.com.cn补充...")
        try:
            chsi_result = self.fetch_chsi_supplement()
            self._log(f"chsi补充: +{chsi_result.get('new_items', 0)}条, +{chsi_result.get('new_schools', 0)}所")
        except Exception as e:
            self._log(f"chsi补充失败: {str(e)[:60]}")
        self._log("尝试从gaokao.cn补充...")
        try:
            gk_result = self.fetch_gaokao_cn_supplement()
            self._log(f"gaokao.cn补充: +{gk_result.get('new_items', 0)}条, +{gk_result.get('new_schools', 0)}所")
        except Exception as e:
            self._log(f"gaokao.cn补充失败: {str(e)[:60]}")

    def _auto_supplement_stats(self, probe, uncovered):
        has_d = sum(1 for v in probe.values() if v.get("has_data"))
        no_d = sum(1 for v in probe.values() if not v.get("has_data") and v.get("reason") != "no_code")
        no_c = sum(1 for v in probe.values() if v.get("reason") == "no_code")
        bk_has = sum(1 for v in probe.values() if v.get("has_data") and v.get("level") == "本科")
        zk_has = sum(1 for v in probe.values() if v.get("has_data") and v.get("level") == "专科")
        total_rec = sum(v.get("records", 0) for v in probe.values() if v.get("has_data"))
        return has_d, no_d, no_c, bk_has, zk_has, total_rec
