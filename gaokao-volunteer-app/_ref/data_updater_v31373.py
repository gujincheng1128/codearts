"""
高考志愿填报助手 - 联网数据更新模块

支持从多个数据源抓取黑龙江省院校专业录取分数和位次数据：
  - kzhiyuan.com (快志愿) - 院校分数线(明文) + 专业分数线(字体反爬解码)
  - gaokao.cn (掌上高考) - 专业分数线API + 数据验证和校验

更新流程：
  run_full_update → Phase1(kzhiyuan抓取) → Phase2(gaokao验证) → Phase3(webfetch整合)
  → _save_update_history（记录更新历史）

  run_auto_supplement → kzhiyuan探测+爬取 → gaokao.chsi.com.cn补充 → gaokao.cn补充未覆盖院校

  fetch_gaokao_cn_supplement → 从gaokao.cn专业分数线API获取未覆盖院校数据

字体反爬说明：专业分数线页面使用 iconfont 自定义字体编码数字，
映射关系已破解（a0=0, a1=1, ..., a9=9），通过 _SIMPLE_FONT_MAP 解码。

gaokao.cn API说明：
  专业分数线API: https://api.eol.cn/gkcx/api/?access_token=&signsafe=
    &local_province_id={HLJ_PROVINCE_ID}&uri=apidata/api/gk/score/special
    &year={year}&page={page}&size={_EOL_SPECIAL_PAGE_SIZE}&local_type_name={category}
  注意: size参数最大20，超过会返回空数据。API有频率限制(1069)。
"""
from __future__ import annotations


import json
import urllib.request
import urllib.parse
import ssl
import time
import os
import re
import http.cookiejar
import logging
import threading
from datetime import datetime
from typing import Optional, Callable, Dict, List, Any

try:
    import orjson
    _HAS_ORJSON = True
except ImportError:
    _HAS_ORJSON = False

from .config import APP_DIR, USER_DATA_DIR, DATA_FILE, HLJ_PROVINCE_CODE, HLJ_PROVINCE_ID, CRAWL_BASE_URLS, DEFAULT_PROVINCE, SSL_VERIFY_ENABLED
from .data_loader import save_builtin_data

logger = logging.getLogger(__name__)



_ctx = ssl.create_default_context()
if SSL_VERIFY_ENABLED:
    logger.info("SSL证书验证已启用（生产环境模式）")
else:
    _ctx.check_hostname = False
    _ctx.verify_mode = ssl.CERT_NONE
    logger.warning("SSL证书验证已禁用（用于兼容目标网站证书），设置环境变量GAOKAO_SSL_VERIFY=1可启用验证")

_USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

_EOL_API_SUCCESS = '0000'
_EOL_API_RATE_LIMIT = '1069'
_EOL_SPECIAL_PAGE_SIZE = 20
_EOL_SCHOOL_PAGE_SIZE = 100
# v3.13.57：抓取年份与当前数据年（2026）对齐，此前 _CRAWL_YEARS 起点仍是 2025，
# 导致「自动补全 / KZ补全 / 学信网 / EOL」等按钮默认跳过 2026 年数据。
_CRAWL_YEARS = ['2026', '2025', '2024', '2023', '2022']
_CRAWL_YEARS_FULL = [2026, 2025, 2024, 2023, 2022, 2021, 2020]
# 单年兜底常量：仅用于「页面本身不携带年份」时必须假定一个年份的场景（如 gk100
# 全国排名页）。凡页面/表头能解析出真实年份的，一律以解析值为准 —— 硬编码会把
# 旧年数据错标成新年（v3.13.45 年份污染教训）。
_DEFAULT_CRAWL_YEAR = '2026'

# ── 省份归一（v3.13.57）──
# 院校库 school_database.all[].province 已于 v3.13.56 全量归一为 31 个大陆省级短名
# （'黑龙江' / '内蒙古' / '广西' / '西藏' / '宁夏' / '新疆' …，不带「省/市/自治区」后缀）。
# 历史代码用 ``.replace('省','').replace('市','')…`` 暴力剥离地级市脏值 —— 对
# 「广西壮族自治区」这类规范全称会残留「广西壮族」而对不上；统一改为查表归一，
# 未命中再回退剥离，保证任意来源（权威库 pro / nature 主管部门 / 用户导入）都能对上。
_PROVINCE_NORM = {
    '北京市': '北京', '天津市': '天津', '上海市': '上海', '重庆市': '重庆',
    '北京': '北京', '天津': '天津', '上海': '上海', '重庆': '重庆',
    '河北省': '河北', '山西省': '山西', '辽宁省': '辽宁', '吉林省': '吉林',
    '黑龙江省': '黑龙江', '江苏省': '江苏', '浙江省': '浙江', '安徽省': '安徽',
    '福建省': '福建', '江西省': '江西', '山东省': '山东', '河南省': '河南',
    '湖北省': '湖北', '湖南省': '湖南', '广东省': '广东', '海南省': '海南',
    '四川省': '四川', '贵州省': '贵州', '云南省': '云南', '陕西省': '陕西',
    '甘肃省': '甘肃', '青海省': '青海',
    '内蒙古自治区': '内蒙古', '内蒙古': '内蒙古',
    '广西壮族自治区': '广西', '广西': '广西',
    '西藏自治区': '西藏', '西藏': '西藏',
    '宁夏回族自治区': '宁夏', '宁夏': '宁夏',
    '新疆维吾尔自治区': '新疆', '新疆': '新疆',
    '台湾省': '台湾', '台湾': '台湾',
    '香港特别行政区': '香港', '香港': '香港',
    '澳门特别行政区': '澳门', '澳门': '澳门',
}


def _norm_province_key(name: str) -> str:
    """把任意形态的省份串归一到 31 个省级短名，用于排序 / 分组键比较。

    优先级：① 归一名表精确命中 → ② 剥离行政后缀（容忍地级市、自治州等历史脏值）。

    边界加固：非字符串入参（None / 数字 / 布尔）一律返回空串，与
    ``utils.normalize_province`` 口径一致，避免 ``123.strip`` 穿透到按钮主循环。
    """
    if not isinstance(name, str):
        return ''
    p = name.strip()
    if not p:
        return ''
    hit = _PROVINCE_NORM.get(p)
    if hit:
        return hit
    for suf in ('壮族自治区', '回族自治区', '维吾尔自治区', '自治区',
                '特别行政区', '省', '市'):
        if p.endswith(suf) and len(p) > len(suf):
            return p[: -len(suf)]
    return p


def _rec_eol_school_id(rec: dict) -> str:
    """读取一条记录里携带的 EOL 院校 ID（eol.cn 自有 id 空间）。

    v3.13.57 起新写入的字段名为 ``eol_school_id``；历史数据写的是 ``school_id``。
    两者都**不是**院校库主键 ``gaokao_school_id``（那才是可用于按校查询的 2896 个 ID），
    原名 ``school_id`` 极易被误当成后者 → 更名并在读写两侧双读兼容。
    """
    if not isinstance(rec, dict):
        return ''
    return str(rec.get('eol_school_id') or rec.get('school_id') or '')


_HEADERS = {
    'User-Agent': _USER_AGENT,
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'zh-CN,zh;q=0.9',
    'Referer': CRAWL_BASE_URLS["kzhiyuan"] + '/',
}

# ── EOL(gaokao.cn) 抓取公共片段 ──
# v3.13.40 抽取：此前 URL 构造、请求头、限速退避、分数/位次解析在
# _eol_supplement_step1_step2 与 _kzy_supplement_step2_step3 中各重复 2 次，
# 共 4 份拷贝；统一到以下模块级函数，消除冗余并保证各入口口径一致。
_EOL_HEADERS = {
    'User-Agent': _USER_AGENT,
    'Referer': CRAWL_BASE_URLS["eol_referer"],
    'Accept': 'application/json, text/plain, */*',
    'Origin': 'https://www.gaokao.cn',
}


def _eol_url(uri: str, year, page: int, size: int, category: str = '',
             province_id=None) -> str:
    """构造 EOL(gaokao.cn) 接口 URL。

    :param uri: 接口路径，如 ``apidata/api/gk/score/special``
    :param year: 年份
    :param page: 页码（从 1 开始）
    :param size: 每页条数（special 上限 20、school 上限 100，超限返回空）
    :param category: 科类（物理类/历史类）；为空则不拼该参数
    :param province_id: 省份 ID，默认黑龙江（``HLJ_PROVINCE_ID``）
    """
    url = (f'{CRAWL_BASE_URLS["eol_api"]}'
           f'&local_province_id={HLJ_PROVINCE_ID if province_id is None else province_id}'
           f'&uri={uri}'
           f'&year={year}&page={page}&size={size}')
    if category:
        url += f'&local_type_name={urllib.parse.quote(category)}'
    return url


def _eol_rate_limit_wait(rate_limits: int) -> int:
    """按累计限速次数返回退避秒数（90s 起线性增长，上限 600s）。"""
    return min(90 * rate_limits, 600)


def _eol_parse_score(item: dict):
    """从 EOL 条目解析 ``(最低分, 最低位次)``。

    分数缺失或非法时返回 ``(None, None)``（调用方应跳过该条）；
    位次缺失属常见情况（部分年份不公布），此时位次为 None 而分数仍有效。
    非 dict 入参（脏数据）按缺分处理，避免 AttributeError。
    """
    if not isinstance(item, dict):
        return None, None
    raw_score = item.get('min')
    if raw_score in ('-', '', None):
        return None, None
    try:
        score = int(raw_score)
    except (ValueError, TypeError):
        return None, None

    raw_rank = item.get('min_section')
    if raw_rank in ('-', '', None, 0):
        return score, None
    try:
        return score, int(raw_rank)
    except (ValueError, TypeError):
        return score, None


def _eol_special_record(item: dict, year, score: int, rank, with_series: bool = True) -> dict:
    """构建专业级(score/special)记录。

    非 dict 入参（脏数据）按空条目处理，保证始终返回 dict 契约。
    """
    if not isinstance(item, dict):
        item = {}
    lt = item.get('local_type_name', '') or ''
    norm_cat = '历史类' if '历史' in lt or '文科' in lt else '物理类'
    yr = str(year)
    rec = {
        'name': item.get('name', '').strip(),
        'major_name': item.get('spname') or item.get('sp_name') or '',
        'min': score, 'min_section': rank,
        'batch': item.get('local_batch_name', '') or '',
        'year': yr, 'category': norm_cat, 'province': '黑龙江',
        'source': 'eol_special',
    }
    if with_series:
        rec['scores'] = {yr: score}
        if rank is not None:
            rec['ranks'] = {yr: rank}
    return rec


def _eol_school_record(name: str, year, category: str, score: int, rank,
                       batch: str, with_series: bool = True) -> dict:
    """构建院校级(score/school)记录（专业名固定为“院校分数线”占位）。"""
    yr = str(year)
    rec = {
        'name': name, 'major_name': '院校分数线',
        'min': score, 'min_section': rank,
        'batch': batch, 'year': yr,
        'local_type_name': category, 'province': '黑龙江',
        'source': 'eol_school',
    }
    if with_series:
        rec['scores'] = {yr: score}
        if rank is not None:
            rec['ranks'] = {yr: rank}
    return rec


def _collect_school_names(mt: dict) -> set:
    """汇总专业级结构 ``{年: {科类: [记录]}}`` 中已出现的全部校名。

    根节点非 dict（脏数据/未初始化）时返回空集合，不抛异常。
    """
    names = set()
    if not isinstance(mt, dict):
        return names
    for yd in mt.values():
        if not isinstance(yd, dict):
            continue
        for cat_recs in yd.values():
            if not isinstance(cat_recs, list):
                continue
            for r in cat_recs:
                if isinstance(r, dict):
                    names.add(r.get('name', ''))
    return names


def _seed_mt_dedup(mt: dict) -> dict:
    """按 ``(年, 科类)`` 预先播种专业级去重集合，避免抓取中反复全量扫描。

    根节点非 dict（脏数据/未初始化）时返回空字典，不抛异常。
    """
    dedup = {}
    if not isinstance(mt, dict):
        return dedup
    for yr, yd in mt.items():
        if not isinstance(yd, dict):
            continue
        for c, entries in yd.items():
            if not isinstance(entries, list):
                continue
            dedup[(yr, c)] = {
                (e.get('name', ''), e.get('major_name', ''),
                 str(e.get('min', '')), e.get('batch', ''))
                for e in entries if isinstance(e, dict)
            }
    return dedup


class DataUpdater:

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
        self._ckpt_path = USER_DATA_DIR / '.crawl_2026_ckpt.txt'
        self._ckpt_done_path = USER_DATA_DIR / '.crawl_2026_done'
        self._watchdog_poll_sec = 60
        self._watchdog_log_lines = []

    def set_progress_callback(self, callback: Callable[[int, int, str], None]):
        self._progress_callback = callback

    def _log(self, msg: str):
        line = f'[{datetime.now().strftime("%H:%M:%S")}] {msg}'

        if self.log_callback:
            self.log_callback(line)

    def cancel(self):
        self._log('用户请求取消更新')
        self._canceled = True

    def _fetch_html(self, url: str, retries: int = 2, timeout: int = 15) -> Optional[str]:
        for attempt in range(retries):
            if self._canceled:
                return None
            try:
                req = urllib.request.Request(url, headers=_HEADERS)
                with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as resp:
                    return resp.read().decode('utf-8', errors='replace')
            except ConnectionError as e:
                self._log(f'  连接失败({attempt+1}/{retries}): {str(e)[:60]}')
                if attempt < retries - 1:
                    time.sleep(1)
            except TimeoutError as e:
                self._log(f'  请求超时({attempt+1}/{retries}): {str(e)[:60]}')
                if attempt < retries - 1:
                    time.sleep(1)
            except (urllib.error.URLError, urllib.error.HTTPError) as e:
                self._log(f'  请求失败({attempt+1}/{retries}): {str(e)[:60]}')
                if attempt < retries - 1:
                    time.sleep(1)
            except Exception as e:
                self._log(f'  请求异常: {str(e)[:60]}')
                if attempt < retries - 1:
                    time.sleep(1)
        return None

    def _safe_json_get(self, url: str, timeout: int = 10,
                       extra_headers: Optional[dict] = None) -> Optional[dict]:
        """统一的安全 JSON GET：构造请求、发起、解析，失败时返回 None 不抛异常。

        消除各处重复的「构造 Request + urlopen + json.loads」样板代码，
        并对空响应、非 JSON 内容做容错（避免爬虫因单条数据异常而中断）。
        """
        headers = {
            'User-Agent': _USER_AGENT,
            'Accept': 'application/json, text/plain, */*',
        }
        if extra_headers:
            headers.update(extra_headers)
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as resp:
                raw = resp.read()
            if not raw:
                self._log('  JSON 响应为空')
                return None
            text = raw.decode('utf-8', errors='replace')
            return json.loads(text)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError,
                ConnectionError, ValueError, UnicodeDecodeError) as e:
            self._log(f'  JSON 请求失败: {str(e)[:60]}')
            return None
        except Exception as e:  # 兜底：任何意外都不应中断爬虫主流程
            self._log(f'  JSON 请求异常: {str(e)[:60]}')
            return None


    def verify_with_gaokao_cn(self, school_name: str, year: int, category: str,
                               score: int, rank: Optional[int]) -> Dict[str, Any]:
        url = (f'{CRAWL_BASE_URLS["eol_api"]}'
               f'&local_province_id={HLJ_PROVINCE_ID}'
               f'&uri=apidata/api/gk/score/special'
               f'&year={year}&page=1&size=10'
               f'&local_type_name={urllib.parse.quote(category)}')
        try:
            data = self._safe_json_get(
                url, timeout=10,
                extra_headers={'Referer': CRAWL_BASE_URLS["eol_referer"]},
            )
            if data is None:
                return {'verified': False, 'reason': 'API 无响应或解析失败'}
            if data.get('code') != _EOL_API_SUCCESS:
                return {'verified': False, 'reason': f'API错误: {data.get("code")}'}
            items = data.get('data', {}).get('item', [])
            for item in items:
                if item.get('name', '').strip() == school_name:
                    gaokao_min = item.get('min')
                    gaokao_rank = item.get('min_section')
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
                        'verified': True,
                        'score_match': score_match,
                        'rank_match': rank_match,
                        'gaokao_min': gaokao_min,
                        'gaokao_rank': gaokao_rank,
                        'kzy_min': score,
                        'kzy_rank': rank,
                    }
            return {'verified': False, 'reason': '未在gaokao.cn找到该校'}
        except (urllib.error.URLError, json.JSONDecodeError, OSError, ValueError, TimeoutError) as e:
            return {'verified': False, 'reason': str(e)}

    def _convert_item(self, item: Dict) -> Dict:
        local_type = item.get('local_type_name', '') or item.get('sg_name', '') or ''
        category = self._normalize_category(local_type)

        year = item.get('year')
        min_score = item.get('min')
        if min_score in ('-', '', None):
            min_score = None
        else:
            try:
                min_score = int(min_score)
            except (ValueError, TypeError):
                min_score = None

        min_section = item.get('min_section')
        if min_section in ('-', '', None, 0):
            min_section = None
        else:
            try:
                min_section = int(min_section)
            except (ValueError, TypeError):
                min_section = None

        spname = item.get('spname') or item.get('sp_name') or item.get('major_name') or ''
        school_name = item.get('name', '')
        source = item.get('source', 'unknown')

        return {
            'name': school_name,
            'major_name': spname,
            'min': min_score,
            'min_section': min_section,
            'batch': item.get('local_batch_name', '') or item.get('batch', ''),
            'year': year,
            'category': category,
            'source': source,
        }

    def _lookup_rank(self, score_tables: Dict, year: str, category: str, score: Any) -> Optional[int]:
        if score is None or score == '' or score == '-' or score == 0:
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
            for s, r in cat_data.items():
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
            key = item.get('id', '') or f"{item.get('name', '')}-{item.get('spname', '')}-{item.get('year', '')}-{item.get('sg_name', '')}"
            if key not in seen:
                seen.add(key)
                result.append(item)
        return result

    def _stats_major_toudang(self, mt: Dict) -> Dict[str, Any]:
        stats = {'total': 0, 'schools': set(), 'with_rank': 0, 'by_year_cat': {}}
        if not isinstance(mt, dict):
            return stats
        for year, year_data in mt.items():
            if not isinstance(year_data, dict):
                continue
            for cat, items in year_data.items():
                if not isinstance(items, list):
                    continue
                stats['total'] += len(items)
                stats['by_year_cat'][(year, cat)] = len(items)
                for item in items:
                    if isinstance(item, dict):
                        stats['schools'].add(item.get('name', ''))
                        if item.get('min_section') not in (None, '', 0):
                            stats['with_rank'] += 1
        return stats

    def _scan_webfetch_files(self, webfetch_dir) -> List[tuple]:

        result = []
        seen_paths = set()
        skip_patterns = ('progress', 'test', 'curl', 'probe', 'logic', 'signsafe',
                         'filter_config', 'login', 'school_code', 'school_list',
                         'school_name', 'schools_flat', 'found_static', 'api_logic')
        dirs_to_scan = [webfetch_dir]

        project_webfetch = APP_DIR / "webfetch_data"
        if project_webfetch != webfetch_dir:
            dirs_to_scan.append(project_webfetch)
        for d in dirs_to_scan:
            if not d.exists():
                continue
            for filepath in sorted(d.glob('*.json')):
                if str(filepath) in seen_paths:
                    continue
                seen_paths.add(str(filepath))
                name = filepath.name.lower()
                if any(p in name for p in skip_patterns):
                    continue
                year_match = re.search(r'(20\d{2})', filepath.stem)
                year_label = year_match.group(1) if year_match else ''
                result.append((str(filepath), year_label))
        return result

    def _load_scores_file(self, filepath: str) -> List[Dict]:
        try:
            with open(filepath, 'r', encoding='utf-8-sig') as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
            elif isinstance(data, dict):
                d = data.get('data')
                if isinstance(d, dict):
                    return d.get('item', d.get('list', d.get('newsdata', [])))
                elif isinstance(d, list):
                    return d
            return []
        except (json.JSONDecodeError, OSError, UnicodeDecodeError, ValueError) as e:
            self._log(f'加载文件失败 {filepath}: {e}')
            return []

    def integrate_data(self) -> Dict[str, Any]:
        self._log('开始整合数据到 builtin_data.json...')

        try:
            if _HAS_ORJSON:
                with open(DATA_FILE, 'rb') as f:
                    builtin = orjson.loads(f.read())
            else:
                with open(DATA_FILE, 'r', encoding='utf-8-sig') as f:
                    builtin = json.load(f)
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
            self._log(f'加载内置数据失败: {e}')
            return {'added_records': 0, 'total_records': 0, 'schools_by_year': {},
                    'category_by_year': {}, 'file_size_mb': 0, 'canceled': False, 'error': str(e)}

        if not isinstance(builtin, dict):
            return {'added_records': 0, 'total_records': 0, 'schools_by_year': {},
                    'category_by_year': {}, 'file_size_mb': 0, 'canceled': False, 'error': '数据格式异常'}

        score_tables_hlj = builtin.get('score_tables', {}).get('黑龙江', {})
        mt = builtin.setdefault('major_toudang', {}).setdefault('黑龙江', {})

        before_stats = self._stats_major_toudang(mt)
        self._log(f'补全前: {before_stats["total"]} 条, {len(before_stats["schools"])} 所院校, 有位次 {before_stats["with_rank"]} 条')

        webfetch_dir = USER_DATA_DIR / "webfetch_data"
        score_files = self._scan_webfetch_files(webfetch_dir)
        self._log(f'发现 {len(score_files)} 个候选数据文件')

        all_converted = {}
        stats = {'total': 0, 'valid': 0, 'invalid': 0, 'files_used': 0}

        for idx, (filepath, year_label) in enumerate(score_files):
            if self._canceled:
                break
            filename = os.path.basename(filepath)
            if self._progress_callback:
                self._progress_callback(idx + 1, len(score_files), f'整合文件 {filename}')

            items = self._load_scores_file(filepath)
            if not items:
                continue
            self._log(f'处理 {filename}: {len(items)} 条记录')
            stats['total'] += len(items)
            stats['files_used'] += 1

            for item in items:
                converted = self._convert_item(item)
                if converted['min'] is not None:
                    year = str(converted['year'])
                    category = converted['category']
                    if converted['min_section'] is None:
                        rank = self._lookup_rank(score_tables_hlj, year, category, converted['min'])
                        if rank is not None:
                            converted['min_section'] = rank
                    if converted['min_section'] is not None:
                        converted['ranks'] = {year: converted['min_section']}
                    all_converted.setdefault(year, {}).setdefault(category, []).append(converted)
                    stats['valid'] += 1
                else:
                    stats['invalid'] += 1

        self._log(f'解析完成: 文件{stats["files_used"]}个, 总{stats["total"]}, 有效{stats["valid"]}, 无效{stats["invalid"]}')

        added = 0
        for year, year_data in all_converted.items():
            for category, items in year_data.items():
                existing = mt.get(year, {}).get(category, [])
                existing_keys = set()
                for e in existing:
                    key = (e.get('name', ''), e.get('major_name', ''), e.get('min', ''), e.get('batch', ''))
                    existing_keys.add(key)
                for item in items:
                    key = (item.get('name', ''), item.get('major_name', ''), item.get('min', ''), item.get('batch', ''))
                    if key not in existing_keys:
                        existing.append(item)
                        existing_keys.add(key)
                        added += 1
                mt.setdefault(year, {})[category] = existing

        self._log(f'新增 {added} 条专业分数数据')

        after_stats = self._stats_major_toudang(mt)
        self._log(f'补全后: {after_stats["total"]} 条, {len(after_stats["schools"])} 所院校, 有位次 {after_stats["with_rank"]} 条')

        delta_by_year_cat = {}
        all_keys = set(after_stats['by_year_cat'].keys()) | set(before_stats['by_year_cat'].keys())
        for (year, cat) in all_keys:
            before = before_stats['by_year_cat'].get((year, cat), 0)
            after = after_stats['by_year_cat'].get((year, cat), 0)
            if after != before:
                delta_by_year_cat[f'{year}_{cat}'] = {'before': before, 'after': after, 'delta': after - before}

        self._log('整合后 major_toudang 统计:')
        total = 0
        schools_by_year = {}
        category_by_year = {}
        for year, year_data in mt.items():
            schools_by_year[year] = set()
            category_by_year[year] = {}
            for cat, items in year_data.items():
                has_rank = sum(1 for i in items if i.get('min_section') is not None and i.get('min_section') != 0)
                total += len(items)
                category_by_year[year][cat] = len(items)
                for item in items:
                    schools_by_year[year].add(item.get('name', ''))
                self._log(f'  {year} {cat}: {len(items)} 条, 有位次: {has_rank}')
            self._log(f'  {year} 院校数: {len(schools_by_year[year])}')
        self._log(f'  总计: {total} 条')

        self._safe_save_builtin(builtin)
        size = os.path.getsize(self.builtin_file)
        self._log(f'文件大小: {size / 1024 / 1024:.1f} MB')

        return {
            'added_records': added,
            'total_records': total,
            'schools_by_year': {k: len(v) for k, v in schools_by_year.items()},
            'category_by_year': category_by_year,
            'file_size_mb': size / 1024 / 1024,
            'canceled': self._canceled,
            'files_used': stats['files_used'],
            'before_total': before_stats['total'],
            'before_schools': len(before_stats['schools']),
            'before_with_rank': before_stats['with_rank'],
            'after_total': after_stats['total'],
            'after_schools': len(after_stats['schools']),
            'after_with_rank': after_stats['with_rank'],
            'delta_by_year_cat': delta_by_year_cat,
        }

    def _save_update_history(self, result: Dict[str, Any]):

        history_dir = USER_DATA_DIR / "update_history"
        history_dir.mkdir(parents=True, exist_ok=True)
        history_file = history_dir / "update_history.json"
        history = []
        if history_file.exists():
            try:
                with open(history_file, 'r', encoding='utf-8-sig') as f:
                    history = json.load(f)
                if not isinstance(history, list):
                    history = []
            except (json.JSONDecodeError, OSError):
                history = []
        integrate = result.get('integrate_result', {})
        crawl_results = result.get('crawl_results', [])
        crawl_summary = []
        for r in crawl_results:
            src = r.get('source', '')
            crawl_summary.append({
                'source': src,
                'year': r.get('year', ''),
                'school_count': r.get('school_count', 0),
                'school_score_count': r.get('school_score_count', 0),
                'major_score_count': r.get('major_score_count', 0),
            })
        update_record = {
            'timestamp': result.get('timestamp', datetime.now().isoformat()),
            'update_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'sources': result.get('sources', []),
            'canceled': result.get('canceled', False),
            'crawl_summary': crawl_summary,
            'integrate': {
                'added_records': integrate.get('added_records', 0),
                'total_records': integrate.get('total_records', 0),
                'before_total': integrate.get('before_total', 0),
                'after_total': integrate.get('after_total', 0),
                'before_schools': integrate.get('before_schools', 0),
                'after_schools': integrate.get('after_schools', 0),
                'before_with_rank': integrate.get('before_with_rank', 0),
                'after_with_rank': integrate.get('after_with_rank', 0),
                'file_size_mb': integrate.get('file_size_mb', 0),
            },
            'verify_summary': result.get('verify_summary', {}),
        }
        history.insert(0, update_record)
        history = history[:50]
        try:
            with open(history_file, 'w', encoding='utf-8') as f:
                json.dump(history, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self._log(f'保存更新历史失败: {e}')

    def get_update_history(self) -> List[Dict[str, Any]]:

        history_file = USER_DATA_DIR / "update_history" / "update_history.json"
        if not history_file.exists():
            return []
        try:
            with open(history_file, 'r', encoding='utf-8-sig') as f:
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
                        if isinstance(item, dict) and item.get('name'):
                            schools.add(item['name'])
            if schools:
                result[year] = schools
        return result

    def run_full_update(self, sources: Optional[List[str]] = None) -> Dict[str, Any]:
        self._canceled = False
        if sources is None:
            sources = ['kzhiyuan.com', 'gaokao.cn']
        self._log(f'=== 开始联网数据更新 (数据源: {", ".join(sources)}) ===')
        self._log(f'开始时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
        crawl_results = []
        all_years = _CRAWL_YEARS_FULL
        if 'kzhiyuan.com' in sources:
            crawl_results = self._run_full_update_phase1(all_years)
        verify_summary = {'verified': 0, 'mismatch': 0, 'failed': 0}
        if 'gaokao.cn' in sources and not self._canceled:
            verify_summary = self._run_full_update_phase2()
        if not self._canceled:
            integrate_result = self.integrate_data()
        else:
            integrate_result = {'canceled': True}
        final_result = {
            'sources': sources,
            'crawl_results': crawl_results,
            'integrate_result': integrate_result,
            'verify_summary': verify_summary,
            'canceled': self._canceled,
            'timestamp': datetime.now().isoformat(),
            'update_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        }
        if not self._canceled:
            self._save_update_history(final_result)
        self._log(f'完成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
        self._log('=== 联网数据更新完成 ===')
        return final_result

    def _run_full_update_phase1(self, all_years):
        crawl_results = []
        self._log('[kzhiyuan.com] 开始抓取分数线数据...')

        try:
            with open(self.builtin_file, 'r', encoding='utf-8-sig') as f:
                builtin = json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            self._log(f'数据文件解析失败: {e}')
            builtin = {}
        except (FileNotFoundError, PermissionError) as e:
            self._log(f'数据文件访问失败: {e}')
            builtin = {}

        school_db = builtin.get('school_database', {}).get('all', [])
        existing_mt = builtin.get('major_toudang', {}).setdefault('黑龙江', {})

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
            self._log(f'kzy会话建立失败: {str(e)[:60]}')
            opener = None

        # Step 1: 优先更新最新年份 — 对已有院校补缺失年份
        self._log('[Step 1] 优先更新最新年份数据 (2026→2020)...')
        missing_by_year = {}
        year_strs = [str(y) for y in all_years]
        for i, year_str in enumerate(year_strs):
            if i + 1 < len(year_strs):
                prev_year_str = year_strs[i + 1]
                prev_schools = schools_by_year.get(prev_year_str, set())
                cur_schools = schools_by_year.get(year_str, set())
                missing = list((prev_schools - cur_schools) - {''})
                if missing:
                    missing_by_year[year_str] = missing
                    self._log(f'  {year_str}年缺失(相比{prev_year_str}年): {len(missing)}所院校')

        step1_total = sum(len(v) for v in missing_by_year.values())
        task_idx = 0

        if step1_total == 0:
            self._log('  所有年份已是最新，无需补充')
        else:
            for year_str in year_strs:
                missing = missing_by_year.get(year_str, [])
                if not missing:
                    continue
                self._log(f'  补充{year_str}年 {len(missing)}所院校数据...')
                for school_name in missing:
                    if self._canceled:
                        break
                    task_idx += 1
                    if self._progress_callback:
                        self._progress_callback(task_idx, step1_total,
                            f'补充{year_str} {school_name} ({task_idx}/{step1_total})')

                    kzy_code = kzy_code_cache.get(school_name)
                    if not kzy_code and opener:
                        try:
                            kzy_code = self._search_kzy_code_v2(opener, school_name)
                        except Exception:
                            logger.debug("Silent exception")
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
                        except Exception:
                            logger.debug("Silent exception")
                            pass

                if self._canceled:
                    break

            self._log(f'  Step1完成: {total_records}条记录')

        # Step 2: 补未覆盖的本科+专科院校
        no_data_count = 0
        new_schools = []
        if not self._canceled:
            self._log('[Step 2] 补充未覆盖的本科+专科院校...')
            for s in school_db:
                if not isinstance(s, dict):
                    continue
                name = s.get('name', '')
                if name not in all_existing:
                    new_schools.append(name)

            self._log(f'  未覆盖院校: {len(new_schools)}所')

            step2_records = 0
            for school_name in new_schools:
                if self._canceled:
                    break
                task_idx += 1
                if self._progress_callback:
                    self._progress_callback(task_idx, step1_total + len(new_schools),
                        f'探测未覆盖 {school_name} ({task_idx}/{step1_total + len(new_schools)})')

                kzy_code = kzy_code_cache.get(school_name)
                if not kzy_code and opener:
                    try:
                        kzy_code = self._search_kzy_code_v2(opener, school_name)
                    except Exception:
                        logger.debug("Silent exception")
                        kzy_code = None
                    if kzy_code:
                        kzy_code_cache[school_name] = kzy_code
                    else:
                        continue

                if kzy_code and opener:
                    try:
                        has = self._probe_has_data_v2(opener, kzy_code)
                    except Exception:
                        logger.debug("Silent exception")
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
                    except Exception:
                        logger.debug("Silent exception")
                        pass

            self._log(f'  Step2完成: {no_data_count}所无黑龙江数据, {step2_records}条记录')

        crawl_results.append({
            'source': 'kzhiyuan.com',
            'year': ', '.join(str(y) for y in all_years),
            'school_count': len(kzy_code_cache),
            'step1_supplemented': step1_total,
            'step2_uncovered_count': len(new_schools) if not self._canceled else 0,
            'step2_no_data': no_data_count if not self._canceled else 0,
            'total_records': total_records,
            'canceled': self._canceled,
        })
        self._log(f'[kzhiyuan.com] 抓取完成: {len(kzy_code_cache)}所院校, {total_records}条记录')

        if crawl_cache:
            tg_a, mt_u = self._merge_crawl_to_builtin(builtin, crawl_cache)
            self._log(f'  合并: toudang_groups+{tg_a}, 位次填充+{mt_u}')

        if save_builtin_data(builtin, compact=True):
            self._log('  已保存到用户数据目录')
        else:
            self._log('  保存失败！')
        return crawl_results

    def _run_full_update_phase2(self):
        self._log('[gaokao.cn] 开始验证校验...')

        try:
            output_file = USER_DATA_DIR / "builtin_data.json"
            if not output_file.exists():
                output_file = self.builtin_file
            with open(output_file, 'r', encoding='utf-8-sig') as f:
                builtin = json.load(f)
        except Exception:
            builtin = {}

        mt = builtin.get('major_toudang', {}).get('黑龙江', {})
        verified_count = 0
        mismatch_count = 0
        failed_count = 0
        sample_schools = list(set(
            item.get('name', '')
            for year_data in mt.values() if isinstance(year_data, dict)
            for cat_items in year_data.values() if isinstance(cat_items, list)
            for item in cat_items if isinstance(item, dict)
        ))[:30]

        for idx, school_name in enumerate(sample_schools):
            if self._canceled:
                break
            if self._progress_callback:
                self._progress_callback(idx + 1, len(sample_schools),
                    f'gaokao.cn 验证 {school_name} ({idx+1}/{len(sample_schools)})')

            for year_str in ['2025', '2026']:
                for category in ['物理类', '历史类']:
                    items = mt.get(year_str, {}).get(category, [])
                    school_items = [i for i in items if isinstance(i, dict) and i.get('name') == school_name and i.get('major_name') == '院校分数线']
                    if not school_items:
                        continue
                    item = school_items[0]
                    result = self.verify_with_gaokao_cn(
                        school_name, int(year_str), category,
                        item.get('min'), item.get('min_section'))
                    if result.get('verified'):
                        verified_count += 1
                        if result.get('score_match') is False:
                            mismatch_count += 1
                            self._log(f'  ⚠ {school_name} {year_str}{category}: '
                                      f'快志愿={result["kzy_min"]}, 掌上高考={result["gaokao_min"]}')
                    else:
                        failed_count += 1
                    break
                break

        verify_summary = {
            'verified': verified_count,
            'mismatch': mismatch_count,
            'failed': failed_count,
            'total_checked': len(sample_schools),
        }
        self._log(f'[gaokao.cn] 验证完成: {verified_count}一致, {mismatch_count}不一致, {failed_count}未找到')
        return verify_summary


    # ═══════════════ 自动补全功能 ═══════════════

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
            except Exception:
                logger.debug("Silent exception")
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
            schools = result.get('data', [])
            if not schools:
                continue
            for s in schools:
                if s.get('title', '').strip() == school_name:
                    return str(s.get('kzy_code', ''))
            for s in schools:
                st = s.get('title', '').strip()
                if school_name.startswith(st[:4]) or st.startswith(school_name[:4]):
                    return str(s.get('kzy_code', ''))
            return str(schools[0].get('kzy_code', ''))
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
                except Exception:
                    logger.debug("Silent exception")
                    continue
                if html:
                    all_records.extend(self._parse_schscore_v2(
                        html, school_name, kzy_code, int(year), wenli,
                        province_code=province_code, province_name=province_name))
                time.sleep(0.5)
        return all_records

    def _load_builtin_dict(self):
        """读取内置数据文件，返回 dict；读取失败或格式异常时返回 None。

        与 _load_builtin() 的区别：本方法用 None 表示失败，便于调用方自行决定
        是中止（return {'error': ...}）还是降级为空数据继续跑。
        """
        try:
            with open(self.builtin_file, 'r', encoding='utf-8-sig') as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            self._log(f'加载数据失败: {e}')
            return None
        if not isinstance(data, dict):
            self._log(f'内置数据格式异常（非字典）: {type(data).__name__}')
            return None
        return data

    def _load_builtin(self):
        try:
            with open(self.builtin_file, 'r', encoding='utf-8-sig') as f:
                return json.load(f)
        except Exception as e:
            self._log(f'加载数据失败: {e}')
            return {'error': str(e)}

    def _load_json_cache(self, name):
        cache_dir = USER_DATA_DIR / "probe_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / f"{name}.json"
        if cache_file.exists():
            try:
                return json.loads(cache_file.read_text(encoding='utf-8-sig'))
            except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
                self._log(f'缓存加载失败({name}): {e}')
        return {}

    def _save_json_cache(self, name, data):
        cache_dir = USER_DATA_DIR / "probe_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / f"{name}.json"
        try:
            cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        except OSError as e:
            self._log(f'缓存保存失败({name}): {e}')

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
            self._log('  安全保存builtin_data成功')
        else:
            self._log('保存builtin_data失败！')

    @staticmethod
    def _parse_score_value(val, treat_zero_as_none: bool = False):
        if val is None or val in ('-', ''):
            return None
        if treat_zero_as_none and val == 0:
            return None
        try:
            return int(float(val))
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _parse_section_value(val):
        # 与 _parse_score_value 逻辑一致，仅位次把 0 视为缺失
        return DataUpdater._parse_score_value(val, treat_zero_as_none=True)

    def _get_covered_schools(self, builtin, province=DEFAULT_PROVINCE):
        covered = set()
        for key in ['toudang_groups', 'major_toudang']:
            for yd in builtin.get(key, {}).get(province, {}).values():
                if not isinstance(yd, dict):
                    continue
                for entries in yd.values():
                    if not isinstance(entries, list):
                        continue
                    for e in entries:
                        if isinstance(e, dict) and e.get('name'):
                            covered.add(e['name'])
        return covered

    @staticmethod
    def _normalize_category(raw):
        from .utils import normalize_category
        return normalize_category(raw)

    def _dedup_append(self, entries, rec, key_fields=('name', 'major_name', 'min', 'batch'),
                       update_section=True):
        key = tuple(rec.get(k, '' if k != 'min' else 0) for k in key_fields)
        for e in entries:
            if isinstance(e, dict):
                ek = tuple(e.get(k, '' if k != 'min' else 0) for k in key_fields)
                if ek == key:
                    if update_section and rec.get('min_section') and not e.get('min_section'):
                        e['min_section'] = rec['min_section']
                    return False
        entries.append(rec)
        return True

    def _dedup_append_nested(self, data, year, category, rec,
                              key_fields=('name', 'major_name', 'min', 'batch')):
        entries = data.setdefault(str(year), {}).setdefault(category, [])
        return self._dedup_append(entries, rec, key_fields=key_fields)

    # ────────────── 去重合并统一工具（v3.12.0 性能优化 + 重复代码提取）──────────────

    def _merge_kzy_record(self, mt_prov, tg_prov, rec, mt_dedup, tg_dedup):
        """将一条 kzhiyuan 记录去重并入 major_toudang / toudang_groups。

        使用持久化集合（mt_dedup/tg_dedup）做 O(1) 判重，消除原 ``any()`` 线性扫描的
        O(n²) 开销。调用方须在进入循环前用 :meth:`_seed_dedup_caches` 初始化缓存（覆盖已有数据）。
        返回新增的 major_toudang 条数（0 或 1）。
        """
        yr = str(rec.get('year', ''))
        cat = rec.get('category', '物理类')
        if not yr or rec.get('min') is None:
            return 0
        added = 0

        mt_list = mt_prov.setdefault(yr, {}).setdefault(cat, [])
        mt_key = (rec.get('name', ''), rec.get('major_name', ''),
                  rec.get('min'), rec.get('batch', ''))
        mt_dk = mt_dedup.setdefault((yr, cat), set())
        if mt_key not in mt_dk:
            mt_list.append(rec)
            mt_dk.add(mt_key)
            added += 1

        tg_list = tg_prov.setdefault(yr, {}).setdefault(cat, [])
        tg_key = (rec.get('name', ''), rec.get('min'))
        tg_dk = tg_dedup.setdefault((yr, cat), set())
        if tg_key not in tg_dk:
            tg_list.append({k: rec.get(k) for k in
                            ('name', 'min', 'min_section', 'batch',
                             'source', 'province', 'category')})
            tg_list[-1]['year'] = yr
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
                mt_dedup[(yr, '物理类')] = set()
                mt_dedup[(yr, '历史类')] = set()
                continue
            for c, entries in yd.items():
                if not isinstance(entries, list):
                    mt_dedup[(yr, c)] = set()
                    continue
                s = set()
                for e in entries:
                    if isinstance(e, dict):
                        s.add((e.get('name', ''), e.get('major_name', ''),
                               e.get('min'), e.get('batch', '')))
                mt_dedup[(yr, c)] = s
        for yr, yd in tg_prov.items():
            if not isinstance(yd, dict):
                tg_dedup[(yr, '物理类')] = set()
                tg_dedup[(yr, '历史类')] = set()
                continue
            for c, entries in yd.items():
                if not isinstance(entries, list):
                    tg_dedup[(yr, c)] = set()
                    continue
                s = set()
                for e in entries:
                    if isinstance(e, dict):
                        s.add((e.get('name', ''), str(e.get('min', ''))))
                tg_dedup[(yr, c)] = s
        return mt_dedup, tg_dedup

    def _append_eol_special_mt(self, mt, mt_dedup, yr, norm_cat, name, sp,
                               ms, mr, batch):
        """构建 eol 专业级记录并去重并入 major_toudang（O(1) 持久化判重）。

        消除 eol_supplement 与 kzhiyuan_supplement 中两处 ~99% 相同代码的重复。
        调用方已初始化 ``mt_dedup``。返回是否新增（True 表示新增一条）。
        """
        rec = {
            'name': name, 'major_name': sp,
            'min': ms, 'min_section': mr,
            'batch': batch, 'year': yr,
            'category': norm_cat, 'province': '黑龙江',
            'source': 'eol_special',
        }
        if ms is not None:
            rec['scores'] = {yr: ms}
        if mr is not None:
            rec['ranks'] = {yr: mr}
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
        tg_key = (tg_rec.get('name', ''), str(tg_rec.get('min', '')))
        if tg_key not in dk_set:
            tg_entry.append(tg_rec)
            dk_set.add(tg_key)
            return True
        return False

    def _count_school_levels(self, builtin):
        sdb = builtin.get('school_database', {}).get('all', [])
        if not isinstance(sdb, list):
            return 0, 0
        bk = sum(1 for s in sdb if isinstance(s, dict) and s.get('level') == '本科')
        zk = sum(1 for s in sdb if isinstance(s, dict) and s.get('level') != '本科')
        return bk, zk

    def _log_coverage(self, builtin, province=DEFAULT_PROVINCE):
        bk_c, zk_c = self._count_coverage(builtin, province)
        bk_t, zk_t = self._count_school_levels(builtin)
        self._log(f'覆盖: 本科{bk_c}/{bk_t}, 专科{zk_c}/{zk_t}')
        return bk_c, zk_c, bk_t, zk_t

    def _merge_crawl_to_builtin(self, builtin, crawl_cache):
        tg = builtin.setdefault('toudang_groups', {}).setdefault('黑龙江', {})
        mt = builtin.setdefault('major_toudang', {}).setdefault('黑龙江', {})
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
                        s.add((e.get('name', ''), e.get('batch', ''), e.get('min', 0)))
                tg_dedup[(yr, c)] = s
        tg_added = 0
        for sn, recs in crawl_cache.items():
            for r in recs:
                y = str(r.get('year', ''))
                c = r.get('category', '物理类')
                if not y or r.get('min') is None:
                    continue
                ex = tg.setdefault(y, {}).setdefault(c, [])
                key = (r.get('name', ''), r.get('batch', ''), r.get('min', 0))
                dk = tg_dedup.setdefault((y, c), set())
                if key in dk:
                    if r.get('min_section'):
                        for e in ex:
                            if isinstance(e, dict) and (e.get('name', ''), e.get('batch', ''), e.get('min', 0)) == key:
                                if not e.get('min_section'):
                                    e['min_section'] = r['min_section']
                                break
                else:
                    ex.append(r)
                    dk.add(key)
                    tg_added += 1
        self._log(f'  合并到toudang_groups: +{tg_added}条')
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
                    ms = e.get('min_section')
                    if ms:
                        key = (e.get('name', ''), yr, cat)
                        if key not in tg_by_syc:
                            tg_by_syc[key] = []
                        tg_by_syc[key].append((e.get('batch', ''), e.get('min', 0), ms))
        for yr, yd in mt.items():
            if not isinstance(yd, dict):
                continue
            for cat, entries in yd.items():
                if not isinstance(entries, list):
                    continue
                for e in entries:
                    if not isinstance(e, dict):
                        continue
                    if e.get('min_section'):
                        continue
                    sn = e.get('name', '')
                    major = e.get('major_name', '')
                    if not major or not major.strip():
                        continue
                    key = (sn, yr, cat)
                    if key not in tg_by_syc:
                        continue
                    bt = e.get('batch', '')
                    mv = e.get('min', 0)
                    found = False
                    for tbt, tmv, tms in tg_by_syc[key]:
                        if bt and tbt and bt == tbt and mv == tmv:
                            e['min_section'] = tms
                            mt_updated += 1
                            found = True
                            break
                    if not found:
                        for tbt, tmv, tms in tg_by_syc[key]:
                            if mv == tmv:
                                e['min_section'] = tms
                                mt_updated += 1
                                found = True
                                break
                    if not found:
                        best = min(tg_by_syc[key], key=lambda x: x[1])
                        e['min_section'] = best[2]
                        mt_updated += 1
        self._log(f'  位次填充major_toudang: {mt_updated}条')
        return tg_added, mt_updated

    def _count_coverage(self, builtin, province=DEFAULT_PROVINCE):
        covered = set()
        for key in ['toudang_groups', 'major_toudang']:
            for yd in builtin.get(key, {}).get(province, {}).values():
                if not isinstance(yd, dict):
                    continue
                for entries in yd.values():
                    if not isinstance(entries, list):
                        continue
                    for e in entries:
                        if isinstance(e, dict) and e.get('name'):
                            covered.add(e['name'])
        sdb = builtin.get('school_database', {}).get('all', [])
        bk_c = sum(1 for s in sdb if isinstance(s, dict) and s.get('level') == '本科' and s.get('name') in covered)
        zk_c = sum(1 for s in sdb if isinstance(s, dict) and s.get('level') == '专科' and s.get('name') in covered)
        return bk_c, zk_c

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
        except Exception:
            logger.debug("Silent exception")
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
        except Exception:
            logger.debug("Silent exception")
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
            for category, cat_name in [('物理类', '物理类'), ('历史类', '历史类')]:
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
                    except Exception:
                        logger.debug("Silent exception")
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
                except Exception:
                    logger.debug("Silent exception")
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
            except Exception:
                logger.debug("Silent exception")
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
                except Exception:
                    logger.debug("Silent exception")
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
            except Exception:
                logger.debug("Silent exception")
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

    def fetch_gaokao_cn_supplement(self, years: Optional[List[int]] = None,
                                    categories: Optional[List[str]] = None) -> Dict[str, Any]:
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
            categories = ['物理类', '历史类']

        self._log('=== 从gaokao.cn获取未覆盖院校数据 ===')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        covered = self._get_covered_schools(builtin)
        sdb = builtin.get('school_database', {}).get('all', [])
        all_school_names = set(s.get('name', '') for s in sdb if isinstance(s, dict))
        uncovered = all_school_names - covered
        self._log(f'未覆盖院校: {len(uncovered)}所')

        if not uncovered:
            self._log('所有院校已覆盖!')
            return {'completed': True, 'new_items': 0, 'new_schools': 0}

        all_new_items, total_fetched = self._gaokao_cn_fetch_pages(years, categories, uncovered)

        if self._canceled:
            self._log('用户取消gaokao.cn数据获取')

        if not all_new_items:
            self._log('gaokao.cn无新数据')
            return {'new_items': 0, 'new_schools': 0, 'canceled': self._canceled}

        added, before = self._gaokao_cn_merge(builtin, uncovered, all_new_items)

        self._log(f'major_toudang: {before} -> {before + added} (+{added})')

        tg_a, mt_u = self._merge_crawl_to_builtin(builtin, {})
        self._safe_save_builtin(builtin)

        bk_c, zk_c, _, _ = self._log_coverage(builtin)

        return {
            'new_items': added,
            'new_schools': len(set(item.get('name', '') for item in all_new_items
                                    if item.get('name', '') in uncovered)),
            'total_fetched': total_fetched,
            'bk_covered': bk_c,
            'zk_covered': zk_c,
            'canceled': self._canceled,
        }

    def _gaokao_cn_fetch_pages(self, years, categories, uncovered):
        all_new_items = []
        total_fetched = 0

        for year in years:
            for category in categories:
                if self._canceled:
                    break
                self._log(f'{year}年 {category}:')
                page = 1
                combo_items = []
                while not self._canceled:
                    req = urllib.request.Request(
                        _eol_url('apidata/api/gk/score/special', year, page,
                                 _EOL_SPECIAL_PAGE_SIZE, category),
                        headers=_EOL_HEADERS)
                    try:
                        with urllib.request.urlopen(req, timeout=30, context=_ctx) as resp:
                            raw = resp.read().decode('utf-8', errors='replace')
                        result = json.loads(raw)
                    except Exception as e:
                        self._log(f'  请求失败: {str(e)[:60]}')
                        time.sleep(5)
                        continue

                    if result.get('code') == _EOL_API_RATE_LIMIT:
                        self._log('  API限速, 等待30秒...')
                        time.sleep(30)
                        continue
                    if result.get('code') != '0000':
                        self._log(f'  API错误: {result.get("code")}')
                        break

                    api_data = result.get('data')
                    if isinstance(api_data, dict):
                        items = api_data.get('item', [])
                        total = api_data.get('numFound', 0)
                    elif isinstance(api_data, list) and len(api_data) > 0:
                        items = api_data
                        total = len(api_data)
                    else:
                        if page == 1:
                            self._log('  无数据')
                        break

                    if not isinstance(items, list):
                        items = []
                    items = [i for i in items if isinstance(i, dict)]

                    new_items = [item for item in items if item.get('name', '') in uncovered]
                    combo_items.extend(new_items)
                    total_fetched += len(items)

                    if page == 1:
                        self._log(f'  总记录: {total}, 未覆盖: {len(new_items)}/{len(items)}')
                    elif page % 100 == 0:
                        self._log(f'  第{page}页, 累计未覆盖: {len(combo_items)}')

                    if len(items) < _EOL_SPECIAL_PAGE_SIZE or page * _EOL_SPECIAL_PAGE_SIZE >= total:
                        break
                    page += 1
                    time.sleep(0.5)

                all_new_items.extend(combo_items)
                self._log(f'  {year}年{category}: 未覆盖{len(combo_items)}条')
                time.sleep(1)
        return all_new_items, total_fetched

    def _gaokao_cn_merge(self, builtin, uncovered, all_new_items):
        mt = builtin.setdefault('major_toudang', {}).setdefault('黑龙江', {})
        before = sum(len(entries) for yd in mt.values() if isinstance(yd, dict)
                      for entries in yd.values() if isinstance(entries, list))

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
                        s.add((e.get('name', ''), e.get('major_name', ''), e.get('min', 0), e.get('batch', '')))
                mt_dedup[(yr, c)] = s

        added = 0
        for item in all_new_items:
            name = item.get('name', '').strip()
            if not name or name not in uncovered:
                continue
            local_type = item.get('local_type_name', '') or ''
            cat = self._normalize_category(local_type)
            yr = str(item.get('year', ''))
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
            spname = item.get('spname', '') or ''
            batch = item.get('local_batch_name', '') or ''
            rec = {'name': name, 'major_name': spname, 'min': min_score,
                   'min_section': min_section, 'batch': batch, 'year': yr,
                   'category': cat, 'source': 'gaokao.cn'}
            ex = mt.setdefault(yr, {}).setdefault(cat, [])
            key = (name, spname, min_score, batch)
            dk_set = mt_dedup.setdefault((yr, cat), set())
            if key in dk_set:
                if min_section:
                    for e in ex:
                        if isinstance(e, dict) and (e.get('name'), e.get('major_name'), e.get('min'), e.get('batch')) == key:
                            if not e.get('min_section'):
                                e['min_section'] = min_section
                            break
            else:
                ex.append(rec)
                dk_set.add(key)
                added += 1
        return added, before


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

    def _fetch_all_provinces_table(self):
        PROVINCES = {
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

        self._log('=== 全国多省份录取数据爬取 ===')
        return PROVINCES

    def _fetch_all_provinces_crawl(self, builtin, years, pinfo, pid, task_idx, total_tasks):
        total_fetched = 0
        prov_name = pinfo['name']
        cats = pinfo['cats']
        prov_added = 0

        mt_prov = builtin.setdefault('major_toudang', {}).setdefault(prov_name, {})

        for year in years:
            for cat in cats:
                if self._canceled:
                    break
                task_idx += 1
                if self._progress_callback:
                    self._progress_callback(task_idx, total_tasks,
                        f'{prov_name} {year} {cat} ({task_idx}/{total_tasks})')

                page = 1
                page_added = 0

                while not self._canceled:
                    req = urllib.request.Request(
                        _eol_url('apidata/api/gk/score/special', year, page,
                                 _EOL_SPECIAL_PAGE_SIZE, cat, province_id=pid),
                        headers=_EOL_HEADERS)
                    try:
                        with urllib.request.urlopen(req, timeout=30, context=_ctx) as resp:
                            raw = resp.read().decode('utf-8', errors='replace')
                        result = json.loads(raw)
                    except Exception as e:
                        self._log(f'  {prov_name} {year}{cat} 请求失败: {str(e)[:60]}')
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


    def run_auto_supplement(self, max_rounds: int = 0, max_per_round: int = 8) -> Dict[str, Any]:
        """自动补全未覆盖院校数据，从kzhiyuan.com爬取黑龙江省录取分数。

        Args:
            max_rounds: 最大轮次，0=持续运行直到全部探测或用户取消
            max_per_round: 每轮探测院校数量

        Returns:
            补全结果统计
        """
        self._canceled = False
        self._log('=== 开始自动数据补全 ===')
        self._log(f'每轮探测: {max_per_round}所院校')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败', 'canceled': False}

        mt = builtin.setdefault('major_toudang', {}).setdefault('黑龙江', {})
        tg = builtin.setdefault('toudang_groups', {}).setdefault('黑龙江', {})

        sdb, uncovered = self._auto_supplement_prepare(mt, tg, builtin)

        probe = self._load_probe_cache()
        crawl_cache = self._load_crawl_cache()

        if len(probe) >= len(uncovered):
            return self._auto_supplement_all_probed(builtin, crawl_cache, probe, uncovered)

        bk_count = sum(1 for x in uncovered if x[2] == '本科')
        zk_count = sum(1 for x in uncovered if x[2] == '专科')
        self._log(f'未覆盖: {len(uncovered)}所 (本科{bk_count}, 专科{zk_count}), 已探测{len(probe)}所')

        total_new_records, total_new_schools, round_num = self._auto_supplement_run_loop(
            builtin, crawl_cache, probe, sdb, uncovered, max_rounds, max_per_round)

        if not self._canceled and len(probe) >= len(uncovered):
            self._auto_supplement_chsi_gk_followup()

        has_d, no_d, no_c, bk_has, zk_has, total_rec = self._auto_supplement_stats(probe, uncovered)

        bk_c, zk_c = self._count_coverage(builtin)

        result = {
            'completed': len(probe) >= len(uncovered),
            'canceled': self._canceled,
            'rounds': round_num,
            'total_probed': len(probe),
            'total_uncovered': len(uncovered),
            'has_data': has_d,
            'has_data_bk': bk_has,
            'has_data_zk': zk_has,
            'no_data': no_d,
            'no_code': no_c,
            'remaining': len(uncovered) - len(probe),
            'total_records_crawled': total_rec,
            'new_records': total_new_records,
            'new_schools': total_new_schools,
            'bk_covered': bk_c,
            'zk_covered': zk_c,
        }

        self._log(f'=== 自动补全{"取消" if self._canceled else "完成"} ===')
        self._log(f'探测: {len(probe)}/{len(uncovered)}, 有数据: {has_d}(本{bk_has}专{zk_has}), '
                  f'无数据: {no_d}, 无code: {no_c}, 剩余: {result["remaining"]}')
        self._log(f'累计爬取: {total_rec}条, 本次新增: {total_new_records}条/{total_new_schools}所')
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
                        existing.add(i.get('name', ''))

        sdb = builtin.get('school_database', {}).get('all', [])
        uncovered = []
        queryable = {}   # 校名 → 是否带 gaokao_school_id（可按校查询）
        for s in sdb:
            if not isinstance(s, dict):
                continue
            name = s.get('name', '')
            if name and name not in existing:
                uncovered.append((name, s.get('province', ''), s.get('level', '')))
                queryable[name] = bool(s.get('gaokao_school_id'))

        priority = ['黑龙江', '吉林', '辽宁', '河北', '山东', '河南', '湖北', '湖南', '广东', '四川']
        def _sort_key(x):
            p = _norm_province_key(x[1])
            # v3.13.57 修正：原第三维写作 ``x[2] == '本科'``，False(专科) 反而排在
            # True(本科) 之前 → 自动补全每轮都先啃专科院校、把本科挤到最后。
            # 现改为「本科优先 → 优先省份 → 可按校查询(有 gaokao_school_id) → 校名」；
            # 无 ID 者（已停办/独立学院，2026 权威库查无此名）沉底，避免反复白跑。
            return (0 if x[2] == '本科' else 1,
                    0 if p in priority else 1,
                    priority.index(p) if p in priority else 99,
                    0 if queryable.get(x[0]) else 1,
                    x[0])
        uncovered.sort(key=_sort_key)
        no_id = sum(1 for x in uncovered if not queryable.get(x[0]))
        bk_n = sum(1 for x in uncovered if x[2] == '本科')
        self._log(f'未覆盖院校: {len(uncovered)}所 (本科{bk_n} + 专科{len(uncovered) - bk_n}); '
                  f'可按校查询{len(uncovered) - no_id}所, 无院校ID {no_id}所已置底')
        return sdb, uncovered

    def _auto_supplement_all_probed(self, builtin, crawl_cache, probe, uncovered):
        self._log('所有院校已探测完毕(kzhiyuan)!')
        if crawl_cache:
            tg_a, mt_u = self._merge_crawl_to_builtin(builtin, crawl_cache)
            self._safe_save_builtin(builtin)
            crawl_cache.clear()
            self._save_crawl_cache(crawl_cache)
        self._log('尝试从gaokao.chsi.com.cn补充未覆盖院校数据...')
        try:
            chsi_result = self.fetch_chsi_supplement()
            self._log(f'chsi补充: +{chsi_result.get("new_items", 0)}条, +{chsi_result.get("new_schools", 0)}所院校')
        except Exception as e:
            self._log(f'chsi补充失败: {str(e)[:60]}')
        self._log('尝试从gaokao.cn补充未覆盖院校数据...')
        try:
            gk_result = self.fetch_gaokao_cn_supplement()
            self._log(f'gaokao.cn补充: +{gk_result.get("new_items", 0)}条, +{gk_result.get("new_schools", 0)}所院校')
        except Exception as e:
            self._log(f'gaokao.cn补充失败: {str(e)[:60]}')
        return {'completed': True, 'total_probed': len(probe)}

    def _auto_supplement_run_loop(self, builtin, crawl_cache, probe, sdb, uncovered, max_rounds, max_per_round):
        total_new_records = 0
        total_new_schools = 0
        round_num = 0
        fail_count = 0
        opener = None
        session_school_count = 0

        while not self._canceled:
            if max_rounds > 0 and round_num >= max_rounds:
                self._log(f'已达到最大轮次({max_rounds})')
                break

            remaining = len(uncovered) - len(probe)
            if remaining <= 0:
                self._log('所有院校探测完毕!')
                break

            round_num += 1
            self._log(f'--- 第{round_num}轮 (剩余{remaining}所) ---')

            try:
                opener = self._new_kzy_session()
                session_school_count = 0
            except Exception as e:
                fail_count += 1
                self._log(f'会话建立失败: {str(e)[:60]}')
                if fail_count >= 3:
                    self._log('连续3次会话失败，等待5分钟...')
                    time.sleep(300)
                    fail_count = 0
                else:
                    time.sleep(90)
                continue

            round_new = 0
            round_schools = 0
            cnt = 0
            rate_limited = False

            for name, prov, level in uncovered:
                if self._canceled:
                    break
                if name in probe or cnt >= max_per_round:
                    continue
                cnt += 1

                if self._progress_callback:
                    self._progress_callback(cnt, max_per_round, f'[{level}]{name}({prov})')

                code = None
                for s in sdb:
                    if isinstance(s, dict) and s.get('name') == name and s.get('kzy_code'):
                        code = str(s['kzy_code'])
                        break

                if not code:
                    try:
                        code = self._search_kzy_code_v2(opener, name)
                    except Exception as e:
                        self._log(f'  限流/异常: {str(e)[:50]}')
                        rate_limited = True
                        break

                if not code:
                    probe[name] = {'has_data': False, 'reason': 'no_code', 'level': level, 'province': prov}
                    self._log(f'  [{level}]{name}({prov}): 无code')
                    self._save_probe_cache(probe)
                    time.sleep(2)
                    continue

                try:
                    has = self._probe_has_data_v2(opener, code)
                except Exception:
                    logger.debug("Silent exception")
                    rate_limited = True
                    break

                if not has:
                    probe[name] = {'has_data': False, 'kzy_code': code, 'level': level, 'province': prov}
                    self._log(f'  [{level}]{name}({prov}): 无黑龙江数据')
                    self._save_probe_cache(probe)
                    time.sleep(2)
                    continue

                self._log(f'  [{level}]{name}({prov}): 有数据! 爬取中...')
                try:
                    records = self._crawl_school_v2(opener, code, name)
                except Exception:
                    logger.debug("Silent exception")
                    rate_limited = True
                    break

                if records:
                    crawl_cache[name] = records
                    round_new += len(records)
                    round_schools += 1
                    total_new_records += len(records)
                    total_new_schools += 1
                    probe[name] = {'has_data': True, 'kzy_code': code, 'records': len(records), 'level': level, 'province': prov}
                    self._log(f'  -> {len(records)}条记录')
                else:
                    probe[name] = {'has_data': True, 'kzy_code': code, 'records': 0, 'level': level, 'province': prov}
                    self._log('  -> 0条记录')
                self._save_probe_cache(probe)
                self._save_crawl_cache(crawl_cache)
                time.sleep(2)

                session_school_count += 1
                if session_school_count >= 50:
                    self._log('  刷新会话...')
                    try:
                        opener = self._new_kzy_session()
                        session_school_count = 0
                    except Exception:
                        logger.debug("Silent exception")
                        rate_limited = True
                        break

            if round_new > 0:
                tg_a, mt_u = self._merge_crawl_to_builtin(builtin, crawl_cache)
                self._safe_save_builtin(builtin)
                crawl_cache.clear()
                self._save_crawl_cache(crawl_cache)
                self._log(f'本轮保存{round_new}条新增数据(toudang_groups+{tg_a}, 位次填充+{mt_u})')

            fail_count = 0 if not rate_limited else fail_count + 1
            wait = 60 if rate_limited else 30
            if fail_count >= 3:
                wait = 180
                fail_count = 0

            if not self._canceled and (max_rounds <= 0 or round_num < max_rounds):
                self._log(f'等待{wait}秒后开始下一轮...')
                for _ in range(wait):
                    if self._canceled:
                        break
                    time.sleep(1)
        return total_new_records, total_new_schools, round_num

    def _auto_supplement_chsi_gk_followup(self):
        self._log('kzhiyuan探测完毕, 尝试从gaokao.chsi.com.cn补充...')
        try:
            chsi_result = self.fetch_chsi_supplement()
            self._log(f'chsi补充: +{chsi_result.get("new_items", 0)}条, +{chsi_result.get("new_schools", 0)}所')
        except Exception as e:
            self._log(f'chsi补充失败: {str(e)[:60]}')
        self._log('尝试从gaokao.cn补充...')
        try:
            gk_result = self.fetch_gaokao_cn_supplement()
            self._log(f'gaokao.cn补充: +{gk_result.get("new_items", 0)}条, +{gk_result.get("new_schools", 0)}所')
        except Exception as e:
            self._log(f'gaokao.cn补充失败: {str(e)[:60]}')

    def _auto_supplement_stats(self, probe, uncovered):
        has_d = sum(1 for v in probe.values() if v.get('has_data'))
        no_d = sum(1 for v in probe.values() if not v.get('has_data') and v.get('reason') != 'no_code')
        no_c = sum(1 for v in probe.values() if v.get('reason') == 'no_code')
        bk_has = sum(1 for v in probe.values() if v.get('has_data') and v.get('level') == '本科')
        zk_has = sum(1 for v in probe.values() if v.get('has_data') and v.get('level') == '专科')
        total_rec = sum(v.get('records', 0) for v in probe.values() if v.get('has_data'))
        return has_d, no_d, no_c, bk_has, zk_has, total_rec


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
            self._chsi_opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(cj)
            )

            login_url = CRAWL_BASE_URLS["chsi_login"]
            req = urllib.request.Request(login_url, headers={
                'User-Agent': _USER_AGENT,
            })
            with self._chsi_opener.open(req, timeout=15, context=_ctx) as resp:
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

            opener_nr = urllib.request.build_opener(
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
                with opener_nr.open(req, timeout=15, context=_ctx) as resp:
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
            opener = urllib.request.build_opener(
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
                    with opener.open(req, timeout=15, context=_ctx) as resp:
                        raw = resp.read().decode('utf-8', errors='replace')

                    try:
                        result = json.loads(raw)
                    except Exception:
                        logger.debug("Silent exception")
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
                except Exception:
                    logger.debug("Silent exception")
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
            except Exception:
                logger.debug("Silent exception")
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
                except Exception:
                    logger.debug("Silent exception")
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
            except Exception:
                logger.debug("Silent exception")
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
        except Exception:
            logger.debug("Silent exception")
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
                if tag == 'table': self.in_table = True; self.rows = []
                if tag == 'tr': self.cr = []
                if tag == 'td' and self.in_table: self.in_td = True; self.ct = ''
                if tag == 'th' and self.in_table: self.in_th = True; self.ct = ''

            def handle_endtag(self, tag):
                if tag == 'table': self.in_table = False
                if tag == 'td' and self.in_td: self.in_td = False; self.cr.append(self.ct.strip())
                if tag == 'th' and self.in_th: self.in_th = False; self.cr.append(self.ct.strip())
                if tag == 'tr':
                    if self.cr: self.rows.append(self.cr)

            def handle_data(self, d):
                if self.in_td or self.in_th: self.ct += d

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
            from DrissionPage import ChromiumPage, ChromiumOptions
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
        total_new_mt = 0; api_calls = 0; rate_limits = 0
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
                    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
                        self._log(f'  院校级{year}{cat}第{page}页请求失败: {str(e)[:60]}')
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


    @staticmethod
    def _rebuild_toudang_groups_from_mt(mt: dict, tg: dict,
                                         tg_dedup: dict) -> int:
        """从major_toudang数据重建toudang_groups中缺失的院校投档组记录。

        对每个(院校,年份,科类)取最低分专业作为投档线。
        """
        school_year_cat_best = {}
        for year in mt:
            if not isinstance(mt[year], dict):
                continue
            for cat in mt[year]:
                if not isinstance(mt[year][cat], list):
                    continue
                for r in mt[year][cat]:
                    if not isinstance(r, dict):
                        continue
                    name = r.get('name', '')
                    if not name:
                        continue
                    key = (name, year, cat)
                    curr_min = r.get('min', 999)
                    if curr_min is None:
                        curr_min = 999
                    best_min = school_year_cat_best[key].get('min', 999) if key in school_year_cat_best else 999
                    if best_min is None:
                        best_min = 999
                    if key not in school_year_cat_best or curr_min < best_min:
                        school_year_cat_best[key] = r

        added = 0
        for (name, year, cat), best_rec in school_year_cat_best.items():
            if year not in tg:
                tg[year] = {}
            if cat not in tg[year]:
                tg[year][cat] = []

            existing = None
            for r in tg[year][cat]:
                if isinstance(r, dict) and r.get('name') == name:
                    existing = r
                    break

            if not existing:
                tg_rec = {
                    'name': name,
                    'province': best_rec.get('province', '黑龙江'),
                    'local_type_name': cat,
                    'min': best_rec.get('min'),
                    'min_section': best_rec.get('min_section'),
                    'batch': best_rec.get('batch', ''),
                }
                if best_rec.get('ranks'):
                    tg_rec['ranks'] = best_rec['ranks']
                if best_rec.get('scores'):
                    tg_rec['scores'] = best_rec['scores']
                elif best_rec.get('min'):
                    tg_rec['scores'] = {year: best_rec['min']}
                for field in ('code', 'city_name', 'nature_name', 'level'):
                    if best_rec.get(field):
                        tg_rec[field] = best_rec[field]
                if best_rec.get('f985') is not None:
                    tg_rec['f985'] = best_rec['f985']
                if best_rec.get('f211') is not None:
                    tg_rec['f211'] = best_rec['f211']

                tg[year][cat].append(tg_rec)
                tgdup_key = (name, str(tg_rec.get('min', '')))
                tg_dk = tg_dedup.setdefault((year, cat), set())
                tg_dk.add(tgdup_key)
                added += 1
            else:
                if not existing.get('min_section') and best_rec.get('min_section'):
                    existing['min_section'] = best_rec['min_section']
                if not existing.get('ranks') and best_rec.get('ranks'):
                    existing['ranks'] = best_rec['ranks']
                if not existing.get('city_name') and best_rec.get('city_name'):
                    existing['city_name'] = best_rec['city_name']
                if not existing.get('nature_name') and best_rec.get('nature_name'):
                    existing['nature_name'] = best_rec['nature_name']

        return added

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
                    except Exception:
                        logger.debug("Silent exception")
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
                        except Exception:
                            logger.debug("Silent exception")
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
            except Exception:
                logger.debug("Silent exception")
                break

            data_obj = result.get('data', {})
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
            except Exception:
                logger.debug("Silent exception")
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
            except Exception:
                logger.debug("Silent exception")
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
            except Exception:
                logger.debug("Silent exception")
                try:
                    opener = self._new_kzy_session()
                    session_count = 0
                except Exception:
                    logger.debug("Silent exception")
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
                except Exception:
                    logger.debug("Silent exception")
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
        except Exception:
            logger.debug("Silent exception")
            pass

        time.sleep(2)
        return prov_added, prov_new_schools


    def get_data_status(self) -> Dict[str, Any]:
        """获取当前数据状态报告（含全国多省份）"""
        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        all_mt = builtin.get('major_toudang', {})
        all_tg = builtin.get('toudang_groups', {})

        mt = all_mt.get('黑龙江', {})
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
                        schools.add(r.get('name', ''))
                        src = r.get('source', 'unknown')
                        source_counts[src] = source_counts.get(src, 0) + 1

        sdb = builtin.get('school_database', {}).get('all', [])
        sd_total = len(sdb) if isinstance(sdb, list) else 0
        # v3.13.57 口径统一：未覆盖判定改用 _get_covered_schools（toudang_groups + major_toudang），
        # 此前只用 major_toudang 的院校名，会虚报 10 所「未覆盖」（237 vs 244）。
        covered_names = self._get_covered_schools(builtin)
        missing_schools = [s for s in (sdb if isinstance(sdb, list) else [])
                          if isinstance(s, dict) and s.get('name', '') not in covered_names]
        bk_missing = len([s for s in missing_schools if s.get('level') == '本科'])
        zk_missing = len([s for s in missing_schools if s.get('level') != '本科'])
        # 院校 ID 齐备度（v3.13.55 已全量校正/回填至 2896 所）：有 ID 者才可按校查询
        id_covered = sum(1 for s in (sdb if isinstance(sdb, list) else [])
                         if isinstance(s, dict) and s.get('gaokao_school_id'))
        miss_queryable = sum(1 for s in missing_schools if s.get('gaokao_school_id'))
        miss_no_id = len(missing_schools) - miss_queryable

        tg = all_tg.get('黑龙江', {})
        tg_total = sum(
            len(recs) for yd in tg.values() if isinstance(yd, dict)
            for recs in yd.values() if isinstance(recs, list)
        )

        province_stats = {}
        for prov_name in sorted(set(list(all_mt.keys()) + list(all_tg.keys()))):
            prov_mt = all_mt.get(prov_name, {})
            prov_tg = all_tg.get(prov_name, {})
            prov_mt_total = sum(
                len(recs) for yd in prov_mt.values() if isinstance(yd, dict)
                for recs in yd.values() if isinstance(recs, list)
            )
            prov_tg_total = sum(
                len(recs) for yd in prov_tg.values() if isinstance(yd, dict)
                for recs in yd.values() if isinstance(recs, list)
            )
            prov_years = sorted(yd.keys() if isinstance(yd, dict) else []
                               for yd in [prov_mt] if isinstance(prov_mt, dict))
            prov_years = sorted(set(y for y in prov_mt.keys() if isinstance(prov_mt.get(y), dict)))
            prov_cats = set()
            for yd in prov_mt.values():
                if isinstance(yd, dict):
                    prov_cats.update(yd.keys())
            province_stats[prov_name] = {
                'major_toudang': prov_mt_total,
                'toudang_groups': prov_tg_total,
                'years': prov_years,
                'categories': sorted(prov_cats),
            }

        national_mt_total = sum(
            len(recs) for prov_mt in all_mt.values() if isinstance(prov_mt, dict)
            for yd in prov_mt.values() if isinstance(yd, dict)
            for recs in yd.values() if isinstance(recs, list)
        )
        national_tg_total = sum(
            len(recs) for prov_tg in all_tg.values() if isinstance(prov_tg, dict)
            for yd in prov_tg.values() if isinstance(yd, dict)
            for recs in yd.values() if isinstance(recs, list)
        )

        return {
            'version': builtin.get('version', '?'),
            'total_records': total_records,
            'total_schools': len(schools),
            'school_db_total': sd_total,
            'missing_schools': len(missing_schools),
            'bk_missing': bk_missing,
            'zk_missing': zk_missing,
            'gaokao_id_covered': id_covered,
            'gaokao_id_missing': sd_total - id_covered,
            'missing_queryable': miss_queryable,
            'missing_no_id': miss_no_id,
            'toudang_groups_records': tg_total,
            'year_cat_counts': year_cat_counts,
            'source_counts': source_counts,
            'province_count': len(province_stats),
            'national_mt_total': national_mt_total,
            'national_tg_total': national_tg_total,
            'province_stats': province_stats,
        }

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

            if '省内' in label:
                url = f'{base}?sub_id={sub_id}&admit_order_type={admit_type}'
            else:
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
                dup_key = (school_name, '院校分数线', str(min_score), batch)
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
            except Exception:
                logger.debug("Silent exception")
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
            except Exception:
                logger.debug("Silent exception")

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
            except Exception:
                logger.debug("Silent exception")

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
            except Exception:
                logger.debug("Silent exception")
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
            except Exception:
                logger.debug("Silent exception")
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
                except Exception:
                    logger.debug("Silent exception")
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
            except Exception:
                logger.debug("Silent exception")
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
            except Exception:
                logger.debug("Silent exception")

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
        return EOL_PROVINCES, PAGE_SIZE, MAX_PAGES, REQUEST_DELAY, BLOCKED_COOLDOWN, MAX_BLOCK_RETRIES, PAUSE_EVERY_PAGES, PAUSE_DURATION

    def _eol_special_crawl_all(self, builtin, EOL_PROVINCES, pending, years, PAGE_SIZE, MAX_PAGES, REQUEST_DELAY, BLOCKED_COOLDOWN, MAX_BLOCK_RETRIES, PAUSE_EVERY_PAGES, PAUSE_DURATION, progress, progress_file, completed, page_progress):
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
                    time.sleep(10 + block_retry * 10)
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
                    if code and code not in ('0000', '0'):
                        wait = 30 + block_retry * 30
                        self._log(f'  API异常 code={code} msg={msg}, 等待{wait}秒...')
                    else:
                        wait = BLOCKED_COOLDOWN + block_retry * 120
                        self._log(f'  疑似封禁, 等待{wait}秒...')
                    time.sleep(wait)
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
                            except Exception:
                                logger.debug("Silent exception")
                            break

                        items = data.get('data', {}).get('item', [])
                        total = data.get('data', {}).get('numFound', 0)
                        if not items:
                            page_progress[pp_key] = page
                            try:
                                progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
                            except Exception:
                                logger.debug("Silent exception")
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
                            except Exception:
                                logger.debug("Silent exception")

                        if len(items) < PAGE_SIZE or page * PAGE_SIZE >= total or page >= MAX_PAGES:
                            page_progress[pp_key] = page + 1
                            try:
                                progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
                            except Exception:
                                logger.debug("Silent exception")
                            break
                        page += 1
                        time.sleep(REQUEST_DELAY)

                        if page % PAUSE_EVERY_PAGES == 0:
                            self._log(f'  主动暂停{PAUSE_DURATION}秒 (已爬{page}页, +{prov_added}条)')
                            self._safe_save_builtin(builtin)
                            page_progress[pp_key] = page
                            try:
                                progress_file.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
                            except Exception:
                                logger.debug("Silent exception")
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
                except Exception:
                    logger.debug("Silent exception")
            else:
                self._log(f'  {prov_name}: 部分完成, 下次将续爬')

            time.sleep(300)
        return total_added, total_duplicates, total_pages, total_errors, province_results

    # ────────────── 2026 全国安全补全（检查点续跑 + 每省落盘）──────────────

    def _wlog(self, msg: str):
        """看门狗/2026 安全补全专用日志：仅进隔离缓冲，由 GUI 轮询回填文本框。"""
        line = f'[{datetime.now().strftime("%H:%M:%S")}] {msg}'
        try:
            self._watchdog_log_lines.append(line)
        except Exception:
            pass
        # 同时走主回调（若爬虫弹窗处于活动态）
        if self.log_callback:
            try:
                self.log_callback(line)
            except Exception:
                pass

    def _read_ckpt(self) -> set:
        try:
            if self._ckpt_path.exists():
                return {l.strip() for l in self._ckpt_path.read_text(encoding='utf-8').splitlines() if l.strip()}
        except Exception:
            pass
        return set()

    def _append_ckpt(self, name: str):
        try:
            USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
            with self._ckpt_path.open('a', encoding='utf-8') as f:
                f.write(name + '\n')
        except Exception:
            pass

    def run_2026_national_supplement_safe(self) -> Dict[str, Any]:
        """带检查点续跑的 2026 全国录取数据补全。

        特点：
        1. 每完成一省立即落盘 USER_DATA_DIR/builtin_data.json（进程中断最多丢当前省）；
        2. 已处理省份写入检查点，重启后整段跳过（不重复调 API）；
        3. 项目根已有非空 2026 数据的省份直接预跳（避免对已覆盖省空翻数百页）；
        4. 全部省份遍历完写 .crawl_2026_done，看门狗据此退出。

        返回统计字典，与 fetch_all_provinces 兼容。
        """
        self._canceled = False
        years = [2026]
        PROV = self._fetch_all_provinces_table()
        self._wlog('=== 2026 全国安全补全（检查点续跑） ===')
        self._wlog(f'目标省份: {len(PROV)}个, 年份: {years}')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        finished = self._read_ckpt()
        if finished:
            self._wlog(f'检查点已完成省份: {len(finished)}个, 将跳过')

        total_added = 0
        total_fetched = 0
        province_results: Dict[str, int] = {}
        task_idx = 0
        total_tasks = len(PROV) * len(years) * 2
        processed_count = 0  # 已处理省份计数（含跳过与爬取）

        for pid, pinfo in PROV.items():
            if self._canceled:
                break
            name = pinfo['name']
            if name in finished:
                self._wlog(f'{name} 检查点已完成, 跳过')
                processed_count += 1
                continue
            # 预跳：项目根/用户数据已有非空 2026 数据
            _mt = builtin.get('major_toudang', {}).get(name, {})
            if isinstance(_mt, dict) and _mt.get('2026'):
                _cnt = sum(len(v) for v in _mt['2026'].values() if isinstance(v, list))
                if _cnt > 0:
                    self._wlog(f'{name} 已有 2026 数据({_cnt}条), 跳过')
                    self._append_ckpt(name)
                    processed_count += 1
                    continue
            task_idx, prov_added, tf = self._fetch_all_provinces_crawl(
                builtin, years, pinfo, pid, task_idx, total_tasks)
            total_added += prov_added
            total_fetched += tf
            province_results[name] = prov_added
            self._append_ckpt(name)
            processed_count += 1
            if prov_added > 0:
                self._wlog(f'{name}: 合计+{prov_added}条 -> 落盘')
                self._safe_save_builtin(builtin)
            else:
                self._wlog(f'{name}: 无新增(已覆盖或无可补)')

        if not self._canceled and processed_count >= len(PROV):
            try:
                USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
                self._ckpt_done_path.write_text('done', encoding='utf-8')
                self._wlog('=== 2026 全国补全全部完成 ===')
            except Exception:
                pass
        elif self._canceled:
            self._wlog('=== 2026 安全补全已取消 ===')
        else:
            self._wlog('=== 2026 安全补全循环结束（待看门狗续跑） ===')

        return {
            'new_items': total_added,
            'total_fetched': total_fetched,
            'provinces': province_results,
            'canceled': self._canceled,
        }

    def start_watchdog(self, poll_sec: int = 60) -> bool:
        """启动 2026 补全看门狗：自动拉起/重拉安全补全线程，直到完成或被停止。

        Returns:
            是否成功启动（已在运行则 False）。
        """
        if self._watchdog_running:
            self._wlog('看门狗已在运行')
            return False
        self._watchdog_running = True
        self._watchdog_poll_sec = max(10, int(poll_sec))
        self._watchdog_thread = threading.Thread(target=self._watchdog_loop, daemon=True)
        self._watchdog_thread.start()
        self._wlog(f'看门狗已启动（轮询 {self._watchdog_poll_sec}s）')
        return True

    def stop_watchdog(self):
        """停止看门狗并取消正在进行的补全。"""
        self._watchdog_running = False
        self._wlog('看门狗停止中...')
        self.cancel()
        if self._watchdog_thread and self._watchdog_thread.is_alive():
            self._watchdog_thread.join(timeout=5)
        self._wlog('看门狗已停止')

    @property
    def watchdog_running(self) -> bool:
        return self._watchdog_running

    def _watchdog_loop(self):
        """看门狗主循环：保障 2026 安全补全线程在进程存活期间持续运行。"""
        import time as _time
        while self._watchdog_running:
            try:
                # 已完成则退出循环（保留标志由 stop_watchdog 控制）
                if self._ckpt_done_path.exists():
                    self._wlog('看门狗：检测到补全完成标记，退出')
                    break
                alive = self._safe_crawl_thread is not None and self._safe_crawl_thread.is_alive()
                if not alive:
                    if self._canceled:
                        self._wlog('看门狗：检测到取消请求，暂停拉起')
                        _time.sleep(self._watchdog_poll_sec)
                        continue
                    self._wlog('看门狗：补全线程未运行，重拉...')
                    self._canceled = False
                    self._safe_crawl_thread = threading.Thread(
                        target=self.run_2026_national_supplement_safe, daemon=True)
                    self._safe_crawl_thread.start()
                else:
                    self._wlog('看门狗：补全线程运行中')
            except Exception as e:
                self._wlog(f'看门狗循环异常: {type(e).__name__}: {e}')
            _time.sleep(self._watchdog_poll_sec)
        self._watchdog_running = False
        self._wlog('看门狗线程退出')

