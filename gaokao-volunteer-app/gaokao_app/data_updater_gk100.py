# -*- coding: utf-8 -*-
"""Gk100Mixin —— gk100.com 数据源

v3.13.74 结构重构：本文件由 data_updater.py（原 6043 行单文件）机械拆解而来，
承载「gk100.com 数据源抓取与全国批次」，通过 Mixin 注入 DataUpdater —— 对外 API 与调用方式完全不变。
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

try:
    import orjson
except ImportError:
    orjson = None

from .config import (
    CRAWL_BASE_URLS,
    HLJ_PROVINCE_CODE,
    USER_DATA_DIR,
)

# 公共基建（常量 / SSL 上下文 / 模块级辅助函数）统一在 data_updater_base 定义，
# 各 Mixin 通过星号导入复用，避免同一份常量在 8 个模块里重复八遍。
from .data_updater_base import *  # noqa: F401,F403


class Gk100Mixin:
    """gk100.com 数据源抓取与全国批次

    本 Mixin 不单独实例化，由 ``data_updater.DataUpdater`` 组合继承。
    方法体内的 ``self.xxx`` 调用由 MRO 解析到任意兄弟 Mixin，功能不变。
    """

    def _gk100_http_search_id(self, name: str) -> Optional[str]:
        keyword = urllib.parse.quote(name)
        url = f'{CRAWL_BASE_URLS["gk100_base"]}/daxueku?school_name={keyword}'
        try:
            req = urllib.request.Request(url, headers=_HEADERS)
            with urllib.request.urlopen(req, timeout=10, context=_ctx) as resp:
                html = resp.read().decode('utf-8', errors='replace')
            cards = re.findall(r'<a\s+href="/daxueku/(\d+)"[^>]*>(.*?)</a>', html, re.DOTALL)
            for sid, content in cards:
                texts = re.findall(r'>([^<]+)<', content)
                texts = [t.strip() for t in texts if t.strip() and len(t.strip()) > 1]
                if texts and texts[0] == name:
                    return sid
            if cards:
                return cards[0][0]
        except Exception as e:
            self._log(f"  异常: {str(e)[:80]}")
            pass
        return None


    @staticmethod
    def _gk100_parse_score_number(text: str) -> int:
        text = text.replace('以上', '').replace('以内', '').replace('—', '').replace('-', '').strip()
        try:
            return int(text)
        except (ValueError, TypeError):
            return 0


    def _gk100_parse_xuexiaofen(self, html: str, school_name: str) -> List[Dict]:
        from html.parser import HTMLParser

        class _TableParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.in_td = self.in_th = self.in_table = False
                self.ct = ''
                self.rows = []
                self.cr = []

            def handle_starttag(self, tag, a):
                if tag == 'table':
                    self.in_table = True
                    self.rows = []
                if tag == 'tr':
                    self.cr = []
                if tag == 'td' and self.in_table:
                    self.in_td = True
                    self.ct = ''
                if tag == 'th' and self.in_table:
                    self.in_th = True
                    self.ct = ''

            def handle_endtag(self, tag):
                if tag == 'table':
                    self.in_table = False
                if tag == 'td' and self.in_td:
                    self.in_td = False
                    self.cr.append(self.ct.strip())
                if tag == 'th' and self.in_th:
                    self.in_th = False
                    self.cr.append(self.ct.strip())
                if tag == 'tr':
                    if self.cr:
                        self.rows.append(self.cr)

            def handle_data(self, d):
                if self.in_td or self.in_th:
                    self.ct += d

        p = _TableParser()
        p.feed(html)
        if len(p.rows) < 3:
            return []

        year_row = min_score_row = rank_row = avg_row = avg_rank_row = batch_row = None
        for row in p.rows:
            if not row:
                continue
            first = row[0] if row else ''
            row_text = ' '.join(row)
            if not year_row and ('年' in first or ('年' in row_text and first == '')):
                year_row = row
            elif '最低分' in first:
                min_score_row = row
            elif '最低位次' in first:
                rank_row = row
            elif '平均分' in first and '位次' not in first:
                avg_row = row
            elif '平均位次' in first:
                avg_rank_row = row
            elif '批次' in first:
                batch_row = row

        if not year_row or not min_score_row:
            return []

        _psn = self._gk100_parse_score_number
        records = []
        for col_idx in range(1, len(year_row)):
            year_text = year_row[col_idx] if col_idx < len(year_row) else ''
            year_match = re.search(r'(\d{4})', year_text)
            if not year_match:
                continue
            year = year_match.group(1)
            min_score = _psn(min_score_row[col_idx]) if min_score_row and col_idx < len(min_score_row) else 0
            rank = _psn(rank_row[col_idx]) if rank_row and col_idx < len(rank_row) else 0
            avg_score = _psn(avg_row[col_idx]) if avg_row and col_idx < len(avg_row) else 0
            avg_rank = _psn(avg_rank_row[col_idx]) if avg_rank_row and col_idx < len(avg_rank_row) else 0
            batch = batch_row[col_idx] if batch_row and col_idx < len(batch_row) else ''

            if min_score > 0:
                rec = {
                    'name': school_name, 'min': min_score,
                    'min_section': rank if rank > 0 else None,
                    'year': year, 'category': '物理类',
                    'batch': batch if batch else '本科批',
                    'source': 'gk100.com/xuexiaofen',
                    'local_type_name': '物理类',
                }
                if avg_score > 0:
                    rec['average'] = avg_score
                if avg_rank > 0:
                    rec['avg_section'] = avg_rank
                records.append(rec)
        return records


    def fetch_gk100_playwright(self, province: str = '黑龙江',
                                max_schools: int = 0) -> Dict[str, Any]:
        """从gk100.com爬取院校分数线数据（两步法）

        Step1: HTTP搜索获取所有院校ID（快速，~0.1秒/所）
        Step2: DrissionPage渲染xuexiaofen页面获取多年分数线（含平均分/平均位次）

        进度保存在gk100_final_progress.json，支持断点续爬。

        Args:
            province: 省份，默认黑龙江
            max_schools: 最多处理院校数，0=全部

        Returns:
            爬取结果统计
        """
        self._canceled = False
        self._log('=== 从gk100.com爬取院校分数线（两步法） ===')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        mt = builtin.setdefault('major_toudang', {}).setdefault(province, {})
        tg = builtin.setdefault('toudang_groups', {}).setdefault(province, {})

        all_schools = self._gk100_collect_schools(mt, builtin)

        progress_file = os.path.join(os.path.dirname(self.builtin_file), 'gk100_final_progress.json')
        progress = {}
        if os.path.exists(progress_file):
            try:
                with open(progress_file, 'r', encoding='utf-8-sig') as f:
                    progress = json.load(f)
            except Exception:
                progress = {}

        id_cache = progress.get('id_cache', {})
        search_done = set(progress.get('search_done', []))
        crawl_done = set(progress.get('crawl_done', []))

        search_found, search_fail = self._gk100_step1_search(
            all_schools, id_cache, search_done, progress, progress_file)

        to_crawl = [(name, id_cache[name]) for name in sorted(id_cache.keys()) if name not in crawl_done]
        if max_schools > 0:
            to_crawl = to_crawl[:max_schools]

        if not to_crawl:
            self._log('所有院校已爬取，无需操作')
            return {'new_items': 0, 'new_schools': 0, 'search_found': search_found,
                    'id_cache_size': len(id_cache), 'done': True}

        try:
            from DrissionPage import ChromiumOptions, ChromiumPage
        except ImportError:
            self._log('DrissionPage未安装，请执行: pip install DrissionPage')
            return {'error': 'DrissionPage not installed', 'search_found': search_found,
                    'id_cache_size': len(id_cache)}

        co = ChromiumOptions()
        co.set_argument('--no-sandbox')
        co.set_argument('--disable-gpu')
        page = ChromiumPage(co)

        mt_dedup, tg_dedup = self._gk100_build_dedup(mt, tg)

        total_new, new_schools, has_data, no_data, errors = self._gk100_step2_loop(
            page, to_crawl, mt, tg, mt_dedup, tg_dedup, crawl_done, progress, progress_file, builtin)

        page.quit()

        progress['crawl_done'] = list(crawl_done)
        try:
            with open(progress_file, 'w', encoding='utf-8') as f:
                json.dump(progress, f, ensure_ascii=False)
        except OSError as e:
            self._log(f'  进度写入失败: {e}')

        if total_new > 0:
            self._safe_save_builtin(builtin)

        self._log(f'GK100爬取{"取消" if self._canceled else "完成"}: '
                  f'+{total_new}条, +{new_schools}所院校')
        self._log(f'有数据: {has_data}, 无数据: {no_data}, 错误: {errors}')
        self._log(f'ID搜索: 找到{search_found}, 总缓存{len(id_cache)}')
        bk_c, zk_c, _, _ = self._log_coverage(builtin)

        return {
            'new_items': total_new,
            'new_schools': new_schools,
            'has_data': has_data,
            'no_data': no_data,
            'api_errors': errors,
            'total_probed': len(to_crawl),
            'search_found': search_found,
            'search_fail': search_fail,
            'id_cache_size': len(id_cache),
            'bk_covered': bk_c,
            'zk_covered': zk_c,
        }


    def _gk100_collect_schools(self, mt, builtin):
        all_schools = set()
        for yr_data in mt.values():
            if not isinstance(yr_data, dict):
                continue
            for cat_list in yr_data.values():
                if not isinstance(cat_list, list):
                    continue
                for item in cat_list:
                    if isinstance(item, dict) and item.get('name'):
                        all_schools.add(item['name'])
        sdb = builtin.get('school_database', {})
        for s in sdb.get('all', []):
            if isinstance(s, dict) and s.get('name'):
                all_schools.add(s['name'])
        return all_schools


    def _gk100_step1_search(self, all_schools, id_cache, search_done, progress, progress_file):
        to_search = sorted([n for n in all_schools if n not in id_cache and n not in search_done])
        self._log(f'Step 1: HTTP搜索院校ID — 待搜索{len(to_search)}所, 已有{len(id_cache)}个ID')

        search_found = 0
        search_fail = 0
        for i, name in enumerate(to_search):
            if self._canceled:
                self._log('Step 1 用户取消')
                break
            sid = self._gk100_http_search_id(name)
            if sid:
                id_cache[name] = sid
                search_found += 1
            else:
                search_done.add(name)
                search_fail += 1

            if (i + 1) % 25 == 0:
                progress['id_cache'] = id_cache
                progress['search_done'] = list(search_done)
                try:
                    with open(progress_file, 'w', encoding='utf-8') as f:
                        json.dump(progress, f, ensure_ascii=False)
                except OSError as e:
                    self._log(f'  进度写入失败: {e}')
                if self._progress_callback:
                    self._progress_callback(i + 1, len(to_search), f'搜索ID {i+1}/{len(to_search)}')
            time.sleep(0.05)

        progress['id_cache'] = id_cache
        progress['search_done'] = list(search_done)
        try:
            with open(progress_file, 'w', encoding='utf-8') as f:
                json.dump(progress, f, ensure_ascii=False)
        except OSError as e:
            self._log(f'  进度写入失败: {e}')

        self._log(f'Step 1 完成: 找到{search_found}个ID, 未找到{search_fail}, 总ID缓存{len(id_cache)}')
        return search_found, search_fail


    def _gk100_build_dedup(self, mt, tg):
        mt_dedup = {}
        for yr, yd in mt.items():
            if not isinstance(yd, dict):
                continue
            for cat, entries in yd.items():
                if not isinstance(entries, list):
                    continue
                s = set()
                for e in entries:
                    if isinstance(e, dict):
                        s.add((e.get('name', ''), e.get('group_name', ''), e.get('min'), e.get('batch', '')))
                mt_dedup[(yr, cat)] = s

        tg_dedup = {}
        for yr, yd in tg.items():
            if not isinstance(yd, dict):
                continue
            for cat, entries in yd.items():
                if not isinstance(entries, list):
                    continue
                s = set()
                for e in entries:
                    if isinstance(e, dict):
                        s.add((e.get('name', ''), e.get('min', 0)))
                tg_dedup[(yr, cat)] = s
        return mt_dedup, tg_dedup


    def _gk100_step2_loop(self, page, to_crawl, mt, tg, mt_dedup, tg_dedup, crawl_done, progress, progress_file, builtin):
        total_new = 0
        new_schools = 0
        has_data = 0
        no_data = 0
        errors = 0
        save_counter = 0

        for i, (name, sid) in enumerate(to_crawl):
            if self._canceled:
                self._log('Step 2 用户取消')
                break

            if self._progress_callback:
                self._progress_callback(i + 1, len(to_crawl), f'GK100 {name}')

            school_added = 0
            school_has_data = False
            for wenli_val, cat_name in [(1, '物理类'), (2, '历史类')]:
                try:
                    url = (f'{CRAWL_BASE_URLS["gk100_base"]}/daxueku/xuexiaofen_{sid}.htm'
                           f'?procode={HLJ_PROVINCE_CODE}&wenli={wenli_val}')
                    page.get(url)
                    time.sleep(2)

                    html = page.html
                    records = self._gk100_parse_xuexiaofen(html, name)

                    if records:
                        school_has_data = True
                        for r in records:
                            r['category'] = cat_name
                            r['local_type_name'] = cat_name
                            yr = str(r.get('year', '2026'))
                            cat = r.get('category', '物理类')
                            yr_data = mt.setdefault(yr, {})
                            cat_list = yr_data.setdefault(cat, [])

                            dedup_key = (r['name'], r.get('group_name', ''), r['min'], r.get('batch', ''))
                            dk_set = mt_dedup.setdefault((yr, cat), set())
                            if dedup_key in dk_set:
                                for e in cat_list:
                                    if isinstance(e, dict) and (e.get('name', ''), e.get('group_name', ''), e.get('min'), e.get('batch', '')) == dedup_key:
                                        if r.get('min_section') and not e.get('min_section'):
                                            e['min_section'] = r['min_section']
                                        if r.get('average') and not e.get('average'):
                                            e['average'] = r['average']
                                        if r.get('avg_section') and not e.get('avg_section'):
                                            e['avg_section'] = r['avg_section']
                                        break
                            else:
                                cat_list.append(r)
                                dk_set.add(dedup_key)
                                total_new += 1
                                school_added += 1

                            tg_entry = tg.setdefault(yr, {}).setdefault(cat, [])
                            tg_dup = (r['name'], r.get('min', 0))
                            tg_dk = tg_dedup.setdefault((yr, cat), set())
                            if tg_dup not in tg_dk:
                                tg_entry.append({k: r.get(k) for k in ('name', 'min', 'min_section', 'batch', 'source', 'local_type_name')})
                                tg_entry[-1]['year'] = yr
                                tg_dk.add(tg_dup)
                except Exception as e:
                    errors += 1
                    self._log(f'  {name}({cat_name}): 错误 {str(e)[:50]}')

            if school_added > 0:
                has_data += 1
                new_schools += 1
                self._log(f'  {name}: +{school_added}条')
            elif not school_has_data:
                no_data += 1

            crawl_done.add(name)
            save_counter += 1

            if save_counter >= 50:
                save_counter = 0
                progress['crawl_done'] = list(crawl_done)
                try:
                    with open(progress_file, 'w', encoding='utf-8') as f:
                        json.dump(progress, f, ensure_ascii=False)
                except OSError as e:
                    self._log(f'  进度写入失败: {e}')
                if total_new > 0:
                    self._safe_save_builtin(builtin)
                self._log(f'  进度: {i+1}/{len(to_crawl)}, 新增{total_new}, 无数据{no_data}, 错误{errors}')

        page.quit()
        return total_new, new_schools, has_data, no_data, errors


    def _gk100_fetch_page(self, url):
        req = urllib.request.Request(url, headers={
            'User-Agent': _USER_AGENT,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        })
        with urllib.request.urlopen(req, timeout=20, context=_ctx) as resp:
            return resp.read().decode('utf-8', errors='replace')


    def _gk100_parse_table(self, html):

        results = []
        tables = re.findall(r'<table[^>]*>(.*?)</table>', html, re.S)
        for t in tables:
            rows = re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.S)
            for row in rows:
                cells = re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', row, re.S)
                cells = [re.sub(r'<[^>]+>', '', c).strip() for c in cells]
                if any(c for c in cells):
                    results.append(cells)
        return results


    def _gk100_normalize_name(self, name):

        name = re.sub(r'第\d+组', '', name)
        name = re.sub(r'\(中外合作\)', '', name)
        name = re.sub(r'\(国家专项\)', '', name)
        name = re.sub(r'\(地方专项\)', '', name)
        name = re.sub(r'\(振兴龙江计划\)', '', name)
        name = re.sub(r'\(预科\)', '', name)
        name = name.strip()
        return name


    def fetch_gk100_supplement(self) -> Dict[str, Any]:
        """从gk100.com爬取全国院校在黑龙江省的录取分数线数据做补充

        数据来源: gk100.com/luqu/quanguo_23.htm (全国院校在黑龙江分数线排名)
        覆盖: 2025年 物理类/历史类 本科批/专科批 (每个类别前100条)

        完整流程:
          Step1 - 爬取gk100全国院校在黑龙江分数线排名(4个类别)
          Step2 - 爬取gk100省内院校在黑龙江分数线(4个类别)
          Step3 - 从major_toudang重建toudang_groups

        Returns:
            爬取结果统计
        """

        self._canceled = False
        self._log('=== 从gk100.com补充全国院校黑龙江录取数据 ===')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        mt = builtin.setdefault('major_toudang', {}).setdefault('黑龙江', {})
        tg = builtin.setdefault('toudang_groups', {}).setdefault('黑龙江', {})

        # v3.12.0: 统一预构建去重缓存（覆盖已有数据）
        mt_dedup, tg_dedup = self._seed_dedup_caches(mt, tg)

        gk100_added = 0
        gk100_pages = 0
        gk100_errors = 0

        base_url = CRAWL_BASE_URLS.get('gk100_quanguo', 'https://www.gk100.com/luqu/quanguo_23.htm')
        li_base_url = CRAWL_BASE_URLS.get('gk100_liquanguo', 'https://www.gk100.com/luqu/liquanguo_23.htm')

        pages_config = [
            ('全国-物理类-本科批', base_url, 4, 60),
            ('全国-历史类-本科批', base_url, 2, 60),
            ('全国-物理类-专科批', base_url, 4, 70),
            ('全国-历史类-专科批', base_url, 2, 70),
            ('省内-物理类-本科批', li_base_url, 4, 60),
            ('省内-历史类-本科批', li_base_url, 2, 60),
            ('省内-物理类-专科批', li_base_url, 4, 70),
            ('省内-历史类-专科批', li_base_url, 2, 70),
        ]

        task_idx = 0
        total_tasks = len(pages_config)

        for label, base, sub_id, admit_type in pages_config:
            if self._canceled:
                break
            task_idx += 1

            # 旧代码 if '省内'/else 两分支 URL 完全相同，属复制粘贴遗留；
            # 保留单一赋值，语义不变但去掉误导性的空判断。
            url = f'{base}?sub_id={sub_id}&admit_order_type={admit_type}'

            if self._progress_callback:
                self._progress_callback(task_idx, total_tasks, f'GK100 {label}')

            self._log(f'--- {label} ---')

            try:
                html = self._gk100_fetch_page(url)
                gk100_pages += 1
            except Exception as e:
                self._log(f'  爬取失败: {str(e)[:80]}')
                gk100_errors += 1
                continue

            rows = self._gk100_parse_table(html)
            if len(rows) < 2:
                self._log('  无数据行')
                continue

            page_new = 0

            # v3.13.57：改为优先从页面解析真实年份（标题一般形如「2026年全国院校在黑龙江…」），
            # 解析不到才回退常量。原先硬编码 '2025' 会把页面上的新年数据错标成旧年。
            _ym = re.search(r'(20\d{2})\s*年', html or '')
            year = _ym.group(1) if _ym else _DEFAULT_CRAWL_YEAR
            cat = '物理类' if sub_id == 4 else '历史类'
            batch = '本科批' if admit_type == 60 else '专科批'

            for row in rows[1:]:
                if len(row) < 7:
                    continue

                school_raw = row[1] if len(row) > 1 else ''
                score_str = row[-2] if len(row) >= 2 else ''
                rank_str = row[-1] if len(row) >= 1 else ''

                school_name = self._gk100_normalize_name(school_raw)
                if not school_name:
                    continue

                try:
                    min_score = int(score_str)
                except (ValueError, TypeError):
                    continue

                min_rank = None
                try:
                    min_rank = int(rank_str)
                except (ValueError, TypeError):
                    pass

                rec = {
                    'name': school_name,
                    'major_name': '院校分数线',
                    'min': min_score,
                    'min_section': min_rank,
                    'batch': batch,
                    'year': year,
                    'category': cat,
                    'province': '黑龙江',
                    'source': 'gk100',
                }

                mt_entry = mt.setdefault(year, {}).setdefault(cat, [])
                # v3.13.100 修复(D4)：判重键的 min 必须用 int 原值。播种集合
                # (data_updater_core._seed_dedup_caches) 中 min 以 int 原样入键，
                # 旧写法 str(min_score) 产生 '600' != 600，判重恒失效，
                # 导致同一批 gk100 记录每次运行都重复追加
                dup_key = (school_name, '院校分数线', min_score, batch)
                dk_set = mt_dedup.setdefault((year, cat), set())
                if dup_key not in dk_set:
                    mt_entry.append(rec)
                    dk_set.add(dup_key)
                    page_new += 1

                tg_entry = tg.setdefault(year, {}).setdefault(cat, [])
                tg_rec = {k: rec.get(k) for k in ('name', 'min', 'min_section', 'batch', 'source', 'province')}
                tg_rec['year'] = year
                tg_rec['category'] = cat
                # v3.12.0: 复用持久化集合 O(1) 判重，替代每次重建集合的 O(n²) 写法
                self._append_dedup_tg(tg_entry, tg_rec, tg_dedup, (year, cat))

            gk100_added += page_new
            if page_new > 0:
                self._log(f'  +{page_new}条')
            else:
                self._log('  无新增')

            time.sleep(1)

        self._log(f'GK100爬取: {gk100_pages}页, +{gk100_added}条, 错误{gk100_errors}次')

        self._log('── 从专业数据重建投档组 ──')
        tg_rebuilt = self._rebuild_toudang_groups_from_mt(mt, tg, {})

        if gk100_added > 0 or tg_rebuilt > 0:
            self._safe_save_builtin(builtin)

        bk_c, zk_c = self._count_coverage(builtin)
        sdb = builtin.get('school_database', {}).get('all', [])
        if not isinstance(sdb, list):
            sdb = []
        bk_all = sum(1 for s in sdb if isinstance(s, dict) and s.get('level') == '本科')
        zk_all = sum(1 for s in sdb if isinstance(s, dict) and s.get('level') != '本科')

        self._log(f'覆盖: 本科{bk_c}/{bk_all}, 专科{zk_c}/{zk_all}')

        return {
            'gk100_added': gk100_added,
            'gk100_pages': gk100_pages,
            'gk100_errors': gk100_errors,
            'tg_rebuilt': tg_rebuilt,
            'bk_covered': bk_c,
            'zk_covered': zk_c,
            'bk_total': bk_all,
            'zk_total': zk_all,
            'canceled': self._canceled,
        }


    def fetch_gk100_national(self) -> Dict[str, Any]:
        """从gk100.com爬取全国多省份的院校录取分数线数据。

        数据来源: gk100.com/luqu/quanguo_{pid}.htm (全国院校分数线排名)
        覆盖: 2025+2024年 物理类/历史类 本科批/专科批 (每个类别前100条)

        Returns:
            爬取结果统计
        """
        self._canceled = False

        PROVINCES_GK100, PAGES_CONFIG = self._gk100_national_config()

        self._log('=== GK100全国多省份录取数据爬取 ===')
        self._log(f'目标省份: {len(PROVINCES_GK100)}个')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        cache_dir = USER_DATA_DIR / "probe_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        progress_file = cache_dir / "gk100_national_progress.json"
        progress = {}
        if progress_file.exists():
            try:
                progress = json.loads(progress_file.read_text(encoding='utf-8-sig'))
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")
        completed_provinces = set(progress.get('completed_provinces', []))

        total_added = 0
        total_pages = 0
        total_errors = 0
        province_results = {}

        for pid, prov_name in PROVINCES_GK100.items():
            if self._canceled:
                break
            if pid in completed_provinces:
                self._log(f'{prov_name}({pid}) 已完成, 跳过')
                continue
            prov_added, prov_pages, prov_errors = self._gk100_national_crawl_province(
                builtin, pid, prov_name, PAGES_CONFIG)
            total_added += prov_added
            total_pages += prov_pages
            total_errors += prov_errors
            province_results[prov_name] = {'added': prov_added, 'pages': prov_pages, 'errors': prov_errors}
            completed_provinces.add(pid)
            progress['completed_provinces'] = list(completed_provinces)
            try:
                progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")

        if total_added > 0:
            self._log(f'GK100全国爬取完成: +{total_added}条, {total_pages}页, 错误{total_errors}次, 覆盖{len(province_results)}省')
        else:
            self._log('GK100全国爬取完成: 无新数据')

        return {
            'gk100_added': total_added,
            'gk100_pages': total_pages,
            'gk100_errors': total_errors,
            'provinces': province_results,
            'canceled': self._canceled,
        }


    def _gk100_national_config(self):
        PROVINCES_GK100 = {
            '12': '天津', '13': '河北', '14': '山西', '15': '内蒙古',
            '21': '辽宁', '23': '黑龙江', '32': '江苏',
            '33': '浙江', '34': '安徽', '35': '福建', '36': '江西', '37': '山东',
            '42': '湖北', '43': '湖南', '44': '广东', '45': '广西',
            '46': '海南', '50': '重庆', '51': '四川', '52': '贵州',
            '62': '甘肃', '64': '宁夏',
        }

        PAGES_CONFIG = [
            ('quanguo', '全国', 4, 60, '物理类', '本科批'),
            ('quanguo', '全国', 2, 60, '历史类', '本科批'),
            ('quanguo', '全国', 4, 70, '物理类', '专科批'),
            ('quanguo', '全国', 2, 70, '历史类', '专科批'),
            ('liquanguo', '省内', 4, 60, '物理类', '本科批'),
            ('liquanguo', '省内', 2, 60, '历史类', '本科批'),
            ('liquanguo', '省内', 4, 70, '物理类', '专科批'),
            ('liquanguo', '省内', 2, 70, '历史类', '专科批'),
        ]

        self._log('=== GK100全国多省份录取数据爬取 ===')
        return PROVINCES_GK100, PAGES_CONFIG


    def _gk100_national_crawl_province(self, builtin, pid, prov_name, PAGES_CONFIG):
        self._log(f'--- {prov_name}({pid}) ---')

        mt_prov = builtin.setdefault('major_toudang', {}).setdefault(prov_name, {})
        tg_prov = builtin.setdefault('toudang_groups', {}).setdefault(prov_name, {})

        prov_added = 0
        prov_pages = 0
        prov_errors = 0

        for page_type, scope, sub_id, admit_type, cat, batch in PAGES_CONFIG:
            if self._canceled:
                break

            if page_type == 'quanguo':
                url = f'{CRAWL_BASE_URLS["gk100_base"]}/luqu/quanguo_{pid}.htm?sub_id={sub_id}&admit_order_type={admit_type}'
            else:
                url = f'{CRAWL_BASE_URLS["gk100_base"]}/luqu/liquanguo_{pid}.htm?sub_id={sub_id}&admit_order_type={admit_type}'

            try:
                html = self._gk100_fetch_page(url)
                prov_pages += 1
            except Exception as e:
                self._log(f'  {scope}-{cat}-{batch}: 爬取失败 {str(e)[:50]}')
                prov_errors += 1
                continue

            if '暂未公布' in html:
                continue

            rows = self._gk100_parse_table(html)
            if len(rows) < 2:
                continue

            header = rows[0] if rows else []
            year_cols = {}
            for i, h in enumerate(header):
                if '2025' in h and '最低分' in h:
                    year_cols['2025_score'] = i
                elif '2024' in h and '最低分' in h:
                    year_cols['2024_score'] = i
                elif '2025' in h and '最低位次' in h:
                    year_cols['2025_rank'] = i
                elif '2024' in h and '最低位次' in h:
                    year_cols['2024_rank'] = i

            page_new = 0

            for row in rows[1:]:
                if len(row) < 5:
                    continue

                school_raw = row[1] if len(row) > 1 else ''
                school_name = self._gk100_normalize_name(school_raw)
                if not school_name:
                    continue

                for year_key, score_key, rank_key in [
                    ('2025', '2025_score', '2025_rank'),
                    ('2024', '2024_score', '2024_rank'),
                ]:
                    if score_key not in year_cols:
                        continue
                    score_idx = year_cols[score_key]
                    rank_idx = year_cols.get(rank_key)
                    if score_idx >= len(row):
                        continue
                    score_str = row[score_idx]
                    try:
                        min_score = int(score_str)
                    except (ValueError, TypeError):
                        continue
                    min_rank = None
                    if rank_idx is not None and rank_idx < len(row):
                        try:
                            min_rank = int(row[rank_idx])
                        except (ValueError, TypeError):
                            pass

                    rec = {
                        'name': school_name,
                        'major_name': '院校分数线',
                        'min': min_score,
                        'min_section': min_rank,
                        'batch': batch,
                        'year': year_key,
                        'category': cat,
                        'province': prov_name,
                        'source': 'gk100.com',
                    }

                    mt_list = mt_prov.setdefault(year_key, {}).setdefault(cat, [])
                    dup_key = (school_name, '院校分数线', str(min_score), batch, 'gk100.com')
                    dk_set = set()
                    for e in mt_list:
                        if isinstance(e, dict):
                            dk_set.add((e.get('name', ''), e.get('major_name', ''),
                                       str(e.get('min', '')), e.get('batch', ''), e.get('source', '')))
                    if dup_key not in dk_set:
                        mt_list.append(rec)
                        page_new += 1

                    tg_list = tg_prov.setdefault(year_key, {}).setdefault(cat, [])
                    tg_key = (school_name, str(min_score), 'gk100.com')
                    tg_dk = {(e.get('name', ''), str(e.get('min', '')), e.get('source', '')) for e in tg_list if isinstance(e, dict)}
                    if tg_key not in tg_dk:
                        tg_rec = {k: rec.get(k) for k in ('name', 'min', 'min_section', 'batch', 'source', 'province')}
                        tg_rec['year'] = year_key
                        tg_rec['category'] = cat
                        tg_list.append(tg_rec)

            prov_added += page_new
            time.sleep(1)

        if prov_added > 0:
            self._safe_save_builtin(builtin)
            self._log(f'  {prov_name}: +{prov_added}条')
        else:
            self._log(f'  {prov_name}: 无新增')
        return prov_added, prov_pages, prov_errors
