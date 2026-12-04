# -*- coding: utf-8 -*-
"""EolMixin —— eol.cn / gaokao.cn 数据源

v3.13.74 结构重构：本文件由 data_updater.py（原 6043 行单文件）机械拆解而来，
承载「eol.cn / gaokao.cn 数据源抓取与全国批次」，通过 Mixin 注入 DataUpdater —— 对外 API 与调用方式完全不变。
"""
from __future__ import annotations

import json
import time
import urllib.request
from typing import Any, Dict, List, Optional

try:
    import orjson
except ImportError:
    orjson = None

from .config import (
    CRAWL_BASE_URLS,
    USER_DATA_DIR,
)

# 公共基建（常量 / SSL 上下文 / 模块级辅助函数）统一在 data_updater_base 定义，
# 各 Mixin 通过星号导入复用，避免同一份常量在 8 个模块里重复八遍。
from .data_updater_base import *  # noqa: F401,F403


class EolMixin:
    """eol.cn / gaokao.cn 数据源抓取与全国批次

    本 Mixin 不单独实例化，由 ``data_updater.DataUpdater`` 组合继承。
    方法体内的 ``self.xxx`` 调用由 MRO 解析到任意兄弟 Mixin，功能不变。
    """

    def fetch_all_provinces(self, years: Optional[List[int]] = None) -> Dict[str, Any]:
        """从gaokao.cn API爬取全国所有省份的专业录取分数线数据。

        gaokao.cn API支持多省份查询，通过local_province_id参数区分省份。
        新高考省份用物理类/历史类，传统高考省份用理科/文科。

        Args:
            years: 要获取的年份列表，默认[2026, 2025, 2024]

        Returns:
            爬取结果统计
        """
        self._canceled = False
        if years is None:
            years = [2026, 2025, 2024]

        PROVINCES = self._fetch_all_provinces_table()

        self._log('=== 全国多省份录取数据爬取 ===')
        self._log(f'目标省份: {len(PROVINCES)}个, 年份: {years}')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        total_added = 0
        total_fetched = 0
        province_results = {}
        task_idx = 0
        total_tasks = len(PROVINCES) * len(years) * 2

        for pid, pinfo in PROVINCES.items():
            if self._canceled:
                break
            task_idx, prov_added, tf = self._fetch_all_provinces_crawl(builtin, years, pinfo, pid, task_idx, total_tasks)
            total_added += prov_added
            total_fetched += tf
            province_results[pinfo['name']] = prov_added
            if prov_added > 0:
                self._log(f"{pinfo['name']}: 合计+{prov_added}条")
            if prov_added > 0:
                self._safe_save_builtin(builtin)

        if total_added > 0:
            self._log(f'全国爬取完成: +{total_added}条, 覆盖{len(province_results)}省')
        else:
            self._log('全国爬取完成: 无新数据')

        return {
            'new_items': total_added,
            'total_fetched': total_fetched,
            'provinces': province_results,
            'canceled': self._canceled,
        }


    # 科类体系候选池（新→旧）。某省首选科类返回 0 条时依次回退试探，
    # 用于吸收高考改革导致的科类名整体变更（详见 _resolve_province_cats）。
    _CAT_SYSTEMS = (
        ('综合', ['综合']),                  # 3+3 省份（北京/天津/上海/浙江/山东/海南）
        ('物理类', ['物理类', '历史类']),      # 新高考 3+1+2
        ('理科', ['理科', '文科']),           # 老高考（源侧仍用旧称）
    )

    def _fetch_all_provinces_table(self):
        # ⚠️ 科类名必须与**源侧当年口径**一致，否则整省静默返回 0 条、并被误判为
        # 「源侧无数据」（v3.13.76 实测 16 省踩坑）。口径按 2026 实测填写：
        #   3+3 省份                                → ['综合']
        #   新高考 3+1+2（2024/2025 起改革省）        → ['物理类', '历史类']
        #   老高考（新疆/西藏，源侧仍是旧称）          → ['理科', '文科']
        # 表只作**首选**，真实口径由 _resolve_province_cats 探测确认。
        PROVINCES = {
            '11': {'name': '北京', 'cats': ['综合']},
            '12': {'name': '天津', 'cats': ['综合']},
            '13': {'name': '河北', 'cats': ['物理类', '历史类']},
            '14': {'name': '山西', 'cats': ['物理类', '历史类']},
            '15': {'name': '内蒙古', 'cats': ['物理类', '历史类']},
            '21': {'name': '辽宁', 'cats': ['物理类', '历史类']},
            '22': {'name': '吉林', 'cats': ['物理类', '历史类']},
            '23': {'name': '黑龙江', 'cats': ['物理类', '历史类']},
            '31': {'name': '上海', 'cats': ['综合']},
            '32': {'name': '江苏', 'cats': ['物理类', '历史类']},
            '33': {'name': '浙江', 'cats': ['综合']},
            '34': {'name': '安徽', 'cats': ['物理类', '历史类']},
            '35': {'name': '福建', 'cats': ['物理类', '历史类']},
            '36': {'name': '江西', 'cats': ['物理类', '历史类']},
            '37': {'name': '山东', 'cats': ['综合']},
            '41': {'name': '河南', 'cats': ['物理类', '历史类']},
            '42': {'name': '湖北', 'cats': ['物理类', '历史类']},
            '43': {'name': '湖南', 'cats': ['物理类', '历史类']},
            '44': {'name': '广东', 'cats': ['物理类', '历史类']},
            '45': {'name': '广西', 'cats': ['物理类', '历史类']},
            '46': {'name': '海南', 'cats': ['综合']},
            '50': {'name': '重庆', 'cats': ['物理类', '历史类']},
            '51': {'name': '四川', 'cats': ['物理类', '历史类']},
            '52': {'name': '贵州', 'cats': ['物理类', '历史类']},
            '53': {'name': '云南', 'cats': ['物理类', '历史类']},
            '54': {'name': '西藏', 'cats': ['理科', '文科']},
            '61': {'name': '陕西', 'cats': ['物理类', '历史类']},
            '62': {'name': '甘肃', 'cats': ['物理类', '历史类']},
            '63': {'name': '青海', 'cats': ['物理类', '历史类']},
            '64': {'name': '宁夏', 'cats': ['物理类', '历史类']},
            '65': {'name': '新疆', 'cats': ['理科', '文科']},
        }

        self._log('=== 全国多省份录取数据爬取 ===')
        return PROVINCES

    def _eol_probe_cat(self, pid, year, cat) -> int:
        """探测某省某年某科类的 ``numFound``。

        返回 >0 表示有数据；0 表示源侧确无该科类；**-1 表示请求/解析失败**
        （与 0 严格区分——把失败当「无数据」会导致静默漏抓）。
        """
        try:
            req = urllib.request.Request(
                _eol_url('apidata/api/gk/score/special', year, 1,
                         _EOL_SPECIAL_PAGE_SIZE, cat, province_id=pid),
                headers=_EOL_HEADERS)
            with urllib.request.urlopen(req, timeout=30, context=_ctx) as resp:
                result = json.loads(resp.read().decode('utf-8', errors='replace'))
        except Exception as e:
            self._log(f'  科类探测失败 [{cat}]: {str(e)[:50]}')
            return -1
        if not isinstance(result, dict) or result.get('code') != '0000':
            return -1
        data = result.get('data')
        if not isinstance(data, dict):
            return -1
        try:
            return int(data.get('numFound') or 0)
        except (TypeError, ValueError):
            return -1

    def _resolve_province_cats(self, pid, year, prov_name, cats):
        """确认某省某年**真实可用**的科类列表，返回 ``(cats, ok)``。

        高考改革会让科类名整体变更（老高考「理科/文科」→ 新高考「物理类/历史类」；
        3+3 省份统一用「综合」）。表里写死一旦过期，该省会**整省静默返回 0 条**，
        还会被上层误判成「源侧无数据」而写入检查点（v3.13.76 实测 16 省栽在这里）。
        故先验证首选科类，为 0 再按 ``_CAT_SYSTEMS`` 依次回退；命中即采用并记日志。

        ``ok=False`` 仅当三种体系都确无数据（源侧该年确实没有）。
        探测失败（-1）不会误判为「无数据」——保守保留原 cats 继续尝试正式抓取。
        """
        n = self._eol_probe_cat(pid, year, cats[0])
        if n > 0:
            return list(cats), True
        if n < 0:
            return list(cats), True          # 探测失败：不改变原假设，交给正式抓取判断
        tried = {cats[0]}
        for head, system in self._CAT_SYSTEMS:
            if head in tried:
                continue
            tried.add(head)
            time.sleep(2)
            if self._eol_probe_cat(pid, year, head) > 0:
                self._log(f'  ★ {prov_name} {year} 科类自动纠正: {cats} -> {system}')
                return list(system), True
        return list(cats), False


    def _fetch_all_provinces_crawl(self, builtin, years, pinfo, pid, task_idx, total_tasks):
        total_fetched = 0
        prov_name = pinfo['name']
        prov_added = 0

        mt_prov = builtin.setdefault('major_toudang', {}).setdefault(prov_name, {})

        for year in years:
            if self._canceled:
                break
            # 先确认源侧真实科类（表可能随改革过期 → 整省返 0，见 _resolve_province_cats）
            year_cats, has_data = self._resolve_province_cats(
                pid, year, prov_name, pinfo['cats'])
            if not has_data:
                self._log(f'  {prov_name} {year}: 综合/物理类/理科 三种体系均无数据，'
                          f'源侧该年未上线，跳过')
                continue
            for cat in year_cats:
                if self._canceled:
                    break
                task_idx += 1
                if self._progress_callback:
                    self._progress_callback(task_idx, total_tasks,
                        f'{prov_name} {year} {cat} ({task_idx}/{total_tasks})')

                page = 1
                page_added = 0
                # v3.13.76：连续请求失败计数。原实现在 except 里 `continue` 且无上限，
                # 网络长期不通时会让补全线程永久卡在同一页（界面显示「运行中」却
                # 零进展，看门狗也无法察觉——线程还活着）。改为连续 3 次失败即放弃
                # 该科类；因未取回数据，该省不会被写入检查点，下次仍可重试。
                fail_streak = 0

                while not self._canceled:
                    req = urllib.request.Request(
                        _eol_url('apidata/api/gk/score/special', year, page,
                                 _EOL_SPECIAL_PAGE_SIZE, cat, province_id=pid),
                        headers=_EOL_HEADERS)
                    try:
                        with urllib.request.urlopen(req, timeout=30, context=_ctx) as resp:
                            raw = resp.read().decode('utf-8', errors='replace')
                        result = json.loads(raw)
                        fail_streak = 0
                    except Exception as e:
                        fail_streak += 1
                        self._log(f'  {prov_name} {year}{cat} 请求失败'
                                  f'({fail_streak}/3): {str(e)[:60]}')
                        if fail_streak >= 3:
                            self._log(f'  {prov_name} {year}{cat} 连续失败 3 次，'
                                      f'跳过该科类（留待下次重试）')
                            break
                        time.sleep(5)
                        continue

                    if isinstance(result, dict) and result.get('code') == _EOL_API_RATE_LIMIT:
                        rl_key = '_rate_limit_count'
                        count = getattr(self, rl_key, 0) + 1
                        setattr(self, rl_key, count)
                        waits = [180, 300, 480, 780, 1260]
                        wait = waits[min(count - 1, len(waits) - 1)]
                        self._log(f'  API限速(1069)第{count}次, 等待{wait}秒后重试...')
                        if self._progress_callback:
                            self._progress_callback(task_idx, total_tasks,
                                f'限速等待{wait}秒... ({prov_name})')
                        time.sleep(wait)
                        continue
                    if not isinstance(result, dict) or result.get('code') != '0000':
                        break

                    api_data = result.get('data')
                    if isinstance(api_data, dict):
                        items = api_data.get('item', [])
                        total = api_data.get('numFound', 0)
                    else:
                        break

                    if not isinstance(items, list) or not items:
                        break
                    items = [i for i in items if isinstance(i, dict)]

                    for item in items:
                        name = item.get('name', '').strip()
                        if not name:
                            continue
                        spname = item.get('spname', '') or item.get('sp_name', '')
                        min_score = item.get('min')
                        if min_score in ('-', '', None):
                            continue
                        try:
                            min_score = int(min_score)
                        except (ValueError, TypeError):
                            continue
                        min_section = item.get('min_section')
                        if min_section in ('-', '', None, 0):
                            min_section = None
                        else:
                            try:
                                min_section = int(min_section)
                            except (ValueError, TypeError):
                                min_section = None
                        batch = item.get('local_batch_name', '') or ''
                        yr = str(year)

                        rec = {
                            'name': name,
                            'major_name': spname,
                            'min': min_score,
                            'min_section': min_section,
                            'batch': batch,
                            'year': yr,
                            'category': cat,
                            'source': 'gaokao.cn',
                            'local_type_name': cat,
                            'province': prov_name,
                        }
                        if item.get('sg_info'):
                            rec['subject_req'] = item.get('sg_info', '')
                        if item.get('sg_name'):
                            rec['group_name'] = item.get('sg_name', '')
                        if item.get('level2_name'):
                            rec['level2_name'] = item.get('level2_name', '')
                        if item.get('level3_name'):
                            rec['level3_name'] = item.get('level3_name', '')
                        if item.get('sp_scode'):
                            rec['major_code'] = item.get('sp_scode', '')

                        ex = mt_prov.setdefault(yr, {}).setdefault(cat, [])
                        key = (name, spname, min_score, batch)
                        found = False
                        for e in ex:
                            if isinstance(e, dict) and (e.get('name'), e.get('major_name'),
                                                         e.get('min'), e.get('batch')) == key:
                                if min_section and not e.get('min_section'):
                                    e['min_section'] = min_section
                                found = True
                                break
                        if not found:
                            ex.append(rec)
                            page_added += 1

                    total_fetched += len(items)

                    if len(items) < _EOL_SPECIAL_PAGE_SIZE or page * _EOL_SPECIAL_PAGE_SIZE >= total:
                        break
                    page += 1
                    time.sleep(5)

                prov_added += page_added
                if page_added > 0:
                    self._log(f'  {prov_name} {year}{cat}: +{page_added}条 (总{total})')
        return task_idx, prov_added, total_fetched


    def fetch_eol_supplement(self, years: Optional[List[int]] = None,
                          max_pages_per_cat: int = 500) -> Dict[str, Any]:
        """从eol.cn (gaokao.cn) API获取专业分数线数据做补充

        两步策略：
          Step1 - 专业级API (score/special): 爬取每个专业的录取分数线，数据更细粒度
          Step2 - 院校级API (score/school): 补充专业级未覆盖的院校投档线

        Args:
            years: 要抓取的年份列表，默认[2026, 2025, 2024, 2023, 2022]
            max_pages_per_cat: 每年每科最多抓取页数，默认500页

        Returns:
            爬取结果统计
        """
        self._canceled = False
        if years is None:
            years = [2026, 2025, 2024, 2023, 2022]
        self._log('=== 从eol.cn (gaokao.cn) 专业级+院校级API补充数据 ===')
        self._log(f'目标年份: {years}, 最多{max_pages_per_cat}页/科类')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        mt = builtin.setdefault('major_toudang', {}).setdefault('黑龙江', {})
        tg = builtin.setdefault('toudang_groups', {}).setdefault('黑龙江', {})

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
                        s.add((e.get('name', ''), e.get('major_name', ''),
                               str(e.get('min', '')), e.get('batch', '')))
                mt_dedup[(yr, c)] = s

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
                        s.add((e.get('name', ''), str(e.get('min', ''))))
                tg_dedup[(yr, c)] = s

        cats = ['物理类', '历史类']

        total_new_mt, school_new, api_calls, rate_limits = self._eol_supplement_step1_step2(
            builtin, mt, tg, mt_dedup, tg_dedup, years, cats, max_pages_per_cat)

        # ── Step3: 从major_toudang重建toudang_groups ──
        self._log('── Step3: 从专业数据重建投档组 ──')
        tg_rebuilt = self._rebuild_toudang_groups_from_mt(mt, tg, tg_dedup)

        total_new = total_new_mt + school_new
        if total_new > 0 or tg_rebuilt > 0:
            self._safe_save_builtin(builtin)

        self._log(f'EOL爬取{"取消" if self._canceled else "完成"}: '
                  f'专业级+{total_new_mt}条, 院校级+{school_new}条, '
                  f'投档组重建+{tg_rebuilt}条, API调用{api_calls}次, 限速{rate_limits}次')
        bk_c, zk_c, _, _ = self._log_coverage(builtin)

        return {
            'new_items': total_new,
            'new_mt_items': total_new_mt,
            'new_school_items': school_new,
            'tg_rebuilt': tg_rebuilt,
            'api_calls': api_calls,
            'rate_limits': rate_limits,
            'bk_covered': bk_c,
            'zk_covered': zk_c,
            'canceled': self._canceled,
        }


    def _eol_supplement_step1_step2(self, builtin, mt, tg, mt_dedup, tg_dedup, years, cats, max_pages_per_cat):
        total_new_mt = 0
        api_calls = 0
        rate_limits = 0
        self._log('── Step1: 专业分数线爬取 (score/special) ──')
        task_idx = 0
        total_tasks = len(years) * len(cats)

        for year in years:
            for cat in cats:
                if self._canceled:
                    break
                task_idx += 1
                if self._progress_callback:
                    self._progress_callback(task_idx, total_tasks,
                                            f'EOL专业 {year}年{cat}')

                page = 1
                page_new = 0
                consecutive_errors = 0

                while page <= max_pages_per_cat and not self._canceled:
                    req = urllib.request.Request(
                        _eol_url('apidata/api/gk/score/special', year, page,
                                 _EOL_SPECIAL_PAGE_SIZE, cat),
                        headers=_EOL_HEADERS)
                    try:
                        with urllib.request.urlopen(req, timeout=30, context=_ctx) as resp:
                            raw = resp.read().decode('utf-8', errors='replace')
                        result = json.loads(raw)
                        api_calls += 1
                        consecutive_errors = 0
                    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
                        self._log(f'  {year}{cat}第{page}页请求失败: {str(e)[:60]}')
                        consecutive_errors += 1
                        if consecutive_errors >= 3:
                            self._log(f'  连续3次错误, 跳过{year}{cat}')
                            break
                        time.sleep(10)
                        continue
                    except Exception as e:
                        self._log(f'  {year}{cat}第{page}页解析失败: {str(e)[:60]}')
                        break

                    if result.get('code') == _EOL_API_RATE_LIMIT:
                        rate_limits += 1
                        wait = _eol_rate_limit_wait(rate_limits)
                        self._log(f'  API限速, 等待{wait}秒... (第{rate_limits}次)')
                        if self._progress_callback:
                            self._progress_callback(task_idx, total_tasks,
                                f'限速等待{wait}秒 ({year}{cat})')
                        time.sleep(wait)
                        continue

                    if result.get('code') != '0000':
                        if page == 1:
                            self._log(f'  {year}{cat}: API返回错误码{result.get("code")}')
                        break

                    api_data = result.get('data')
                    if not isinstance(api_data, dict):
                        break
                    items = api_data.get('item', [])
                    if not isinstance(items, list) or not items:
                        if page == 1:
                            self._log(f'  {year}{cat}: 无数据')
                        break

                    for item in items:
                        if not isinstance(item, dict):
                            continue
                        name = item.get('name', '').strip()
                        if not name:
                            continue
                        ms, mr = _eol_parse_score(item)
                        if ms is None:
                            continue
                        sp = item.get('spname') or item.get('sp_name') or ''
                        batch = item.get('local_batch_name', '') or ''
                        yr = str(year)

                        rec = _eol_special_record(item, year, ms, mr)
                        norm_cat = rec['category']

                        mt_entry = mt.setdefault(yr, {}).setdefault(norm_cat, [])
                        dup_key = (name, sp, str(ms), batch)
                        dk_set = mt_dedup.setdefault((yr, norm_cat), set())
                        if dup_key not in dk_set:
                            mt_entry.append(rec)
                            dk_set.add(dup_key)
                            page_new += 1

                    if page % 50 == 0:
                        self._log(f'  {year}{cat}第{page}页: 累计+{page_new}条, 休息30秒...')
                        time.sleep(30)
                    else:
                        time.sleep(2)

                    if len(items) < _EOL_SPECIAL_PAGE_SIZE:
                        break
                    page += 1

                total_new_mt += page_new
                if page_new > 0:
                    self._log(f'  {year}{cat} 专业级: +{page_new}条')
                time.sleep(2)

        # ── Step2: 院校级API (score/school) 补充未覆盖院校 ──
        self._log('── Step2: 院校投档线补充 (score/school) ──')
        existing_schools = _collect_school_names(mt)

        task_idx = 0
        school_new = 0

        for year in years:
            for cat in cats:
                if self._canceled:
                    break
                task_idx += 1
                if self._progress_callback:
                    self._progress_callback(task_idx, total_tasks,
                                            f'EOL院校 {year}年{cat}')

                page = 1
                page_new = 0
                # v3.13.100 修复(D6)：Step2 连续请求失败计数。v3.13.76 只给 Step1 加了
                # 此防护，Step2 的 except 仍是 `sleep(5)` + `continue` 且无上限，
                # 网络长期不通时同样会让补全线程永久卡在同一页（假死）。改为
                # 连续 3 次失败即跳过该年份+科类，与 Step1 保持同型防护
                step2_errors = 0

                while page <= 100 and not self._canceled:
                    req = urllib.request.Request(
                        _eol_url('apidata/api/gk/score/school', year, page,
                                 _EOL_SCHOOL_PAGE_SIZE, cat),
                        headers=_EOL_HEADERS)
                    try:
                        with urllib.request.urlopen(req, timeout=30, context=_ctx) as resp:
                            raw = resp.read().decode('utf-8', errors='replace')
                        result = json.loads(raw)
                        api_calls += 1
                        # v3.13.100 修复(D6)：请求成功后清零连续失败计数
                        step2_errors = 0
                    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
                        self._log(f'  院校级{year}{cat}第{page}页请求失败: {str(e)[:60]}')
                        # v3.13.100 修复(D6)：连续 3 次失败即放弃（同 Step1 防护模式）
                        step2_errors += 1
                        if step2_errors >= 3:
                            self._log(f'  院校级连续3次错误, 跳过{year}{cat}')
                            break
                        time.sleep(5)
                        continue
                    except Exception:
                        break

                    if result.get('code') == _EOL_API_RATE_LIMIT:
                        rate_limits += 1
                        wait = _eol_rate_limit_wait(rate_limits)
                        self._log(f'  院校级API限速, 等待{wait}秒...')
                        if self._progress_callback:
                            self._progress_callback(task_idx, total_tasks,
                                f'限速等待{wait}秒 (院校{year}{cat})')
                        time.sleep(wait)
                        continue

                    if result.get('code') != '0000':
                        break

                    api_data = result.get('data')
                    if not isinstance(api_data, dict):
                        break
                    items = api_data.get('item', [])
                    total = api_data.get('numFound', 0)
                    if not isinstance(items, list) or not items:
                        break

                    for item in items:
                        if not isinstance(item, dict):
                            continue
                        name = item.get('name', '').strip()
                        if not name or name in existing_schools:
                            continue
                        min_score, min_section = _eol_parse_score(item)
                        if min_score is None:
                            continue
                        batch = item.get('local_batch_name', '') or ''
                        yr = str(year)

                        rec = _eol_school_record(name, year, cat, min_score,
                                                 min_section, batch,
                                                 with_series=False)

                        mt_entry = mt.setdefault(yr, {}).setdefault(cat, [])
                        dup_key = (name, '院校分数线', str(min_score), batch)
                        dk_set = mt_dedup.setdefault((yr, cat), set())
                        if dup_key not in dk_set:
                            mt_entry.append(rec)
                            dk_set.add(dup_key)
                            page_new += 1
                            existing_schools.add(name)

                        tg_entry = tg.setdefault(yr, {}).setdefault(cat, [])
                        tgdup_key = (name, str(min_score))
                        tg_dk = tg_dedup.setdefault((yr, cat), set())
                        if tgdup_key not in tg_dk:
                            tg_rec = {k: rec.get(k) for k in
                                      ('name', 'min', 'min_section', 'batch',
                                       'source', 'province', 'local_type_name')}
                            tg_rec['year'] = yr
                            tg_entry.append(tg_rec)
                            tg_dk.add(tgdup_key)

                    if page_new > 0:
                        self._log(f'  院校级{year}{cat}第{page}页: +{page_new}条')

                    if len(items) < _EOL_SCHOOL_PAGE_SIZE or page * _EOL_SCHOOL_PAGE_SIZE >= total:
                        break
                    page += 1
                    time.sleep(3)

                school_new += page_new
                if page_new > 0:
                    self._log(f'  {year}{cat} 院校级: +{page_new}条')
        return total_new_mt, school_new, api_calls, rate_limits


    def fetch_eol_national(self, years: Optional[List[int]] = None) -> Dict[str, Any]:
        """从eol.cn API爬取全国所有省份的录取分数线数据（3步策略）。

        Step1: 院校级API(score/school) - 补充院校级平均分/位次
        Step2: 专业级API(score/special) 限制10页/科类 - 获取主要院校专业数据
        Step3: 按院校逐个爬取专业分数线

        Args:
            years: 要获取的年份列表，默认[2026, 2025, 2024, 2023, 2022]

        Returns:
            爬取结果统计
        """
        self._canceled = False
        if years is None:
            years = [2026, 2025, 2024, 2023, 2022]

        EOL_PROVINCES = {
            '11': '北京', '12': '天津', '13': '河北', '14': '山西', '15': '内蒙古',
            '21': '辽宁', '22': '吉林', '23': '黑龙江', '31': '上海', '32': '江苏',
            '33': '浙江', '34': '安徽', '35': '福建', '36': '江西', '37': '山东',
            '41': '河南', '42': '湖北', '43': '湖南', '44': '广东', '45': '广西',
            '46': '海南', '50': '重庆', '51': '四川', '52': '贵州', '53': '云南',
            '54': '西藏', '61': '陕西', '62': '甘肃', '63': '青海', '64': '宁夏',
            '65': '新疆',
        }

        REQUEST_DELAY = 2
        BLOCKED_COOLDOWN = 600
        PAGE_SIZE = 20

        self._log('=== EOL全国3步爬取 ===')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        cache_dir = USER_DATA_DIR / "probe_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        progress_file = cache_dir / "eol_3step_progress.json"
        progress = {}
        if progress_file.exists():
            try:
                progress = json.loads(progress_file.read_text(encoding='utf-8-sig'))
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")

        total_added = 0
        total_pages = 0
        total_rate_limits = 0
        province_results = {}

        total_added, total_pages, total_rate_limits = self._eol_national_step1(
            builtin, years, EOL_PROVINCES, progress, progress_file,
            total_added, total_pages, total_rate_limits, province_results,
            REQUEST_DELAY, BLOCKED_COOLDOWN, PAGE_SIZE)
        total_added, total_pages, total_rate_limits = self._eol_national_step2(
            builtin, years, EOL_PROVINCES, progress, progress_file,
            total_added, total_pages, total_rate_limits, province_results,
            REQUEST_DELAY, BLOCKED_COOLDOWN, PAGE_SIZE)
        total_added, total_pages, total_rate_limits = self._eol_national_step3(
            builtin, years, EOL_PROVINCES, progress, progress_file,
            total_added, total_pages, total_rate_limits, province_results,
            REQUEST_DELAY, BLOCKED_COOLDOWN, PAGE_SIZE)

        self._log(f'EOL 3步爬取完成: +{total_added}条, {total_pages}页, 限速{total_rate_limits}次')

        return {
            'eol_added': total_added,
            'eol_pages': total_pages,
            'eol_rate_limits': total_rate_limits,
            'provinces': province_results,
            'canceled': self._canceled,
        }


    def _eol_national_step1(self, builtin, years, EOL_PROVINCES, progress, progress_file, total_added, total_pages, total_rate_limits, province_results, REQUEST_DELAY, BLOCKED_COOLDOWN, PAGE_SIZE):
        step1_completed = set(progress.get('step1_completed', []))
        step1_pids = [pid for pid in EOL_PROVINCES if pid not in step1_completed]
        self._log(f'Step1 院校级API: {len(step1_pids)}省待爬取')

        for pid in step1_pids:
            if self._canceled:
                break
            prov_name = EOL_PROVINCES[pid]
            self._log(f'Step1: {prov_name}({pid})')

            mt_prov = builtin.setdefault('major_toudang', {}).setdefault(prov_name, {})
            tg_prov = builtin.setdefault('toudang_groups', {}).setdefault(prov_name, {})
            # v3.12.0: 预构建去重缓存，循环内 _merge_eol_record 走 O(1) 判重
            eol_mt_dedup, eol_tg_dedup = self._seed_dedup_caches(mt_prov, tg_prov)
            prov_added = 0
            prov_pages = 0

            for year in years:
                for luqu_type in [2, 1]:
                    if self._canceled:
                        break
                    page = 1
                    while True:
                        if self._canceled:
                            break
                        url = (f'{CRAWL_BASE_URLS["eol_api"]}'
                               f'&uri=apidata/api/gk/score/school'
                               f'&year={year}&province_id={pid}&luqu_type={luqu_type}'
                               f'&page={page}&size={PAGE_SIZE}')
                        try:
                            data = self._fetch_eol_json_safe(url, BLOCKED_COOLDOWN)
                        except Exception as e:
                            self._log(f'  Error: {str(e)[:60]}')
                            total_rate_limits += 1
                            break
                        if data is None:
                            break

                        items = data.get('data', {}).get('item', [])
                        total = data.get('data', {}).get('numFound', 0)
                        if not items:
                            break

                        prov_pages += 1
                        for item in items:
                            rec = self._convert_eol_school_item(item, prov_name, year, luqu_type)
                            prov_added += self._merge_eol_record(mt_prov, tg_prov, rec, eol_mt_dedup, eol_tg_dedup)

                        if len(items) < PAGE_SIZE or page * PAGE_SIZE >= total:
                            break
                        page += 1
                        time.sleep(REQUEST_DELAY)
                    time.sleep(REQUEST_DELAY)

            if prov_added > 0:
                self._safe_save_builtin(builtin)
            self._log(f'  {prov_name}: Step1 +{prov_added}条')
            total_added += prov_added
            total_pages += prov_pages
            province_results.setdefault(prov_name, {})['step1'] = prov_added

            step1_completed.add(pid)
            progress['step1_completed'] = list(step1_completed)
            try:
                progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")
            time.sleep(2)
        return total_added, total_pages, total_rate_limits


    def _eol_national_step2(self, builtin, years, EOL_PROVINCES, progress, progress_file, total_added, total_pages, total_rate_limits, province_results, REQUEST_DELAY, BLOCKED_COOLDOWN, PAGE_SIZE):
        step2_completed = set(progress.get('step2_completed', []))
        step2_pids = [pid for pid in EOL_PROVINCES if pid not in step2_completed]
        self._log(f'Step2 专业级API(10页限制): {len(step2_pids)}省待爬取')

        for pid in step2_pids:
            if self._canceled:
                break
            prov_name = EOL_PROVINCES[pid]
            self._log(f'Step2: {prov_name}({pid})')

            mt_prov = builtin.setdefault('major_toudang', {}).setdefault(prov_name, {})
            tg_prov = builtin.setdefault('toudang_groups', {}).setdefault(prov_name, {})
            # v3.12.0: 预构建去重缓存，循环内 _merge_eol_record 走 O(1) 判重
            eol_mt_dedup, eol_tg_dedup = self._seed_dedup_caches(mt_prov, tg_prov)
            prov_added = 0
            prov_pages = 0

            for year in years:
                for luqu_type in [2, 1]:
                    if self._canceled:
                        break
                    for page in range(1, 11):
                        if self._canceled:
                            break
                        url = (f'{CRAWL_BASE_URLS["eol_api"]}'
                               f'&uri=apidata/api/gk/score/special'
                               f'&year={year}&province_id={pid}&luqu_type={luqu_type}'
                               f'&page={page}&size={PAGE_SIZE}')
                        try:
                            data = self._fetch_eol_json_safe(url, BLOCKED_COOLDOWN)
                        except Exception as e:
                            self._log(f'  Error: {str(e)[:60]}')
                            total_rate_limits += 1
                            break
                        if data is None:
                            break

                        items = data.get('data', {}).get('item', [])
                        if not items:
                            break

                        prov_pages += 1
                        for item in items:
                            rec = self._convert_eol_item(item, prov_name)
                            prov_added += self._merge_eol_record(mt_prov, tg_prov, rec, eol_mt_dedup, eol_tg_dedup)

                        time.sleep(REQUEST_DELAY)
                    time.sleep(REQUEST_DELAY)

            if prov_added > 0:
                self._safe_save_builtin(builtin)
            self._log(f'  {prov_name}: Step2 +{prov_added}条')
            total_added += prov_added
            total_pages += prov_pages
            province_results.setdefault(prov_name, {})['step2'] = prov_added

            step2_completed.add(pid)
            progress['step2_completed'] = list(step2_completed)
            try:
                progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")
            time.sleep(2)
        return total_added, total_pages, total_rate_limits


    def _eol_national_step3(self, builtin, years, EOL_PROVINCES, progress, progress_file, total_added, total_pages, total_rate_limits, province_results, REQUEST_DELAY, BLOCKED_COOLDOWN, PAGE_SIZE):
        step3_completed = set(progress.get('step3_completed', []))
        step3_pids = [pid for pid in EOL_PROVINCES if pid not in step3_completed]
        self._log(f'Step3 按院校爬取: {len(step3_pids)}省待爬取')

        for pid in step3_pids:
            if self._canceled:
                break
            prov_name = EOL_PROVINCES[pid]
            mt_prov = builtin.setdefault('major_toudang', {}).setdefault(prov_name, {})
            tg_prov = builtin.setdefault('toudang_groups', {}).setdefault(prov_name, {})
            # v3.12.0: 预构建去重缓存，循环内 _merge_eol_record 走 O(1) 判重
            eol_mt_dedup, eol_tg_dedup = self._seed_dedup_caches(mt_prov, tg_prov)

            school_ids = set()
            for yr_data in mt_prov.values():
                if not isinstance(yr_data, dict):
                    continue
                for cat_items in yr_data.values():
                    if not isinstance(cat_items, list):
                        continue
                    for r in cat_items:
                        if not (isinstance(r, dict) and r.get('source') == 'eol.cn'
                                and r.get('major_name') == '院校分数线'):
                            continue
                        _sid = _rec_eol_school_id(r)
                        if _sid:
                            school_ids.add(_sid)

            if not school_ids:
                self._log(f'Step3: {prov_name} 无院校数据, 跳过')
                step3_completed.add(pid)
                progress['step3_completed'] = list(step3_completed)
                try:
                    progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
                except Exception as e:
                    self._log(f"  异常: {str(e)[:80]}")
                continue

            self._log(f'Step3: {prov_name}({pid}) {len(school_ids)}校')
            prov_added = 0

            for school_id in sorted(school_ids):
                if self._canceled:
                    break
                for year in years:
                    for luqu_type in [2, 1]:
                        url = (f'{CRAWL_BASE_URLS["eol_api"]}'
                               f'&uri=apidata/api/gk/score/special'
                               f'&year={year}&province_id={pid}&luqu_type={luqu_type}'
                               f'&school_id={school_id}&page=1&size={PAGE_SIZE}')
                        try:
                            data = self._fetch_eol_json_safe(url, BLOCKED_COOLDOWN)
                        except Exception:
                            continue
                        if data is None:
                            continue

                        items = data.get('data', {}).get('item', [])
                        for item in items:
                            rec = self._convert_eol_item(item, prov_name)
                            prov_added += self._merge_eol_record(mt_prov, tg_prov, rec, eol_mt_dedup, eol_tg_dedup)
                        time.sleep(REQUEST_DELAY)
                    time.sleep(REQUEST_DELAY)

            if prov_added > 0:
                self._safe_save_builtin(builtin)
            self._log(f'  {prov_name}: Step3 +{prov_added}条')
            total_added += prov_added
            province_results.setdefault(prov_name, {})['step3'] = prov_added

            step3_completed.add(pid)
            progress['step3_completed'] = list(step3_completed)
            try:
                progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")
            time.sleep(2)
        return total_added, total_pages, total_rate_limits


    def _fetch_eol_json_safe(self, url: str, cooldown: int = 600) -> Optional[Dict]:
        try:
            data = self._fetch_eol_json(url)
        except Exception:
            return None
        if not isinstance(data, dict) or not data:
            # 空字典表示 _safe_json_get 抓取/解析失败，按失败立即返回，
            # 不误判为「接口被封锁」触发无谓的冷却等待。
            return None
        code = str(data.get('code', ''))
        d = data.get('data')
        if d is None or not isinstance(d, dict):
            if code in ('0000', '0') and isinstance(d, list):
                return {'code': code, 'data': {'item': d, 'numFound': 0}}
            self._log(f'  API被封锁, 等待{cooldown}秒...')
            time.sleep(cooldown)
            try:
                data = self._fetch_eol_json(url)
            except Exception:
                return None
            if not isinstance(data, dict):
                return None
            d = data.get('data')
            if d is None or not isinstance(d, dict):
                if code in ('0000', '0') and isinstance(d, list):
                    return {'code': code, 'data': {'item': d, 'numFound': 0}}
                self._log('  仍然被封')
                return None
        return data


    def _eol_block_backoff_seconds(self, code, msg, block_retry, blocked_cooldown, max_retries):
        # v3.13.100 修复(D9)：在封禁判定前区分「网络层失败」与「真封禁」，决定退避秒数。
        # _fetch_eol_json/_fetch_eol_json_safe 请求失败时返回 {} 或 None，
        # 此时 code 为空字符串（空 data 取 code 同样为空），旧逻辑一律判为
        # 疑似封禁，按 blocked_cooldown + retry*120（600 秒起）冷却 5 次，
        # 单个 URL 组合约 70 分钟，网络抖动即拖垮整轮爬取
        if not code:
            # (a) 网络层失败（空数据）：走短退避，不套用封禁冷却
            wait = 10
            self._log(f'  请求失败(网络层), 短退避{wait}秒后重试 '
                      f'({block_retry + 1}/{max_retries})...')
        elif code not in ('0000', '0'):
            # (b) 服务端返回明确错误码：按 API 异常退避（保持原有逻辑）
            wait = 30 + block_retry * 30
            self._log(f'  API异常 code={code} msg={msg}, 等待{wait}秒...')
        else:
            # (c) 正常 code 但数据结构异常：维持封禁冷却（保持原有逻辑）
            wait = blocked_cooldown + block_retry * 120
            self._log(f'  疑似封禁, 等待{wait}秒...')
        return wait

    def _cancellable_sleep(self, wait_seconds):
        # v3.13.100 修复(D9)：等待改为逐秒休眠并检查取消标志，
        # 避免用户点取消后线程仍被 600 秒级冷却阻塞假死
        for _ in range(wait_seconds):
            if self._canceled:
                break
            time.sleep(1)

    def _fetch_eol_json(self, url: str) -> Dict:
        # 复用 _safe_json_get：消除重复的 Request+urlopen+json.loads 样板，
        # 并对空响应/坏字节/非 JSON 做容错（失败返回 {} 而非抛异常中断爬虫）。
        data = self._safe_json_get(
            url, timeout=20,
            extra_headers={
                'Referer': CRAWL_BASE_URLS.get("eol_referer", "https://gaokao.eol.cn/"),
                'Origin': 'https://gaokao.eol.cn',
            },
        )
        return data or {}


    def _convert_eol_school_item(self, item: Dict, province_name: str, year: int, luqu_type: int) -> Dict:
        min_score = item.get('min')
        if min_score in ('-', '', None):
            min_score = None
        else:
            try:
                min_score = int(float(min_score))
            except (ValueError, TypeError):
                min_score = None

        min_section = item.get('min_section')
        if min_section in ('-', '', None, 0):
            min_section = None
        else:
            try:
                min_section = int(float(min_section))
            except (ValueError, TypeError):
                min_section = None

        average = item.get('average')
        if average in ('-', '', None, 0):
            average = None
        else:
            try:
                average = int(float(average))
            except (ValueError, TypeError):
                average = None

        local_type = item.get('local_type_name', '') or item.get('sg_name', '') or ''
        category = self._normalize_category(local_type)
        if category == '物理类' and not local_type and luqu_type == 1:
            category = '历史类'

        rec = {
            'name': item.get('name', ''),
            'major_name': '院校分数线',
            'min': min_score,
            'min_section': min_section,
            'average': average,
            'batch': item.get('local_batch_name', '') or item.get('zslx_name', ''),
            'year': str(year),
            'category': category,
            'province': province_name,
            'source': 'eol.cn',
        }
        if item.get('school_id'):
            rec['school_id'] = str(item['school_id'])
        return rec


    def _convert_eol_item(self, item: Dict, province_name: str) -> Dict:
        min_score = item.get('min')
        if min_score in ('-', '', None):
            min_score = None
        else:
            try:
                min_score = int(float(min_score))
            except (ValueError, TypeError):
                min_score = None

        min_section = item.get('min_section')
        if min_section in ('-', '', None, 0):
            min_section = None
        else:
            try:
                min_section = int(float(min_section))
            except (ValueError, TypeError):
                min_section = None

        average = item.get('average')
        if average in ('-', '', None, 0):
            average = None
        else:
            try:
                average = int(float(average))
            except (ValueError, TypeError):
                average = None

        max_score = item.get('max')
        if max_score in ('-', '', None, 0):
            max_score = None
        else:
            try:
                max_score = int(float(max_score))
            except (ValueError, TypeError):
                max_score = None

        local_type = item.get('local_type_name', '') or item.get('sg_name', '') or ''
        category = self._normalize_category(local_type)

        rec = {
            'name': item.get('name', ''),
            'major_name': item.get('spname') or item.get('sp_name') or '',
            'min': min_score,
            'min_section': min_section,
            'average': average,
            'max': max_score,
            'batch': item.get('local_batch_name', '') or item.get('zslx_name', ''),
            'year': str(item.get('year', '')),
            'category': category,
            'province': province_name,
            'source': 'eol.cn',
        }

        if item.get('sp_fxk'):
            rec['sp_fxk'] = item['sp_fxk']
        if item.get('sp_sxk'):
            rec['sp_sxk'] = item['sp_sxk']
        if item.get('school_id'):
            rec['school_id'] = str(item['school_id'])

        return rec


    def _merge_eol_record(self, mt_prov: Dict, tg_prov: Dict, rec: Dict,
                           mt_dk_cache: Optional[Dict] = None,
                           tg_dk_cache: Optional[Dict] = None) -> int:
        """将一条 eol 记录去重并入 major_toudang / toudang_groups。

        v3.12.0 性能优化：当传入 ``mt_dk_cache`` / ``tg_dk_cache``（持久化去重集合，
        键为 ``(year, category)``）时，使用 O(1) 判重替代原每次调用重建集合的 O(n) 写法；
        未传缓存时退化为逐条扫描（保持旧有语义，兼容所有调用点）。
        命中已有记录时合并补充字段（average/max/ctrl_line/...），返回 0；新增返回 1。
        """
        yr = str(rec.get('year', ''))
        cat = rec.get('category', '物理类')
        if not yr or rec.get('min') is None:
            return 0

        source = rec.get('source', 'eol.cn')
        mt_list = mt_prov.setdefault(yr, {}).setdefault(cat, [])
        dup_key = (rec.get('name', ''), rec.get('major_name', ''),
                  rec.get('min'), rec.get('batch', ''), source)

        if mt_dk_cache is not None:
            dk_set = mt_dk_cache.setdefault((yr, cat), set())
        else:
            dk_set = set()
            for e in mt_list:
                if isinstance(e, dict):
                    dk_set.add((e.get('name', ''), e.get('major_name', ''),
                               e.get('min'), e.get('batch', ''), e.get('source', '')))

        if dup_key not in dk_set:
            mt_list.append(rec)
            dk_set.add(dup_key)
        else:
            for e in mt_list:
                if isinstance(e, dict):
                    ek = (e.get('name', ''), e.get('major_name', ''),
                          e.get('min'), e.get('batch', ''), e.get('source', ''))
                    if ek == dup_key:
                        for field in ['average', 'max', 'ctrl_line', 'school_code', 'sp_fxk', 'sp_sxk', 'eol_school_id', 'school_id']:
                            if rec.get(field) is not None and e.get(field) is None:
                                e[field] = rec[field]
                        break
            return 0

        tg_list = tg_prov.setdefault(yr, {}).setdefault(cat, [])
        tg_key = (rec.get('name', ''), rec.get('min'), source)
        if tg_dk_cache is not None:
            tg_dk = tg_dk_cache.setdefault((yr, cat), set())
        else:
            tg_dk = {(e.get('name', ''), e.get('min'), e.get('source', '')) for e in tg_list if isinstance(e, dict)}
        if tg_key not in tg_dk:
            tg_rec = {k: rec.get(k) for k in ('name', 'min', 'min_section', 'batch', 'source', 'province', 'category')}
            tg_rec['year'] = yr
            if rec.get('average') is not None:
                tg_rec['average'] = rec['average']
            tg_list.append(tg_rec)
            tg_dk.add(tg_key)

        return 1


    def fetch_eol_special_national(self, years: Optional[List[int]] = None) -> Dict[str, Any]:
        """从eol.cn score/special API爬取全国31省专业分数线数据(含平均分/最高分)。

        使用优化参数: size=10避免数据超限(code 1090), 5秒间隔, 页码级断点续爬。
        进度文件与crawl_eol_special.py共享(eol_progress.json), 可互相续爬。

        Args:
            years: 要获取的年份列表，默认[2026, 2025, 2024]

        Returns:
            爬取结果统计
        """
        self._canceled = False
        if years is None:
            years = [2026, 2025, 2024]

        (EOL_PROVINCES, PAGE_SIZE, MAX_PAGES, REQUEST_DELAY, BLOCKED_COOLDOWN,
         MAX_BLOCK_RETRIES, PAUSE_EVERY_PAGES, PAUSE_DURATION) = self._eol_special_config()

        self._log('=== EOL专业分数线全国爬取 (score/special) ===')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        cache_dir = USER_DATA_DIR / "probe_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        progress_file = cache_dir / "eol_progress.json"
        progress = {}
        if progress_file.exists():
            try:
                progress = json.loads(progress_file.read_text(encoding='utf-8-sig'))
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")

        completed = set(progress.get('completed', []))
        page_progress = progress.setdefault('page_progress', {})
        pending = [pid for pid in EOL_PROVINCES if pid not in completed]

        self._log(f'已完成: {len(completed)}省, 待爬取: {len(pending)}省')

        (total_added, total_duplicates, total_pages, total_errors,
         province_results) = self._eol_special_crawl_all(
            builtin, EOL_PROVINCES, pending, years, PAGE_SIZE, MAX_PAGES, REQUEST_DELAY,
            BLOCKED_COOLDOWN, MAX_BLOCK_RETRIES, PAUSE_EVERY_PAGES, PAUSE_DURATION,
            progress, progress_file, completed, page_progress)

        self._log(f'EOL专业分数线爬取完成: +{total_added}条, dup={total_duplicates}, {total_pages}页, 错误{total_errors}次')

        return {
            'eol_special_added': total_added,
            'eol_special_duplicates': total_duplicates,
            'eol_special_pages': total_pages,
            'eol_special_errors': total_errors,
            'eol_special_completed': len(completed),
            'eol_special_total': len(EOL_PROVINCES),
            'provinces': province_results,
            'canceled': self._canceled,
        }


    def _eol_special_config(self):
        EOL_PROVINCES = {
            '11': '北京', '12': '天津', '13': '河北', '14': '山西', '15': '内蒙古',
            '21': '辽宁', '22': '吉林', '23': '黑龙江', '31': '上海', '32': '江苏',
            '33': '浙江', '34': '安徽', '35': '福建', '36': '江西', '37': '山东',
            '41': '河南', '42': '湖北', '43': '湖南', '44': '广东', '45': '广西',
            '46': '海南', '50': '重庆', '51': '四川', '52': '贵州', '53': '云南',
            '54': '西藏', '61': '陕西', '62': '甘肃', '63': '青海', '64': '宁夏',
            '65': '新疆',
        }

        PAGE_SIZE = 10
        MAX_PAGES = 400
        REQUEST_DELAY = 5
        BLOCKED_COOLDOWN = 600
        MAX_BLOCK_RETRIES = 5
        PAUSE_EVERY_PAGES = 120
        PAUSE_DURATION = 180

        self._log('=== EOL专业分数线全国爬取 (score/special) ===')
        return (
            EOL_PROVINCES, PAGE_SIZE, MAX_PAGES, REQUEST_DELAY,
            BLOCKED_COOLDOWN, MAX_BLOCK_RETRIES, PAUSE_EVERY_PAGES,
            PAUSE_DURATION,
        )


    def _eol_special_crawl_all(
        self, builtin, EOL_PROVINCES, pending, years, PAGE_SIZE, MAX_PAGES,
        REQUEST_DELAY, BLOCKED_COOLDOWN, MAX_BLOCK_RETRIES, PAUSE_EVERY_PAGES,
        PAUSE_DURATION, progress, progress_file, completed, page_progress,
    ):
        total_added = 0
        total_duplicates = 0
        total_pages = 0
        total_errors = 0
        province_results = {}

        def _build_dedup_set(mt_list):
            dk = set()
            for e in mt_list:
                if isinstance(e, dict):
                    dk.add((e.get('name', ''), e.get('major_name', ''),
                           e.get('min'), e.get('batch', ''), e.get('source', '')))
            return dk

        def _build_tg_dedup_set(tg_list):
            dk = set()
            for e in tg_list:
                if isinstance(e, dict):
                    dk.add((e.get('name', ''), e.get('min'), e.get('source', '')))
            return dk

        def _merge_with_cache(mt_prov, tg_prov, rec, mt_dk_cache, tg_dk_cache):
            yr = str(rec.get('year', ''))
            cat = rec.get('category', '物理类')
            if not yr or rec.get('min') is None:
                return 0

            mt_list = mt_prov.setdefault(yr, {}).setdefault(cat, [])
            source = rec.get('source', 'eol.cn')
            dup_key = (rec.get('name', ''), rec.get('major_name', ''),
                      rec.get('min'), rec.get('batch', ''), source)

            cache_key_mt = (yr, cat)
            if cache_key_mt not in mt_dk_cache:
                mt_dk_cache[cache_key_mt] = _build_dedup_set(mt_list)
            dk_set = mt_dk_cache[cache_key_mt]

            if dup_key not in dk_set:
                mt_list.append(rec)
                dk_set.add(dup_key)
            else:
                for e in mt_list:
                    if isinstance(e, dict):
                        ek = (e.get('name', ''), e.get('major_name', ''),
                              e.get('min'), e.get('batch', ''), e.get('source', ''))
                        if ek == dup_key:
                            for field in ['average', 'max', 'ctrl_line', 'school_code', 'sp_fxk', 'sp_sxk', 'eol_school_id', 'school_id']:
                                if rec.get(field) is not None and e.get(field) is None:
                                    e[field] = rec[field]
                            break
                return 0

            tg_list = tg_prov.setdefault(yr, {}).setdefault(cat, [])
            cache_key_tg = (yr, cat)
            if cache_key_tg not in tg_dk_cache:
                tg_dk_cache[cache_key_tg] = _build_tg_dedup_set(tg_list)
            tg_dk = tg_dk_cache[cache_key_tg]

            tg_key = (rec.get('name', ''), rec.get('min'), source)
            if tg_key not in tg_dk:
                tg_rec = {k: rec.get(k) for k in ('name', 'min', 'min_section', 'batch', 'source', 'province', 'category')}
                tg_rec['year'] = yr
                if rec.get('average') is not None:
                    tg_rec['average'] = rec['average']
                tg_list.append(tg_rec)
                tg_dk.add(tg_key)

            return 1

        def _request_with_block_check(url):
            for block_retry in range(MAX_BLOCK_RETRIES):
                try:
                    data = self._fetch_eol_json(url)
                except Exception as e:
                    self._log(f'  请求异常: {str(e)[:60]}')
                    self._cancellable_sleep(10 + block_retry * 10)
                    continue

                code = str(data.get('code', ''))
                if code == '1064':
                    raise Exception(f'接口已停用: {data.get("message", "")}')
                if code == '1090':
                    raise Exception(f'数据超限: {data.get("message", "")}')

                d = data.get('data')
                if d is None or not isinstance(d, dict):
                    if code in ('0000', '0') and isinstance(d, list):
                        return {'code': code, 'data': {'item': d, 'numFound': 0}}
                    msg = data.get('message', '')
                    # v3.13.100 修复(D9)：退避决策移入 _eol_block_backoff_seconds，
                    # 网络层失败走短退避，不再误套封禁冷却；等待改为可中断休眠
                    wait = self._eol_block_backoff_seconds(
                        code, msg, block_retry, BLOCKED_COOLDOWN, MAX_BLOCK_RETRIES)
                    self._cancellable_sleep(wait)
                    continue
                return data
            raise Exception(f'API异常, 已重试{MAX_BLOCK_RETRIES}次')

        for pid in pending:
            if self._canceled:
                break
            prov_name = EOL_PROVINCES[pid]
            self._log(f'{prov_name}({pid})')

            mt_prov = builtin.setdefault('major_toudang', {}).setdefault(prov_name, {})
            tg_prov = builtin.setdefault('toudang_groups', {}).setdefault(prov_name, {})
            mt_dk_cache = {}
            tg_dk_cache = {}

            prov_added = 0
            prov_duplicates = 0
            prov_pages = 0
            all_done = True

            for year in years:
                for luqu_type in [2, 1]:
                    if self._canceled:
                        break
                    pp_key = f'{pid}_{year}_{luqu_type}'
                    start_page = page_progress.get(pp_key, 1)
                    page = start_page

                    if start_page > 1:
                        self._log(f'  续爬 {prov_name} y={year} lt={luqu_type} from page={start_page}')

                    while True:
                        if self._canceled:
                            all_done = False
                            break
                        url = (f'{CRAWL_BASE_URLS["eol_api"]}'
                               f'&uri=apidata/api/gk/score/special'
                               f'&year={year}&province_id={pid}&luqu_type={luqu_type}'
                               f'&page={page}&size={PAGE_SIZE}')
                        try:
                            data = _request_with_block_check(url)
                        except Exception as e:
                            self._log(f'  Error: {str(e)[:80]}')
                            total_errors += 1
                            all_done = False
                            page_progress[pp_key] = page
                            try:
                                progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
                            except Exception as e:
                                self._log(f"  异常: {str(e)[:80]}")
                            break

                        items = data.get('data', {}).get('item', [])
                        total = data.get('data', {}).get('numFound', 0)
                        if not items:
                            page_progress[pp_key] = page
                            try:
                                progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
                            except Exception as e:
                                self._log(f"  异常: {str(e)[:80]}")
                            break

                        prov_pages += 1
                        for item in items:
                            rec = self._convert_eol_item(item, prov_name)
                            added = _merge_with_cache(mt_prov, tg_prov, rec, mt_dk_cache, tg_dk_cache)
                            if added:
                                prov_added += 1
                            else:
                                prov_duplicates += 1

                        if page % 40 == 0:
                            self._log(f'  {prov_name} y={year} lt={luqu_type} page={page}/{(total + PAGE_SIZE - 1) // PAGE_SIZE} +{prov_added}')
                            self._safe_save_builtin(builtin)
                            page_progress[pp_key] = page
                            try:
                                progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
                            except Exception as e:
                                self._log(f"  异常: {str(e)[:80]}")

                        if len(items) < PAGE_SIZE or page * PAGE_SIZE >= total or page >= MAX_PAGES:
                            page_progress[pp_key] = page + 1
                            try:
                                progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
                            except Exception as e:
                                self._log(f"  异常: {str(e)[:80]}")
                            break
                        page += 1
                        time.sleep(REQUEST_DELAY)

                        if page % PAUSE_EVERY_PAGES == 0:
                            self._log(f'  主动暂停{PAUSE_DURATION}秒 (已爬{page}页, +{prov_added}条)')
                            self._safe_save_builtin(builtin)
                            page_progress[pp_key] = page
                            try:
                                progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
                            except Exception as e:
                                self._log(f"  异常: {str(e)[:80]}")
                            time.sleep(PAUSE_DURATION)
                    time.sleep(REQUEST_DELAY)

            if prov_added > 0 or prov_pages > 0:
                self._safe_save_builtin(builtin)
            self._log(f'  {prov_name}: +{prov_added}条 dup={prov_duplicates} ({prov_pages}页)')

            total_added += prov_added
            total_duplicates += prov_duplicates
            total_pages += prov_pages
            province_results[prov_name] = {'added': prov_added, 'duplicates': prov_duplicates, 'pages': prov_pages}

            if all_done and not self._canceled:
                completed.add(pid)
                progress['completed'] = list(completed)
                try:
                    progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
                except Exception as e:
                    self._log(f"  异常: {str(e)[:80]}")
            else:
                self._log(f'  {prov_name}: 部分完成, 下次将续爬')

            time.sleep(300)
        return total_added, total_duplicates, total_pages, total_errors, province_results
