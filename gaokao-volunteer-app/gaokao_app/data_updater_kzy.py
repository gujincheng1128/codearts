# -*- coding: utf-8 -*-
"""KzyMixin —— kzhiyuan.com 数据源

v3.13.74 结构重构：本文件由 data_updater.py（原 6043 行单文件）机械拆解而来，
承载「kzhiyuan.com（快志愿）数据源抓取与全国批次」，通过 Mixin 注入 DataUpdater —— 对外 API 与调用方式完全不变。
"""
from __future__ import annotations

import http.cookiejar
import json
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


class KzyMixin:
    """kzhiyuan.com（快志愿）数据源抓取与全国批次

    本 Mixin 不单独实例化，由 ``data_updater.DataUpdater`` 组合继承。
    方法体内的 ``self.xxx`` 调用由 MRO 解析到任意兄弟 Mixin，功能不变。
    """

    _SIMPLE_FONT_MAP = {'a0': '0', 'a1': '1', 'a2': '2', 'a3': '3', 'a4': '4',
                        'a5': '5', 'a6': '6', 'a7': '7', 'a8': '8', 'a9': '9'}


    def _new_kzy_session(self):
        cj = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(cj),
            urllib.request.HTTPSHandler(context=_ctx)
        )
        req = urllib.request.Request(CRAWL_BASE_URLS["kzhiyuan"] + '/', headers={
            'User-Agent': _USER_AGENT,
        })
        with opener.open(req, timeout=15) as resp:
            resp.read()
        return opener


    def _kzy_request(self, opener, url, data=None, headers=None, timeout=15):
        req = urllib.request.Request(url, data=data, headers=headers or {})
        with opener.open(req, timeout=timeout) as resp:
            return resp.read().decode('utf-8', errors='replace')


    def _search_kzy_code_v2(self, opener, school_name):
        url = CRAWL_BASE_URLS['kzhiyuan_api']
        queries = [school_name]
        for old, new in [('职业技术学院', '职院'), ('高等专科学校', '高专'),
                         ('职业学院', '职院'), ('师范高等专科学校', '师专'),
                         ('医学高等专科学校', '医专')]:
            if old in school_name:
                queries.append(school_name.replace(old, new))
                break
        if len(school_name) > 4 and len(queries) < 2:
            queries.append(school_name[:4])
        for q in queries[:2]:
            data = urllib.parse.urlencode({'wd': q}).encode('utf-8')
            try:
                body = self._kzy_request(opener, url, data=data, headers={
                    'User-Agent': _USER_AGENT,
                    'Accept': 'application/json, text/javascript, */*; q=0.01',
                    'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                    'X-Requested-With': 'XMLHttpRequest',
                    'Origin': CRAWL_BASE_URLS["kzhiyuan"],
                    'Referer': CRAWL_BASE_URLS["kzhiyuan"] + '/',
                }, timeout=15)
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")
                continue
            if not body:
                continue
            try:
                result = json.loads(body)
            except (json.JSONDecodeError, ValueError) as e:
                self._log(f'  JSON解析失败({school_name}): {str(e)[:50]}')
                continue
            if not isinstance(result, dict):
                continue
            # v3.13.100 修复（D11）：API 风控/出错时 data 可能返回 dict（错误页对象）
            # 而非 list。旧写法 .get('data', []) 仅在键缺失时兜底，data 为 dict 时
            # for s in schools 迭代的是字典键（str），s.get(...) 抛 AttributeError
            # 且无任何保护。现显式校验类型，非 list 一律按空数据处理。
            schools = result.get('data') or []
            if not isinstance(schools, list):
                schools = []
            if not schools:
                continue
            for s in schools:
                if s.get('title', '').strip() == school_name:
                    # v3.13.100 修复（D21）：kzy_code 键存在但值为 null 时，
                    # str(s.get('kzy_code', '')) 得 'None'（真值）→ 用 'None' 发起
                    # 无效请求。改用 or '' 把空值归一为空串，下方两处同模式一并修复。
                    return str(s.get('kzy_code') or '')
            for s in schools:
                st = s.get('title', '').strip()
                if school_name.startswith(st[:4]) or st.startswith(school_name[:4]):
                    return str(s.get('kzy_code') or '')
            return str(schools[0].get('kzy_code') or '')
        return None


    def _decode_simple_font(self, text):
        if not text:
            return text
        return re.sub(r'([a-z]\d)', lambda m: self._SIMPLE_FONT_MAP.get(m.group(1), m.group(1)), text)


    def _parse_schscore_v2(self, html, school_name, kzy_code, year, wenli,
                           province_code=HLJ_PROVINCE_CODE, province_name='黑龙江'):
        try:
            decoded = re.sub(r'([a-z]\d)', lambda m: self._SIMPLE_FONT_MAP.get(m.group(1), m.group(1)), html)
            tbody = re.search(r'<tbody>(.*?)</tbody>', decoded, re.DOTALL)
            if not tbody or '<td' not in tbody.group(1):
                return []
        except Exception as e:
            self._log(f'  HTML解析失败({school_name}): {str(e)[:50]}')
            return []
        results = []
        for row in re.findall(r'<tr[^>]*>.*?</tr>', tbody.group(1), re.DOTALL):
            cells = [re.sub(r'<[^>]+>', '', c).strip() for c in re.findall(r'<td[^>]*>(.*?)</td>', row, re.DOTALL)]
            if len(cells) < 4:
                continue
            try:
                school_code = ''
                if len(cells) >= 7:
                    mv_str = cells[4]
                    ms_str = cells[5]
                    bt = cells[3]
                    ct = cells[2]
                    ctrl_str = cells[6] if len(cells) > 6 else ''
                    name_cell = cells[0]
                    m = re.search(r'\((\d+)\)', name_cell)
                    if m:
                        school_code = m.group(1)
                elif len(cells) >= 6:
                    mv_str = cells[1]
                    ms_str = cells[2]
                    bt = cells[3] if len(cells) > 3 else ''
                    ct = ''
                    ctrl_str = ''
                else:
                    mv_str = cells[1] if len(cells) > 1 else ''
                    ms_str = cells[2] if len(cells) > 2 else ''
                    bt = cells[3] if len(cells) > 3 else ''
                    ct = ''
                    ctrl_str = ''
                if mv_str in ('-', '--', '', 'None'):
                    continue
                mv = int(float(mv_str))
                ms = int(float(ms_str)) if ms_str not in ('-', '--', '', 'None') else None
                ctrl_line = None
                if ctrl_str and ctrl_str not in ('-', '--', '', 'None'):
                    try:
                        ctrl_line = int(float(ctrl_str))
                    except (ValueError, TypeError):
                        pass
                cat = self._normalize_category(ct)
                if cat == '物理类' and not ct and wenli == 1:
                    cat = '历史类'
                rec = {
                    'name': school_name, 'major_name': '', 'kzy_code': kzy_code,
                    'province': province_name, 'local_type_name': cat,
                    'min': mv, 'min_section': ms,
                    'batch': bt, 'year': str(year), 'category': cat,
                    'scores': {str(year): mv}, 'ranks': {str(year): ms} if ms else {},
                    'source': 'kzhiyuan.com',
                }
                if school_code:
                    rec['school_code'] = school_code
                if ctrl_line is not None:
                    rec['ctrl_line'] = ctrl_line
                results.append(rec)
            except (ValueError, TypeError):
                continue
        return results


    def _probe_has_data_v2(self, opener, kzy_code, province_code=HLJ_PROVINCE_CODE):
        url = f'{CRAWL_BASE_URLS["kzhiyuan"]}/index/school/schscore.html?kzy_code={kzy_code}&procode={province_code}&year=2024&wenli=2'
        html = self._kzy_request(opener, url, headers={
            'User-Agent': _USER_AGENT,
            'Accept': 'text/html', 'Referer': CRAWL_BASE_URLS["kzhiyuan"] + '/',
        }, timeout=10)
        if html and '<td' in html:
            for row in re.findall(r'<tr[^>]*>(.*?)</tr>', html, re.DOTALL):
                tds = re.findall(r'<td[^>]*>(.*?)</td>', row, re.DOTALL)
                if tds and len(tds) >= 4:
                    return True
        return False


    def _crawl_school_v2(self, opener, kzy_code, school_name,
                         province_code=HLJ_PROVINCE_CODE, province_name='黑龙江'):
        all_records = []
        for year in _CRAWL_YEARS:
            for wenli in [2, 1]:
                if self._canceled:
                    return all_records
                url = f'{CRAWL_BASE_URLS["kzhiyuan"]}/index/school/schscore.html?kzy_code={kzy_code}&procode={province_code}&year={year}&wenli={wenli}'
                try:
                    html = self._kzy_request(opener, url, headers={
                        'User-Agent': _USER_AGENT,
                        'Accept': 'text/html', 'Referer': CRAWL_BASE_URLS["kzhiyuan"] + '/',
                    }, timeout=10)
                except Exception as e:
                    self._log(f"  异常: {str(e)[:80]}")
                    continue
                if html:
                    all_records.extend(self._parse_schscore_v2(
                        html, school_name, kzy_code, int(year), wenli,
                        province_code=province_code, province_name=province_name))
                time.sleep(0.5)
        return all_records


    def fetch_kzhiyuan_supplement(self) -> Dict[str, Any]:
        """从kzhiyuan.com爬取全国院校在黑龙江的录取分数和专业分数线做补充

        完整流程：
          Step1 - kzhiyuan缺失院校探测+爬取（院校线+专业线）
          Step2 - EOL专业级API增量爬取（补充更细粒度的专业分数线）
          Step3 - EOL院校级API补充（覆盖kzhiyuan未收录的院校）
          Step4 - 从major_toudang重建toudang_groups

        Returns:
            爬取结果统计
        """
        self._canceled = False
        self._log('=== 从kzhiyuan.com补充全国院校黑龙江录取数据 ===')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        mt = builtin.setdefault('major_toudang', {}).setdefault('黑龙江', {})
        tg = builtin.setdefault('toudang_groups', {}).setdefault('黑龙江', {})

        # v3.12.0: 预构建去重缓存（覆盖已有数据），循环内用 O(1) 判重替代 O(n²) 扫描
        kzy_mt_dedup, kzy_tg_dedup = self._seed_dedup_caches(mt, tg)

        existing_schools = set()
        for yd in mt.values():
            for cat_recs in (yd.values() if isinstance(yd, dict) else []):
                for r in (cat_recs if isinstance(cat_recs, list) else []):
                    existing_schools.add(r.get('name', ''))

        sdb = builtin.get('school_database', {}).get('all', [])
        if not isinstance(sdb, list):
            sdb = []

        bk_all = sum(1 for s in sdb if isinstance(s, dict) and s.get('level') == '本科')
        zk_all = sum(1 for s in sdb if isinstance(s, dict) and s.get('level') != '本科')
        self._log(f'院校库: 本科{bk_all}所 + 专科{zk_all}所 = {len(sdb)}所')
        self._log(f'已有黑龙江数据: {len(existing_schools)}所')

        uncovered = []
        for s in sdb:
            if not isinstance(s, dict):
                continue
            name = s.get('name', '')
            if name and name not in existing_schools:
                uncovered.append({
                    'name': name,
                    'province': s.get('province', ''),
                    'level': s.get('level', ''),
                    'kzy_code': s.get('kzy_code', ''),
                    'gaokao_school_id': s.get('gaokao_school_id', ''),
                })

        priority_provs = ['黑龙江', '吉林', '辽宁', '内蒙古']
        def _sort_key(x):
            p = _norm_province_key(x['province'])
            return (0 if x['level'] == '本科' else 1,
                    0 if p in priority_provs else 1,
                    0 if x.get('kzy_code') else 1,
                    0 if x.get('gaokao_school_id') else 1,
                    x['name'])
        uncovered.sort(key=_sort_key)
        no_id = sum(1 for u in uncovered if not u.get('gaokao_school_id'))

        self._log(f'待补充院校: {len(uncovered)}所 (本科{sum(1 for u in uncovered if u["level"]=="本科")} + 专科{sum(1 for u in uncovered if u["level"]!="本科")}); '
                  f'可按校查询{len(uncovered) - no_id}所, 无院校ID {no_id}所已置底')

        kzy_new_records, kzy_new_schools, total_probed, found_data, api_errors = self._kzy_supplement_step1(
            builtin, mt, tg, kzy_mt_dedup, kzy_tg_dedup, uncovered, existing_schools)
        eol_special_added, eol_school_added, eol_api_calls, eol_rate_limits = self._kzy_supplement_step2_step3(
            builtin, mt, tg, kzy_tg_dedup)

        # ── Step4: 从major_toudang重建toudang_groups ──
        self._log('── Step4: 从专业数据重建投档组 ──')
        tg_rebuilt = self._rebuild_toudang_groups_from_mt(mt, tg, {})

        total_new = kzy_new_records + eol_special_added + eol_school_added
        if total_new > 0 or tg_rebuilt > 0:
            self._safe_save_builtin(builtin)

        bk_c, zk_c = self._count_coverage(builtin)
        self._log(f'KZ+EOL爬取{"取消" if self._canceled else "完成"}: '
                  f'kzhiyuan+{kzy_new_records}条, EOL专业+{eol_special_added}条, '
                  f'EOL院校+{eol_school_added}条, 投档组重建+{tg_rebuilt}条')
        self._log(f'kzhiyuan探测: {total_probed}所, 有数据{found_data}所, 错误{api_errors}次')
        self._log(f'EOL: API调用{eol_api_calls}次, 限速{eol_rate_limits}次')
        self._log(f'覆盖: 本科{bk_c}/{bk_all}, 专科{zk_c}/{zk_all}')

        return {
            'new_records': total_new,
            'kzy_new_records': kzy_new_records,
            'eol_special_added': eol_special_added,
            'eol_school_added': eol_school_added,
            'tg_rebuilt': tg_rebuilt,
            'new_schools': kzy_new_schools,
            'total_probed': total_probed,
            'found_data': found_data,
            'api_errors': api_errors,
            'eol_api_calls': eol_api_calls,
            'eol_rate_limits': eol_rate_limits,
            'bk_covered': bk_c,
            'zk_covered': zk_c,
            'bk_total': bk_all,
            'zk_total': zk_all,
            'canceled': self._canceled,
        }


    def _kzy_supplement_step1(self, builtin, mt, tg, kzy_mt_dedup, kzy_tg_dedup, uncovered, existing_schools):
        self._log('── Step1: kzhiyuan缺失院校探测+爬取 ──')
        kzy_new_records = 0
        kzy_new_schools = 0
        total_probed = 0
        found_data = 0
        api_errors = 0

        batch_size = 20
        for batch_start in range(0, len(uncovered), batch_size):
            if self._canceled:
                break
            batch = uncovered[batch_start:batch_start + batch_size]
            self._log(f'--- 批次 {batch_start//batch_size + 1}/{(len(uncovered)-1)//batch_size + 1} (院校{batch_start+1}-{min(batch_start+batch_size, len(uncovered))}) ---')

            try:
                opener = self._new_kzy_session()
            except Exception as e:
                self._log(f'  创建session失败: {e}')
                continue

            session_ok = True
            for idx, school in enumerate(batch):
                if self._canceled:
                    break
                total_probed += 1
                school_name = school['name']
                task_num = batch_start + idx + 1
                task_total = len(uncovered)

                if self._progress_callback:
                    self._progress_callback(task_num, task_total, f'kzhiyuan {school_name} ({task_num}/{task_total})')

                kzy_code = school.get('kzy_code', '')
                if not kzy_code:
                    kzy_code = self._search_kzy_code_v2(opener, school_name)
                    if not kzy_code:
                        continue

                if not session_ok:
                    try:
                        opener = self._new_kzy_session()
                        session_ok = True
                    except Exception as e:
                        self._log(f"  异常: {str(e)[:80]}")
                        continue

                try:
                    has_data = self._probe_has_data_v2(opener, kzy_code)
                except Exception:
                    has_data = False

                if not has_data:
                    continue

                found_data += 1

                school_recs = []
                try:
                    school_recs = self._crawl_school_v2(opener, kzy_code, school_name)
                except Exception as e:
                    self._log(f'  {school_name} 院校线爬取失败: {str(e)[:50]}')
                    api_errors += 1
                    session_ok = False

                major_recs = []
                for year in _CRAWL_YEARS:
                    if self._canceled:
                        break
                    for wenli in [2, 1]:
                        if self._canceled:
                            break
                        url = f'{CRAWL_BASE_URLS["kzhiyuan"]}/index/school/majorscore.html?kzy_code={kzy_code}&procode={HLJ_PROVINCE_CODE}&year={year}&wenli={wenli}'
                        try:
                            html = self._kzy_request(opener, url, headers={
                                'User-Agent': _USER_AGENT,
                                'Accept': 'text/html', 'Referer': CRAWL_BASE_URLS["kzhiyuan"] + '/',
                            }, timeout=10)
                        except Exception as e:
                            self._log(f"  异常: {str(e)[:80]}")
                            continue
                        if html and '<td' in html:
                            decoded = self._decode_simple_font(html)
                            rows_v2 = re.findall(r'<tr[^>]*>(.*?)</tr>', decoded, re.DOTALL)
                            wenli_name = '历史类' if wenli == 1 else '物理类'
                            for row in rows_v2:
                                tds = re.findall(r'<td[^>]*>(.*?)</td>', row, re.DOTALL)
                                if len(tds) < 7:
                                    continue
                                cells = [re.sub(r'<[^>]+>', '', td).strip() for td in tds]
                                score_str = cells[5] if len(cells) > 5 else ''
                                rank_str = cells[6] if len(cells) > 6 else ''
                                if not score_str or not score_str.isdigit():
                                    continue
                                subject = cells[2] if len(cells) > 2 else ''
                                if '历史' in subject or '文科' in subject:
                                    cat = '历史类'
                                elif '物理' in subject or '理科' in subject:
                                    cat = '物理类'
                                else:
                                    cat = wenli_name
                                major_recs.append({
                                    'name': school_name,
                                    'major_name': cells[4] if len(cells) > 4 else '',
                                    'min': int(score_str),
                                    'min_section': int(rank_str) if rank_str and rank_str.isdigit() else None,
                                    'batch': cells[3] if len(cells) > 3 else '',
                                    'year': cells[1] if len(cells) > 1 else str(year),
                                    'category': cat,
                                    'province': '黑龙江',
                                    'source': 'kzhiyuan_major',
                                })
                        time.sleep(0.3)

                batch_new = 0
                for rec in school_recs + major_recs:
                    year = str(rec.get('year', ''))
                    if not year or rec.get('min') is None:
                        continue
                    # v3.12.0: 复用统一去重合并方法 + 持久化集合 O(1) 判重
                    batch_new += self._merge_kzy_record(
                        mt, tg, rec, kzy_mt_dedup, kzy_tg_dedup
                    )

                if batch_new > 0:
                    kzy_new_records += batch_new
                    kzy_new_schools += 1
                    existing_schools.add(school_name)
                    self._log(f'  {school_name}: +{batch_new}条')

                time.sleep(0.5)

            if kzy_new_records > 0:
                self._safe_save_builtin(builtin)

        if kzy_new_records > 0:
            self._safe_save_builtin(builtin)

        self._log(f'kzhiyuan探测: {total_probed}所, 有数据{found_data}所, +{kzy_new_records}条, +{kzy_new_schools}所院校')
        return kzy_new_records, kzy_new_schools, total_probed, found_data, api_errors


    def _kzy_supplement_step2_step3(self, builtin, mt, tg, kzy_tg_dedup):
        self._log('── Step2: EOL专业级API增量爬取 ──')
        eol_special_added = 0
        eol_api_calls = 0
        eol_rate_limits = 0
        years = [2026, 2025, 2024]
        cats = ['物理类', '历史类']

        mt_dedup = _seed_mt_dedup(mt)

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

                while page <= 500 and not self._canceled:
                    req = urllib.request.Request(
                        _eol_url('apidata/api/gk/score/special', year, page,
                                 _EOL_SPECIAL_PAGE_SIZE, cat),
                        headers=_EOL_HEADERS)
                    try:
                        with urllib.request.urlopen(req, timeout=30, context=_ctx) as resp:
                            raw = resp.read().decode('utf-8', errors='replace')
                        result = json.loads(raw)
                        eol_api_calls += 1
                        consecutive_errors = 0
                    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
                        consecutive_errors += 1
                        if consecutive_errors >= 3:
                            break
                        time.sleep(5)
                        continue
                    except Exception:
                        break

                    if result.get('code') == _EOL_API_RATE_LIMIT:
                        eol_rate_limits += 1
                        wait = _eol_rate_limit_wait(eol_rate_limits)
                        self._log(f'  EOL限速, 等待{wait}秒...')
                        time.sleep(wait)
                        continue

                    if result.get('code') != '0000':
                        break

                    api_data = result.get('data')
                    if not isinstance(api_data, dict):
                        break
                    items = api_data.get('item', [])
                    if not isinstance(items, list) or not items:
                        break

                    for item in items:
                        if not isinstance(item, dict):
                            continue
                        ms, mr = _eol_parse_score(item)
                        if ms is None:
                            continue
                        sp = item.get('spname') or item.get('sp_name') or ''
                        name = item.get('name', '').strip()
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
                        self._log(f'  EOL专业 {year}{cat}第{page}页: +{page_new}条, 休息30秒...')
                        time.sleep(30)
                    else:
                        time.sleep(2)
                    page += 1

                eol_special_added += page_new
                if page_new > 0:
                    self._log(f'  EOL专业 {year}{cat}: +{page_new}条')
                time.sleep(2)

        # ── Step3: EOL院校级API补充 ──
        self._log('── Step3: EOL院校级API补充 ──')
        eol_school_added = 0

        existing_schools = _collect_school_names(mt)

        for year in years:
            for cat in cats:
                if self._canceled:
                    break
                page = 1
                page_new = 0
                yr = str(year)

                while page <= 50 and not self._canceled:
                    req = urllib.request.Request(
                        _eol_url('apidata/api/gk/score/school', year, page,
                                 _EOL_SCHOOL_PAGE_SIZE, cat),
                        headers=_EOL_HEADERS)
                    try:
                        with urllib.request.urlopen(req, timeout=30, context=_ctx) as resp:
                            raw = resp.read().decode('utf-8', errors='replace')
                        result = json.loads(raw)
                        eol_api_calls += 1
                    except Exception:
                        break

                    if result.get('code') == _EOL_API_RATE_LIMIT:
                        eol_rate_limits += 1
                        time.sleep(90)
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

                        rec = _eol_school_record(name, year, cat, min_score,
                                                 min_section, batch,
                                                 with_series=True)

                        mt_entry = mt.setdefault(yr, {}).setdefault(cat, [])
                        dup_key = (name, '院校分数线', str(min_score), batch)
                        dk_set = mt_dedup.setdefault((yr, cat), set())
                        if dup_key not in dk_set:
                            mt_entry.append(rec)
                            dk_set.add(dup_key)
                            page_new += 1
                            existing_schools.add(name)

                        tg_entry = tg.setdefault(yr, {}).setdefault(cat, [])
                        tg_rec = {k: rec.get(k) for k in ('name', 'min', 'min_section', 'batch', 'source', 'province', 'local_type_name')}
                        tg_rec['year'] = yr
                        # v3.12.0: 复用持久化集合 O(1) 判重，替代每次重建集合的 O(n²) 写法
                        # 注意：此处须用函数顶部播种的 kzy_tg_dedup（tg_dedup 在本函数未定义）
                        self._append_dedup_tg(tg_entry, tg_rec, kzy_tg_dedup, (yr, cat))

                    if len(items) < _EOL_SCHOOL_PAGE_SIZE or page * _EOL_SCHOOL_PAGE_SIZE >= total:
                        break
                    page += 1
                    time.sleep(3)

                eol_school_added += page_new
                if page_new > 0:
                    self._log(f'  EOL院校 {year}{cat}: +{page_new}条')
        return eol_special_added, eol_school_added, eol_api_calls, eol_rate_limits


    def _kzy_get_school_list(self, opener, province_code, max_pages=50):
        """从kzhiyuan.com获取指定省份的院校列表

        使用 /mobile/school/get_sch_list API，支持 filter_province[] 参数按省份筛选。
        每页返回10条记录，需分页获取全部。

        Args:
            opener: kzhiyuan session opener
            province_code: 省份代码 (如 '11'=北京, '44'=广东)
            max_pages: 最大页数

        Returns:
            院校列表 [{kzy_code, title, province, ...}, ...]
        """
        all_schools = []
        for page in range(1, max_pages + 1):
            if self._canceled:
                break
            data = urllib.parse.urlencode({'filter_province[]': province_code}).encode('utf-8')
            url = f'{CRAWL_BASE_URLS["kzhiyuan"]}/mobile/school/get_sch_list?page={page}'
            req = urllib.request.Request(url, data=data, headers={
                'User-Agent': _USER_AGENT,
                'Accept': 'application/json, text/javascript, */*; q=0.01',
                'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                'X-Requested-With': 'XMLHttpRequest',
                'Origin': CRAWL_BASE_URLS["kzhiyuan"],
                'Referer': f'{CRAWL_BASE_URLS["kzhiyuan"]}/mobile/school/index',
            })
            try:
                with opener.open(req, timeout=15) as resp:
                    body = resp.read().decode('utf-8', errors='replace')
                result = json.loads(body)
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")
                break

            # v3.13.100 修复（D12）：data 为 None/list（风控页/异常响应）时，
            # 旧写法 .get('data', {}) 仅在键缺失时兜底，data_obj.get('lists', [])
            # 对 None/list 调 .get 抛 AttributeError，且这两行位于 try 块之外、
            # 异常直接穿透中断翻页。现空值兜底 + 类型校验，非 dict 按空数据终止。
            data_obj = result.get('data') or {}
            if not isinstance(data_obj, dict):
                data_obj = {}
            lists = data_obj.get('lists', [])
            if not lists:
                break
            all_schools.extend(lists)

            total = data_obj.get('total', 0)
            if len(all_schools) >= total:
                break
            time.sleep(0.3)

        return all_schools


    def fetch_all_provinces_kzy(self, years: Optional[List[int]] = None) -> Dict[str, Any]:
        """从kzhiyuan.com爬取全国所有省份的院校录取分数线数据。

        使用 kzhiyuan.com 的两个API:
          1. /mobile/school/get_sch_list — 获取省份院校列表（含kzy_code）
          2. /index/school/schscore.html — 获取院校在指定省份的录取分数线

        Args:
            years: 要获取的年份列表，默认[2026, 2025, 2024, 2023, 2022]

        Returns:
            爬取结果统计
        """
        self._canceled = False
        if years is None:
            years = [2026, 2025, 2024, 2023, 2022]

        PROVINCES_KZY = self._kzy_national_province_table()

        self._log('=== kzhiyuan.com全国多省份录取数据爬取 ===')
        self._log(f'目标省份: {len(PROVINCES_KZY)}个, 年份: {years}')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        total_added = 0
        total_schools = 0
        province_results = {}
        task_idx = 0
        total_tasks = len(PROVINCES_KZY)

        cache_dir = USER_DATA_DIR / "probe_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        progress_file = cache_dir / "kzy_national_progress.json"
        progress = {}
        if progress_file.exists():
            try:
                progress = json.loads(progress_file.read_text(encoding='utf-8-sig'))
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")
                pass
        completed_provinces = set(progress.get('completed_provinces', []))

        for pid, pinfo in PROVINCES_KZY.items():
            if self._canceled:
                break
            if pid in completed_provinces:
                self._log(f"{pinfo['name']}({pid}) 已完成, 跳过")
                continue
            prov_name = pinfo['name']
            task_idx += 1
            if self._progress_callback:
                self._progress_callback(task_idx, total_tasks,
                    f'kzhiyuan {prov_name} ({task_idx}/{total_tasks})')
            self._log(f'--- {prov_name}({pid}) ---')
            prep = self._kzy_national_ensure_province(builtin, pid, prov_name, completed_provinces, progress, progress_file)
            if prep is None:
                continue
            school_list, mt_prov, tg_prov, np_mt_dedup, np_tg_dedup, existing_schools, opener = prep
            prov_added, prov_new_schools = self._kzy_national_crawl_province(
                builtin, pid, prov_name, school_list, mt_prov, tg_prov, np_mt_dedup, np_tg_dedup,
                existing_schools, opener, completed_provinces, progress, progress_file, province_results)
            total_added += prov_added
            total_schools += prov_new_schools

        if total_added > 0:
            self._log(f'kzhiyuan全国爬取完成: +{total_added}条, +{total_schools}所院校, 覆盖{len(province_results)}省')
        else:
            self._log('kzhiyuan全国爬取完成: 无新数据')

        return {
            'new_items': total_added,
            'new_schools': total_schools,
            'provinces': province_results,
            'canceled': self._canceled,
        }


    def _kzy_national_province_table(self) -> Dict[str, Any]:
        PROVINCES_KZY = {
            '11': {'name': '北京', 'cats': ['物理类', '历史类']},
            '12': {'name': '天津', 'cats': ['物理类', '历史类']},
            '13': {'name': '河北', 'cats': ['物理类', '历史类']},
            '14': {'name': '山西', 'cats': ['理科', '文科']},
            '15': {'name': '内蒙古', 'cats': ['理科', '文科']},
            '21': {'name': '辽宁', 'cats': ['物理类', '历史类']},
            '22': {'name': '吉林', 'cats': ['物理类', '历史类']},
            '23': {'name': '黑龙江', 'cats': ['物理类', '历史类']},
            '31': {'name': '上海', 'cats': ['物理类', '历史类']},
            '32': {'name': '江苏', 'cats': ['物理类', '历史类']},
            '33': {'name': '浙江', 'cats': ['物理类', '历史类']},
            '34': {'name': '安徽', 'cats': ['物理类', '历史类']},
            '35': {'name': '福建', 'cats': ['物理类', '历史类']},
            '36': {'name': '江西', 'cats': ['物理类', '历史类']},
            '37': {'name': '山东', 'cats': ['物理类', '历史类']},
            '41': {'name': '河南', 'cats': ['理科', '文科']},
            '42': {'name': '湖北', 'cats': ['物理类', '历史类']},
            '43': {'name': '湖南', 'cats': ['物理类', '历史类']},
            '44': {'name': '广东', 'cats': ['物理类', '历史类']},
            '45': {'name': '广西', 'cats': ['物理类', '历史类']},
            '46': {'name': '海南', 'cats': ['物理类', '历史类']},
            '50': {'name': '重庆', 'cats': ['物理类', '历史类']},
            '51': {'name': '四川', 'cats': ['理科', '文科']},
            '52': {'name': '贵州', 'cats': ['理科', '文科']},
            '53': {'name': '云南', 'cats': ['理科', '文科']},
            '54': {'name': '西藏', 'cats': ['理科', '文科']},
            '61': {'name': '陕西', 'cats': ['理科', '文科']},
            '62': {'name': '甘肃', 'cats': ['理科', '文科']},
            '63': {'name': '青海', 'cats': ['理科', '文科']},
            '64': {'name': '宁夏', 'cats': ['理科', '文科']},
            '65': {'name': '新疆', 'cats': ['理科', '文科']},
        }
        return PROVINCES_KZY


    def _kzy_national_ensure_province(self, builtin, pid, prov_name, completed_provinces, progress, progress_file):
        mt_prov = builtin.setdefault('major_toudang', {}).setdefault(prov_name, {})
        tg_prov = builtin.setdefault('toudang_groups', {}).setdefault(prov_name, {})

        # v3.12.0: 预构建去重缓存（覆盖已有数据），循环内用 O(1) 判重替代 O(n^2) 扫描
        np_mt_dedup, np_tg_dedup = self._seed_dedup_caches(mt_prov, tg_prov)

        existing_schools = set()
        for yd in mt_prov.values():
            if not isinstance(yd, dict):
                continue
            for cat_recs in yd.values():
                if isinstance(cat_recs, list):
                    for r in cat_recs:
                        if isinstance(r, dict):
                            existing_schools.add(r.get('name', ''))

        try:
            opener = self._new_kzy_session()
        except Exception as e:
            self._log(f'  创建session失败: {str(e)[:60]}')
            return None

        # Step 1: 获取省份院校列表
        school_list = self._kzy_get_school_list(opener, pid)
        self._log(f'  院校列表: {len(school_list)}所 (已有{len(existing_schools)}所)')

        if not school_list:
            self._log(f'  {prov_name}: 未获取到院校列表')
            completed_provinces.add(pid)
            progress['completed_provinces'] = list(completed_provinces)
            try:
                progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")
                pass
            return None

        return (school_list, mt_prov, tg_prov, np_mt_dedup, np_tg_dedup, existing_schools, opener)


    def _kzy_national_crawl_province(self, builtin, pid, prov_name, school_list, mt_prov, tg_prov, np_mt_dedup, np_tg_dedup, existing_schools, opener, completed_provinces, progress, progress_file, province_results):
        # Step 2: 逐校爬取
        prov_added = 0
        prov_new_schools = 0
        session_count = 0

        for school_info in school_list:
            if self._canceled:
                break

            school_name = school_info.get('title', '')
            kzy_code = str(school_info.get('kzy_code', ''))

            if not school_name or not kzy_code:
                continue
            if school_name in existing_schools:
                continue

            try:
                records = self._crawl_school_v2(opener, kzy_code, school_name,
                                                 province_code=pid, province_name=prov_name)
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")
                try:
                    opener = self._new_kzy_session()
                    session_count = 0
                except Exception as e:
                    self._log(f"  异常: {str(e)[:80]}")
                    continue
                continue

            if records:
                school_added = 0
                for rec in records:
                    yr = str(rec.get('year', ''))
                    if not yr or rec.get('min') is None:
                        continue

                    # v3.12.0: 复用统一去重合并方法 + 持久化集合 O(1) 判重
                    school_added += self._merge_kzy_record(
                        mt_prov, tg_prov, rec, np_mt_dedup, np_tg_dedup
                    )

                if school_added > 0:
                    prov_added += school_added
                    prov_new_schools += 1
                    existing_schools.add(school_name)

            session_count += 1
            if session_count >= 50:
                try:
                    opener = self._new_kzy_session()
                    session_count = 0
                except Exception as e:
                    self._log(f"  异常: {str(e)[:80]}")
                    break

            time.sleep(0.5)

        if prov_added > 0:
            self._safe_save_builtin(builtin)
            self._log(f'  {prov_name}: +{prov_added}条, +{prov_new_schools}所院校')
        else:
            self._log(f'  {prov_name}: 无新增数据')

        province_results[prov_name] = {'added': prov_added, 'schools': prov_new_schools, 'total_listed': len(school_list)}

        completed_provinces.add(pid)
        progress['completed_provinces'] = list(completed_provinces)
        try:
            progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
        except Exception as e:
            self._log(f"  异常: {str(e)[:80]}")
            pass

        time.sleep(2)
        return prov_added, prov_new_schools
