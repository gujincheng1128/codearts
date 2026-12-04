# -*- coding: utf-8 -*-
"""ChsiMixin —— 学信网数据源

v3.13.74 结构重构：本文件由 data_updater.py（原 6043 行单文件）机械拆解而来，
承载「chsi.com.cn（学信网）数据源抓取」，通过 Mixin 注入 DataUpdater —— 对外 API 与调用方式完全不变。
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
    USER_DATA_DIR,
)

# 公共基建（常量 / SSL 上下文 / 模块级辅助函数）统一在 data_updater_base 定义，
# 各 Mixin 通过星号导入复用，避免同一份常量在 8 个模块里重复八遍。
from .data_updater_base import *  # noqa: F401,F403


class ChsiMixin:
    """chsi.com.cn（学信网）数据源抓取

    本 Mixin 不单独实例化，由 ``data_updater.DataUpdater`` 组合继承。
    方法体内的 ``self.xxx`` 调用由 MRO 解析到任意兄弟 Mixin，功能不变。
    """

    def _search_chsi_school_id(self, school_name: str) -> Optional[str]:
        """在gaokao.chsi.com.cn搜索院校ID
        
        搜索流程：
        1. 先尝试 /sch/search.dhtml 页面搜索
        2. 从搜索结果HTML中提取schId
        3. 如果搜索失败，尝试直接访问院校信息页
        """
        encoded = urllib.parse.quote(school_name)
        
        # Method 1: Search via HTML page
        search_url = f'{CRAWL_BASE_URLS["chsi_search"]}?yxmc={encoded}'
        try:
            html = self._fetch_html(search_url, retries=1, timeout=10)
            if html:
                links = re.findall(r'schoolInfo--schId-(\d+)', html)
                if links:
                    return links[0]
                ids = re.findall(r'schId[=:]\s*["\']?(\d+)', html)
                if ids:
                    return ids[0]
        except Exception as e:
            self._log(f"  异常: {str(e)[:80]}")
            pass
        
        # Method 2: Try wap search API
        try:
            url = f'{CRAWL_BASE_URLS["chsi_wap_search"]}?yxmc={encoded}'
            req = urllib.request.Request(url, headers={
                'User-Agent': _USER_AGENT,
                'Referer': CRAWL_BASE_URLS["chsi_referer"].rstrip('/') + '/',
                'X-Requested-With': 'XMLHttpRequest',
                'Accept': 'application/json',
            })
            with urllib.request.urlopen(req, timeout=10, context=_ctx) as resp:
                data = json.loads(resp.read().decode('utf-8', errors='replace'))
            if isinstance(data, dict):
                msg = data.get('msg', [])
                if isinstance(msg, list):
                    for item in msg:
                        if not isinstance(item, dict):
                            continue
                        name = item.get('yxmc', '') or item.get('name', '')
                        if name.strip() == school_name or school_name.startswith(name.strip()[:4]):
                            return str(item.get('schid', item.get('schInfoId', '')))
                elif isinstance(msg, dict):
                    name = msg.get('yxmc', '') or msg.get('name', '')
                    if name.strip() == school_name or school_name.startswith(name.strip()[:4]):
                        return str(msg.get('schid', msg.get('schInfoId', '')))
        except Exception as e:
            self._log(f"  异常: {str(e)[:80]}")
            pass
        
        return None


    def _fetch_chsi_school_scores(self, sch_id: str, school_name: str) -> List[Dict]:
        """从gaokao.chsi.com.cn获取院校在黑龙江的录取分数线数据
        
        通过院校详情页的wap API获取schInfoId，然后尝试访问分数线数据。
        chsi的分数线数据在"志愿参考"功能中，需要登录才能获取完整数据。
        对于未登录用户，只能获取院校基本信息。
        """
        results = []
        try:
            info_url = f'{CRAWL_BASE_URLS["chsi_wap_search"].rsplit("/", 1)[0]}/schinfo/{sch_id}'
            req = urllib.request.Request(info_url, headers={
                'User-Agent': _USER_AGENT,
                'Referer': CRAWL_BASE_URLS["chsi_referer"].rstrip('/') + '/',
                'X-Requested-With': 'XMLHttpRequest',
                'Accept': 'application/json',
            })
            with urllib.request.urlopen(req, timeout=10, context=_ctx) as resp:
                info_data = json.loads(resp.read().decode('utf-8', errors='replace'))
            
            if not isinstance(info_data, dict) or not info_data.get('flag'):
                return results
            
            msg = info_data.get('msg', {})
            if not isinstance(msg, dict):
                return results
            
            sch_info_id = msg.get('schInfoId', '')
            if not sch_info_id:
                sch_info_id = sch_id
            
        except Exception:
            sch_info_id = sch_id
        
        for year in [2026, 2025, 2024, 2023, 2022]:
            if self._canceled:
                break
            for _category, cat_name in [('物理类', '物理类'), ('历史类', '历史类')]:
                if self._canceled:
                    break
                try:
                    score_url = (
                        f'{CRAWL_BASE_URLS["chsi_ajax"]}?'
                        f'schId={sch_info_id}&provinceId=23&year={year}'
                        f'&type=schoolScore&category={urllib.parse.quote(cat_name)}'
                    )
                    req = urllib.request.Request(score_url, headers={
                        'User-Agent': _USER_AGENT,
                        'Referer': CRAWL_BASE_URLS["chsi_referer"],
                        'X-Requested-With': 'XMLHttpRequest',
                        'Accept': 'application/json, text/javascript, */*; q=0.01',
                        'Content-Type': 'application/x-www-form-urlencoded',
                    })
                    post_data = urllib.parse.urlencode({
                        'schId': sch_info_id,
                        'provinceId': '23',
                        'year': str(year),
                        'type': 'schoolScore',
                    }).encode('utf-8')
                    req2 = urllib.request.Request(
                        CRAWL_BASE_URLS["chsi_ajax"],
                        data=post_data,
                        headers={
                            'User-Agent': _USER_AGENT,
                            'Referer': CRAWL_BASE_URLS["chsi_referer"],
                            'X-Requested-With': 'XMLHttpRequest',
                            'Accept': 'application/json, text/javascript, */*; q=0.01',
                            'Content-Type': 'application/x-www-form-urlencoded',
                        }
                    )
                    with urllib.request.urlopen(req2, timeout=10, context=_ctx) as resp:
                        raw = resp.read().decode('utf-8', errors='replace')
                    try:
                        result = json.loads(raw)
                    except Exception as e:
                        self._log(f"  异常: {str(e)[:80]}")
                        continue
                    
                    if not isinstance(result, dict):
                        continue
                    
                    items = result.get('data', result.get('msg', []))
                    if isinstance(items, dict):
                        items = items.get('list', items.get('item', []))
                    if not isinstance(items, list):
                        continue
                    
                    for item in items:
                        if not isinstance(item, dict):
                            continue
                        min_score = item.get('min', item.get('minScore', item.get('fsx', '')))
                        min_section = item.get('min_section', item.get('minSection', item.get('wc', '')))
                        batch = item.get('local_batch_name', item.get('batchName', item.get('pc', '')))
                        
                        if min_score in ('-', '', None):
                            continue
                        try:
                            min_score = int(float(min_score))
                        except (ValueError, TypeError):
                            continue
                        if min_section in ('-', '', None, 0):
                            min_section = None
                        else:
                            try:
                                min_section = int(float(min_section))
                            except (ValueError, TypeError):
                                min_section = None
                        
                        results.append({
                            'name': school_name,
                            'major_name': item.get('spname', item.get('specialName', '')),
                            'min': min_score,
                            'min_section': min_section,
                            'batch': batch,
                            'year': str(year),
                            'category': cat_name,
                            'source': 'gaokao.chsi.com.cn',
                        })
                except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
                    continue
                except Exception as e:
                    self._log(f"  异常: {str(e)[:80]}")
                    continue
                time.sleep(0.3)
        
        return results


    def _chsi_supp_build_uncovered(self, builtin, max_schools):
        """计算未覆盖院校清单及本/专科计数。

        v3.13.57：排序后再截断 —— 本科优先、带 ``gaokao_school_id``（可按校查询）
        者在先，无 ID 的已停办/独立学院沉底，避免 ``max_schools`` 截断时先吃掉
        永远查不到的院校（此前按 sdb 原始顺序，恰好最前面就是这批）。
        """
        covered = self._get_covered_schools(builtin)
        sdb = builtin.get('school_database', {}).get('all', [])
        uncovered = [s for s in sdb if isinstance(s, dict) and s.get('name', '') not in covered]
        uncovered.sort(key=lambda s: (
            0 if s.get('level') == '本科' else 1,
            0 if s.get('gaokao_school_id') else 1,
            s.get('name', ''),
        ))
        total_unc = len(uncovered)
        no_id = sum(1 for s in uncovered if not s.get('gaokao_school_id'))
        if max_schools > 0:
            uncovered = uncovered[:max_schools]
        bk_count = sum(1 for s in uncovered if s.get('level') == '本科')
        zk_count = sum(1 for s in uncovered if s.get('level') == '专科')
        self._log(f'未覆盖: {len(uncovered)}所 (本科{bk_count}, 专科{zk_count}); '
                  f'全量未覆盖{total_unc}所, 其中无院校ID {no_id}所已置底')
        return uncovered, bk_count, zk_count


    def _chsi_supp_merge_record(self, rec, tg, mt):
        """将单条 chsi 录取记录合并进 toudang_groups(tg) 与 major_toudang(mt)，去重后返回新增条数。"""
        yr = str(rec.get('year', ''))
        cat = rec.get('category', '物理类')
        if not yr or rec.get('min') is None:
            return 0
        added = 0
        ex_tg = tg.setdefault(yr, {}).setdefault(cat, [])
        key = (rec['name'], rec.get('batch', ''), rec.get('min', 0))
        found_tg = False
        for e in ex_tg:
            if isinstance(e, dict) and (e.get('name'), e.get('batch', ''), e.get('min', 0)) == key:
                if rec.get('min_section') and not e.get('min_section'):
                    e['min_section'] = rec['min_section']
                found_tg = True
                break
        if not found_tg:
            ex_tg.append(rec)
            added += 1
        ex_mt = mt.setdefault(yr, {}).setdefault(cat, [])
        key_mt = (rec['name'], rec.get('major_name', ''), rec.get('min', ''), rec.get('batch', ''))
        found_mt = False
        for e in ex_mt:
            if isinstance(e, dict) and (e.get('name'), e.get('major_name', ''), rec.get('min', ''), rec.get('batch', '')) == key_mt:
                if rec.get('min_section') and not e.get('min_section'):
                    e['min_section'] = rec['min_section']
                found_mt = True
                break
        if not found_mt:
            ex_mt.append(rec)
            added += 1
        return added


    def fetch_chsi_supplement(self, max_schools: int = 0) -> Dict[str, Any]:
        """从gaokao.chsi.com.cn获取未覆盖院校的录取分数数据
        
        Args:
            max_schools: 最多处理院校数，0=全部未覆盖院校
            
        Returns:
            补全结果统计
        """
        self._canceled = False
        self._log('=== 从gaokao.chsi.com.cn获取未覆盖院校数据 ===')
        
        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}
        
        uncovered, bk_count, zk_count = self._chsi_supp_build_uncovered(builtin, max_schools)
        if not uncovered:
            self._log('所有院校已覆盖!')
            return {'completed': True, 'new_items': 0, 'new_schools': 0}
        
        mt = builtin.setdefault('major_toudang', {}).setdefault('黑龙江', {})
        # 仅确保节点存在（本函数不直接写组级数据，下游合并依赖该节点）
        builtin.setdefault('toudang_groups', {}).setdefault('黑龙江', {})
        
        chsi_cache_file = USER_DATA_DIR / "probe_cache" / "chsi_probe.json"
        chsi_cache_file.parent.mkdir(parents=True, exist_ok=True)
        chsi_probed = {}
        if chsi_cache_file.exists():
            try:
                chsi_probed = json.loads(chsi_cache_file.read_text(encoding='utf-8-sig'))
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")
                pass
        
        total_new = 0
        new_schools = 0
        found_count = 0
        no_data_count = 0
        error_count = 0
        
        for idx, school in enumerate(uncovered):
            if self._canceled:
                break
            name = school.get('name', '')
            level = school.get('level', '')
            province = school.get('province', '')
            
            if name in chsi_probed:
                continue
            
            if self._progress_callback:
                self._progress_callback(idx + 1, len(uncovered),
                    f'chsi查询 [{level}]{name}({province})')
            
            sch_id = self._search_chsi_school_id(name)
            if not sch_id:
                chsi_probed[name] = {'status': 'no_id', 'level': level, 'province': province}
                no_data_count += 1
                try:
                    chsi_cache_file.write_text(json.dumps(chsi_probed, ensure_ascii=False), encoding='utf-8')
                except Exception as e:
                    self._log(f"  异常: {str(e)[:80]}")
                    pass
                time.sleep(0.5)
                continue
            
            records = self._fetch_chsi_school_scores(sch_id, name)
            
            if records:
                found_count += 1
                added = 0
                for rec in records:
                    added += self._chsi_full_merge_record(rec, mt)

                total_new += added
                new_schools += 1
                chsi_probed[name] = {
                    'status': 'has_data', 'sch_id': sch_id,
                    'records': len(records), 'added': added,
                    'level': level, 'province': province,
                }
                self._log(f'  [{level}]{name}({province}): {len(records)}条(chsi)')
            else:
                no_data_count += 1
                chsi_probed[name] = {
                    'status': 'no_data', 'sch_id': sch_id,
                    'level': level, 'province': province,
                }
                self._log(f'  [{level}]{name}({province}): chsi无黑龙江数据')
            
            try:
                chsi_cache_file.write_text(json.dumps(chsi_probed, ensure_ascii=False), encoding='utf-8')
            except Exception as e:
                self._log(f"  异常: {str(e)[:80]}")
                pass
            time.sleep(0.5)
        
        if total_new > 0:
            self._safe_save_builtin(builtin)
        
        bk_c, zk_c, _, _ = self._log_coverage(builtin)
        self._log(f'chsi补全: +{total_new}条, +{new_schools}所院校, '
                  f'有数据{found_count}, 无数据{no_data_count}, 错误{error_count}')
        
        return {
            'new_items': total_new,
            'new_schools': new_schools,
            'found_data': found_count,
            'no_data': no_data_count,
            'errors': error_count,
            'total_probed': len(chsi_probed),
            'bk_covered': bk_c,
            'zk_covered': zk_c,
            'canceled': self._canceled,
        }


    def _chsi_login(self, username: str, password: str) -> bool:
        """登录学信网gaokao.chsi.com.cn

        登录流程：
        1. 访问CAS登录页获取lt和execution token
        2. POST登录表单
        3. 检查是否登录成功

        Returns:
            是否登录成功
        """
        self._log('正在登录学信网...')
        try:
            cj = http.cookiejar.CookieJar()
            # v3.13.100 修复: OpenerDirector.open 签名为 (fullurl, data=None, timeout=...)，
            # 无 context 参数，直接传必抛 TypeError；SSL 上下文应经 HTTPSHandler 注入 build_opener
            self._chsi_opener = urllib.request.build_opener(
                urllib.request.HTTPSHandler(context=_ctx),
                urllib.request.HTTPCookieProcessor(cj)
            )

            login_url = CRAWL_BASE_URLS["chsi_login"]
            req = urllib.request.Request(login_url, headers={
                'User-Agent': _USER_AGENT,
            })
            # v3.13.100 修复: .open 不接受 context 参数（SSL 上下文已注入 opener 的 HTTPSHandler）
            with self._chsi_opener.open(req, timeout=15) as resp:
                html = resp.read().decode('utf-8', errors='replace')

            lt_match = re.search(r'name="lt"\s+value="([^"]*)"', html)
            exec_match = re.search(r'name="execution"\s+value="([^"]*)"', html)
            if not lt_match or not exec_match:
                self._log('无法获取登录token')
                return False

            lt = lt_match.group(1)
            execution = exec_match.group(1)

            class _NoRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self, req, fp, code, msg, headers, newurl):
                    return None

            # v3.13.100 修复: 同上，SSL 上下文经 HTTPSHandler 注入 build_opener，保留 _NoRedirect 处理器
            opener_nr = urllib.request.build_opener(
                urllib.request.HTTPSHandler(context=_ctx),
                urllib.request.HTTPCookieProcessor(cj), _NoRedirect()
            )

            post_data = urllib.parse.urlencode({
                'username': username,
                'password': password,
                'lt': lt,
                'execution': execution,
                '_eventId': 'submit',
                'submit': '登录',
            }).encode('utf-8')

            req = urllib.request.Request(login_url, data=post_data, headers={
                'User-Agent': _USER_AGENT,
                'Content-Type': 'application/x-www-form-urlencoded',
                'Referer': login_url,
            })

            try:
                # v3.13.100 修复: .open 不接受 context 参数（SSL 上下文已注入 opener_nr 的 HTTPSHandler）
                with opener_nr.open(req, timeout=15) as resp:
                    resp.read()
            except urllib.error.HTTPError as e:
                if e.code in (301, 302):
                    location = e.headers.get('Location', '')
                    if 'accountroadmap' in location or 'home' in location:
                        self._log('学信网登录成功')
                        self._chsi_logged_in = True
                        return True

            self._log('学信网登录失败（可能需要验证码）')
            return False

        except Exception as e:
            self._log(f'登录异常: {e}')
            return False


    def _chsi_fetch_scores(self, sch_id: str, school_name: str,
                           province_id: str = '23',
                           years: list = None) -> List[Dict]:
        """从学信网获取院校录取分数线（需先登录）

        通过zyck/ajaxRs API获取数据，需要登录态。

        Args:
            sch_id: 院校ID
            school_name: 院校名称
            province_id: 省份ID，默认23(黑龙江)
            years: 年份列表
        """
        if years is None:
            years = [2026, 2025, 2024, 2023, 2022, 2021]

        results = []
        opener = getattr(self, '_chsi_opener', None)
        if not opener:
            # v3.13.100 修复: SSL 上下文经 HTTPSHandler 注入 build_opener（.open 无 context 参数）
            opener = urllib.request.build_opener(
                urllib.request.HTTPSHandler(context=_ctx),
                urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
            )

        for year in years:
            if self._canceled:
                break
            for score_type in ['schoolScore', 'specialScore']:
                if self._canceled:
                    break
                try:
                    post_data = urllib.parse.urlencode({
                        'schId': sch_id,
                        'provinceId': province_id,
                        'year': str(year),
                        'type': score_type,
                    }).encode('utf-8')

                    req = urllib.request.Request(
                        CRAWL_BASE_URLS["chsi_ajax"],
                        data=post_data,
                        headers={
                            'User-Agent': _USER_AGENT,
                            'Referer': CRAWL_BASE_URLS["chsi_referer"],
                            'Origin': CRAWL_BASE_URLS["chsi_origin"],
                            'X-Requested-With': 'XMLHttpRequest',
                            'Accept': 'application/json, text/javascript, */*; q=0.01',
                            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                        }
                    )
                    # v3.13.100 修复: .open 不接受 context 参数（SSL 上下文已注入 opener 的 HTTPSHandler）
                    with opener.open(req, timeout=15) as resp:
                        raw = resp.read().decode('utf-8', errors='replace')

                    try:
                        result = json.loads(raw)
                    except Exception as e:
                        self._log(f"  异常: {str(e)[:80]}")
                        continue

                    if not isinstance(result, dict) or not result.get('flag'):
                        continue

                    data = result.get('data', result.get('msg', {}))
                    if isinstance(data, dict):
                        items = data.get('list', data.get('item', []))
                    elif isinstance(data, list):
                        items = data
                    else:
                        continue

                    if not isinstance(items, list):
                        continue

                    for item in items:
                        if not isinstance(item, dict):
                            continue
                        min_score = item.get('min', item.get('minScore', item.get('fsx', '')))
                        min_section = item.get('min_section', item.get('minSection', item.get('wc', '')))
                        batch = item.get('local_batch_name', item.get('batchName', item.get('pc', '')))
                        category = item.get('category', item.get('local_type_name', ''))
                        major_name = item.get('spname', item.get('specialName', ''))

                        if min_score in ('-', '', None):
                            continue
                        try:
                            min_score = int(float(min_score))
                        except (ValueError, TypeError):
                            continue
                        if min_section in ('-', '', None, 0):
                            min_section = None
                        else:
                            try:
                                min_section = int(float(min_section))
                            except (ValueError, TypeError):
                                min_section = None

                        if not category:
                            category = '物理类'

                        rec = {
                            'name': school_name,
                            'min': min_score,
                            'min_section': min_section,
                            'batch': batch if batch else '本科批',
                            'year': str(year),
                            'category': category,
                            'source': 'gaokao.chsi.com.cn',
                        }
                        if major_name and score_type == 'specialScore':
                            rec['major_name'] = major_name
                        results.append(rec)

                except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
                    continue
                except Exception as e:
                    self._log(f"  异常: {str(e)[:80]}")
                    continue
                time.sleep(0.3)

        return results


    def _chsi_full_build_sdb(self, builtin, max_schools):
        """取院校数据库并裁剪到 max_schools。"""
        sdb = builtin.get('school_database', {}).get('all', [])
        if max_schools > 0:
            sdb = sdb[:max_schools]
        return sdb


    def _chsi_full_merge_record(self, rec, mt):
        """将单条 chsi 全量记录合并进 major_toudang(mt)，去重后返回新增条数。"""
        yr = str(rec.get('year', ''))
        cat = rec.get('category', '物理类')
        if not yr or rec.get('min') is None:
            return 0
        ex = mt.setdefault(yr, {}).setdefault(cat, [])
        key = (rec['name'], rec.get('major_name', ''), rec.get('min', 0), rec.get('batch', ''))
        found = False
        for e in ex:
            if isinstance(e, dict) and (e.get('name'), e.get('major_name', ''), e.get('min', 0), e.get('batch', '')) == key:
                if rec.get('min_section') and not e.get('min_section'):
                    e['min_section'] = rec['min_section']
                found = True
                break
        if not found:
            ex.append(rec)
            return 1
        return 0


    def fetch_chsi_full(self, username: str = '', password: str = '',
                        province_id: str = '23',
                        max_schools: int = 0) -> Dict[str, Any]:
        """从学信网gaokao.chsi.com.cn全量爬取录取数据

        完整流程：
        1. 登录学信网（如果提供了账号密码）
        2. 搜索所有院校的schId
        3. 通过ajaxRs API获取分数线数据
        4. 合并到builtin_data

        Args:
            username: 学信网账号（手机号）
            password: 学信网密码
            province_id: 省份ID，默认23(黑龙江)
            max_schools: 最多处理院校数，0=全部

        Returns:
            爬取结果统计
        """
        self._canceled = False
        self._log('=== 从学信网gaokao.chsi.com.cn全量爬取 ===')

        self._chsi_logged_in = False
        if username and password:
            if not self._chsi_login(username, password):
                self._log('登录失败，将以未登录模式运行（部分数据可能无法获取）')
        else:
            self._log('未提供账号密码，以未登录模式运行')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        sdb = self._chsi_full_build_sdb(builtin, max_schools)
        if not sdb:
            self._log('院校数据库为空')
            return {'error': '院校数据库为空'}

        mt = builtin.setdefault('major_toudang', {}).setdefault('黑龙江', {})

        cache_file = USER_DATA_DIR / "probe_cache" / "chsi_full.json"
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache = {}
        if cache_file.exists():
            try:
                cache = json.loads(cache_file.read_text(encoding='utf-8-sig'))
            except Exception as e:
                # v3.13.100 修复: 原为 except Exception: 未绑定 e，块内 str(e) 触发 NameError
                self._log(f"  异常: {str(e)[:80]}")
                pass

        total_new = 0
        new_schools = 0
        has_data = 0
        no_data = 0
        no_id = 0
        api_errors = 0

        for idx, school in enumerate(sdb):
            if self._canceled:
                break
            name = school.get('name', '')
            level = school.get('level', '')
            province = school.get('province', '')

            if name in cache and cache[name].get('status') in ('has_data', 'no_data', 'no_id'):
                continue

            if self._progress_callback:
                self._progress_callback(idx + 1, len(sdb),
                    f'chsi爬取 [{level}]{name}({province})')

            sch_id = self._search_chsi_school_id(name)
            if not sch_id:
                cache[name] = {'status': 'no_id', 'level': level, 'province': province}
                no_id += 1
                try:
                    cache_file.write_text(json.dumps(cache, ensure_ascii=False), encoding='utf-8')
                except Exception as e:
                    # v3.13.100 修复: 原为 except Exception: 未绑定 e，块内 str(e) 触发 NameError
                    self._log(f"  异常: {str(e)[:80]}")
                    pass
                time.sleep(0.3)
                continue

            records = self._chsi_fetch_scores(sch_id, name, province_id)

            if records:
                has_data += 1
                added = 0
                for rec in records:
                    yr = str(rec.get('year', ''))
                    cat = rec.get('category', '物理类')
                    if not yr or rec.get('min') is None:
                        continue

                    ex = mt.setdefault(yr, {}).setdefault(cat, [])
                    key = (rec['name'], rec.get('major_name', ''), rec.get('min', 0), rec.get('batch', ''))
                    found = False
                    for e in ex:
                        if isinstance(e, dict) and (e.get('name'), e.get('major_name', ''), e.get('min', 0), e.get('batch', '')) == key:
                            if rec.get('min_section') and not e.get('min_section'):
                                e['min_section'] = rec['min_section']
                            found = True
                            break
                    if not found:
                        ex.append(rec)
                        added += 1

                total_new += added
                if added > 0:
                    new_schools += 1
                cache[name] = {
                    'status': 'has_data', 'sch_id': sch_id,
                    'records': len(records), 'added': added,
                    'level': level, 'province': province,
                }
                self._log(f'  [{level}]{name}({province}): {len(records)}条(+{added})')
            else:
                no_data += 1
                cache[name] = {
                    'status': 'no_data', 'sch_id': sch_id,
                    'level': level, 'province': province,
                }

            try:
                cache_file.write_text(json.dumps(cache, ensure_ascii=False), encoding='utf-8')
            except Exception as e:
                # v3.13.100 修复: 原为 except Exception: 未绑定 e，块内 str(e) 触发 NameError
                self._log(f"  异常: {str(e)[:80]}")
                pass
            time.sleep(0.3)

        if total_new > 0:
            self._safe_save_builtin(builtin)

        self._log(f'chsi全量爬取{"取消" if self._canceled else "完成"}: '
                  f'+{total_new}条, +{new_schools}所院校')
        self._log(f'有数据: {has_data}, 无数据: {no_data}, 无ID: {no_id}, API错误: {api_errors}')
        bk_c, zk_c, _, _ = self._log_coverage(builtin)

        return {
            'new_items': total_new,
            'new_schools': new_schools,
            'has_data': has_data,
            'no_data': no_data,
            'no_id': no_id,
            'api_errors': api_errors,
            'total_probed': len(cache),
            'logged_in': self._chsi_logged_in,
            'bk_covered': bk_c,
            'zk_covered': zk_c,
        }
