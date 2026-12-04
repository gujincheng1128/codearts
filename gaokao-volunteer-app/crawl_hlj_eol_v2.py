"""
黑龙江录取分数/位次 联网补全脚本 (gaokao.cn / eol.cn 同源后端)

数据源: https://api.eol.cn/gkcx/api/  (gaokao.cn 高考网同源数据后端)
接口:   ?uri=apidata/api/gk/score/special&year=Y&province_id=23(黑龙江)&luqu_type=2&page=P&size=20
字段:   name(校名), spname(专业/大类), min(最低分), min_section(最低位次),
        average, max, local_batch_name(批次), year, local_type_name(科类),
        first_km(首选科目), school_id, sp_fxk, sp_sxk

策略:
  - 黑龙江为新高考省份, 按 luqu_type 查询不分流(返回完全一致), 故每年只抓一次(luqu_type=2)。
  - 科类由 local_type_name 判定(物理类/历史类/综合类)。
  - 将抓取的真实数据并入 builtin_data.json 的 major_toudang['黑龙江']。
  - 合并规则(按专业精确升级, 零数据丢失):
      * 对每个 (year, category), 建立 (校名, 专业名, 批次) -> 估算条目 索引。
      * 仅当 eol 真实条目精确匹配某条估算条目时, 就地替换为真实值(is_estimated=False)。
      * 无匹配估算的 eol 真实条目: 作为新真实条目追加(按 name+major_name+batch+min 去重)。
      * eol 未覆盖的院校/专业: 其估算条目保留(仍有参考价值)。
  - 安全阀: min 超出 [0,750] (黑龙江满分) 视为异常, 跳过该条, 不写入脏值。
  - 断点续爬: 进度写入 dist/.gaokao-volunteer/probe_cache/hlj_eol_v2_progress.json。
  - 抓取阶段只写 webfetch_data/hlj_eol_{year}.json 暂存, 合并阶段一次性写入 builtin_data.json。

用法:
  python crawl_hlj_eol_v2.py              # 抓取+合并(断点续爬)
  python crawl_hlj_eol_v2.py --crawl      # 仅抓取(写暂存)
  python crawl_hlj_eol_v2.py --merge      # 仅合并(读暂存->builtin)
  python crawl_hlj_eol_v2.py --status     # 查看进度与数据状态
  python crawl_hlj_eol_v2.py --reset      # 重置进度
  python crawl_hlj_eol_v2.py --test N     # 测试模式: 每年最多抓 N 页
"""

import sys
import os
import json
import time
import re
import random
import urllib.request
import urllib.parse
import ssl
from pathlib import Path
from datetime import datetime
from collections import defaultdict

BASE_DIR = Path(__file__).parent
BUILTIN_FILE = BASE_DIR / 'builtin_data.json'
WEBFETCH_DIR = BASE_DIR / 'webfetch_data'
PROGRESS_FILE = BASE_DIR / 'webfetch_data' / 'hlj_eol_v2_progress.json'
LOG_FILE = BASE_DIR / 'crawl_hlj_eol_v2_log.txt'

EOL_API = 'https://api.eol.cn/gkcx/api/'
REFERER = 'https://gaokao.eol.cn/'
ORIGIN = 'https://gaokao.eol.cn'
PROVINCE_ID = 23  # 黑龙江
HLJ_TOTAL = 750   # 黑龙江高考满分(安全阈值)

# 可补全年份(eol 后端实际有数据); 2020 经实测无数据, 单独通报
# 可补全年份(eol 后端实际有数据); 2020 经实测 eol 后端无数据, 保持估算。
# 2026(最新投档, 当前为 2026-08 已有当年分数)置于首位重点补全。
CRAWL_YEARS = [2026, 2025, 2024, 2023, 2022, 2021]

# 分桶策略: eol 对同一 (year,province,luqu_type) 连续查询约 4000 条(≈200页)后被服务端切断返回空,
# 表现为"墙"导致深层数据漏抓。改为按 local_batch_name 分桶, 每桶单独从 page1 起算预算, 彻底绕开。
# 大字桶(>=3800 且遇墙)再按科类二次切分, 进一步降低单桶体量。
# 候选批次取自历年实测批次并集(覆盖黑龙江新/旧高考各类批次), 缺失批次由空响应快速剔除。
BATCHES = [
    '本科批', '本科一批', '本科二批', '本科提前批', '本科提前批A段', '本科提前批B段', '本科提前批C段',
    '本科批A段', '本科批B段', '本科批C段', '本科一批A段', '本科一批B段', '本科二批A段', '本科一批I段',
    '本科一批A1段', '本科一批及预科', '本科二批及预科', '本科预科班批', '本科一批预科', '提前批',
    '提前一批本科', '提前批B段', '普通类一段', '普通类二段', '平行录取一段', '平行录取二段', '本科一段',
    '本科二段', '国家专项计划本科批', '国家专项计划批', '国家及地方专项、南疆单列、对口援疆计划本科一批次',
    '高校专项计划批次', '高校专项计划批', '高校农村专项计划', '本科批（高校专项）', '本科批A段（国家专项）',
    '本科批（特殊类型）', '特殊类型批', '特殊类型招生批', '专科批', '艺术类本科批', '体育类本科批',
    '艺术类', '体育类', '蒙授理科', '艺术理', '艺术类（物理）', '艺术类（历史）',
]
# 科类(用于大字桶二次切分, 或缺失批次兜底)
CATS = ['物理类', '历史类', '综合类', '艺术类', '体育类', '蒙授理科',
        '艺术理', '艺术类（物理）', '艺术类（历史）']
SPLIT_THRESHOLD = 3800  # 单桶达到此量级且遇墙 -> 按科类切分

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')

SIZE = 20
# 随机抖动延迟区间(秒), 降低限流触发概率
REQUEST_DELAY = (3.0, 6.0)
# 空响应时对本页的二次快速确认次数(捕捉瞬时限流造成的空页)
EMPTY_RECHECK = 1
# 连续空响应达此阈值才判定到末页(避免限流误判; eol 深层页常有瞬时空爆发)
MAX_CONSEC_EMPTY = 15
# 年份之间的停顿(秒), 让 IP 冷却, 降低被持续限流概率
INTER_YEAR_PAUSE = 30
MAX_PAGES_PER_YEAR = 4000
TEST_PAGES = 0  # >0 时测试模式

# --------------------------- 工具 ---------------------------
def log(msg):
    line = f'[{datetime.now().strftime("%H:%M:%S")}] {msg}'
    print(line, flush=True)
    try:
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass


def http_get(url, retries=3):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': UA,
                'Accept': 'application/json, text/plain, */*',
                'Referer': REFERER,
                'Origin': ORIGIN,
            })
            with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(3)
            else:
                log(f'  HTTP错误: {str(e)[:80]}')
                return None


def parse_items(d):
    """兼容三种响应信封: dict{data:{item}}, dict{data:[]}, 裸list"""
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        data = d.get('data')
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get('item', []) or []
        if isinstance(d.get('item'), list):
            return d['item']
    return []


def normalize_category(raw):
    if not raw:
        return '综合类'
    raw = str(raw).strip()
    if raw in ('物理', '物理类', '理科'):
        return '物理类'
    if raw in ('历史', '历史类', '文科'):
        return '历史类'
    if raw in ('综合', '综合类', '不限'):
        return '综合类'
    # 兜底用首选科目
    return raw


def first_km_to_cat(fk):
    try:
        fk = int(fk)
    except (TypeError, ValueError):
        return None
    if fk == 70000:
        return '物理类'
    if fk == 80000:
        return '历史类'
    if fk == 0:
        return '综合类'
    return None


def to_int(v):
    if v in ('-', '', None):
        return None
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return None


def convert_item(item):
    """把 eol item 转成应用记录(dict)。无效返回 None。"""
    name = (item.get('name') or '').strip()
    spname = item.get('spname') or item.get('sp_name') or item.get('major_name') or ''
    spname = spname.strip()
    if not name:
        return None
    min_score = to_int(item.get('min'))
    if min_score is None:
        return None
    # 安全阀: 黑龙江满分 750
    if min_score < 0 or min_score > HLJ_TOTAL:
        return None
    min_section = to_int(item.get('min_section'))
    if min_section is not None and min_section <= 0:
        min_section = None
    average = to_int(item.get('average'))
    max_score = to_int(item.get('max'))
    year = to_int(item.get('year'))
    if year is None:
        return None
    cat = normalize_category(item.get('local_type_name'))
    fk = first_km_to_cat(item.get('first_km'))
    if fk and cat == '综合类':
        cat = fk
    batch = item.get('local_batch_name') or item.get('batch') or ''
    school_id = item.get('school_id')
    proscore = to_int(item.get('proscore'))
    special_id = item.get('special_id')
    sp_scode = item.get('sp_scode')
    sp_info = (item.get('sp_info') or '').strip()
    sg_name = (item.get('sg_name') or '').strip()
    sg_info = (item.get('sg_info') or '').strip()
    rec = {
        'name': name,
        'major_name': spname,
        'min': min_score,
        'min_section': min_section,
        'batch': batch,
        'year': year,
        'category': cat,
        'province': '黑龙江',
        'source': 'eol.cn',
        'is_estimated': False,
        'rank_source': 'eol_api',
        'scores': {str(year): min_score},
    }
    if min_section is not None:
        rec['ranks'] = {str(year): min_section}
    if average is not None:
        rec['average'] = average
    if max_score is not None:
        rec['max'] = max_score
    if proscore is not None:
        rec['proscore'] = proscore
    if school_id is not None:
        rec['school_id'] = str(school_id)
    if special_id is not None:
        rec['special_id'] = str(special_id)
    if sp_scode:
        rec['sp_scode'] = str(sp_scode)
    if sp_info:
        rec['sp_info'] = sp_info
    if sg_name:
        rec['sg_name'] = sg_name
    if sg_info:
        rec['sg_info'] = sg_info
    if item.get('sp_fxk'):
        rec['sp_fxk'] = item['sp_fxk']
    if item.get('sp_sxk'):
        rec['sp_sxk'] = item['sp_sxk']
    if item.get('first_km') is not None:
        rec['first_km'] = item['first_km']
    return rec


# --------------------------- 进度 ---------------------------
def load_progress():
    if PROGRESS_FILE.exists():
        try:
            return json.loads(PROGRESS_FILE.read_text(encoding='utf-8'))
        except Exception:
            pass
    return {}


def save_progress(p):
    PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROGRESS_FILE.write_text(json.dumps(p, ensure_ascii=False), encoding='utf-8')


# --------------------------- 抓取 ---------------------------
def fetch_page(year, page, batch=None, cat=None, school_type=None):
    """抓取单页。返回 (items, ok) ; ok=False 表示网络错误(None); items 为空表示空响应。
    batch/cat/school_type 用于分桶, 降低单查询体量, 绕开 eol 的 ~4000 条/查询上限。"""
    params = {
        'uri': 'apidata/api/gk/score/special',
        'year': year,
        'province_id': PROVINCE_ID,
        'luqu_type': 2,
        'page': page,
        'size': SIZE,
    }
    if batch:
        params['local_batch_name'] = batch
    if cat:
        params['local_type_name'] = cat
    if school_type:
        params['school_type'] = school_type
    qs = urllib.parse.urlencode(params)
    url = f'{EOL_API}?{qs}'
    d = http_get(url)
    if d is None:
        return [], False
    return parse_items(d), True


def crawl_filter(year, batch=None, cat=None, school_type=None):
    """抓取某一 (批次[,科类[,院校类型]]) 桶。返回 (records, ended_by_wall)。
    - 空响应页"跳过并继续"(eol 深层页常有瞬时空爆发), 连续 MAX_CONSEC_EMPTY 才判末页。
    - 仅 page==1 空时快速判定"该桶无数据"(不再重试, 避免无意义的限流消耗)。
    - 返回 ended_by_wall 供上层判断是否需继续切分。"""
    tag = '/'.join(filter(None, [str(year), batch or '-', cat or '', school_type or '']))
    records = []
    page = 1
    empty_streak = 0
    ended_by_wall = False
    while page <= MAX_PAGES_PER_YEAR:
        items, ok = fetch_page(year, page, batch, cat, school_type)
        if not ok:
            time.sleep(random.uniform(5, 10))
            items, ok = fetch_page(year, page, batch, cat, school_type)
            if not ok:
                log(f'    {tag} p{page} 网络错误重试失败, 暂存 {len(records)} 条退出')
                break
        if not items:
            if page == 1:
                break
            empty_streak += 1
            if empty_streak >= MAX_CONSEC_EMPTY:
                ended_by_wall = True
                log(f'    {tag} 连续 {MAX_CONSEC_EMPTY} 空, 判定末页(≈{page})')
                break
            page += 1
            time.sleep(random.uniform(REQUEST_DELAY[0], REQUEST_DELAY[1]))
            continue
        empty_streak = 0
        for it in items:
            rec = convert_item(it)
            if rec:
                records.append(rec)
        if TEST_PAGES and page >= TEST_PAGES:
            break
        page += 1
        time.sleep(random.uniform(REQUEST_DELAY[0], REQUEST_DELAY[1]))
    return records, ended_by_wall


# 院校类型第三维切分候选(绕开单科类的 ~4000 条墙)
SCHOOL_TYPES = ['F', 'L', 'U']


def crawl_year(year, progress):
    """抓取单年: 三层分桶彻底绕开 eol ~4000 条/查询墙。
    第1层: 按批次; 第2层: 大字桶按科类; 第3层: 仍遇墙按院校类型(F/L/U) 再切。
    """
    key = f'crawled_{year}'
    if progress.get(key):
        log(f'  {year} 已完成抓取, 跳过')
        return True
    staged_path = WEBFETCH_DIR / f'hlj_eol_{year}.json'
    staged = []
    if staged_path.exists():
        try:
            staged = json.loads(staged_path.read_text(encoding='utf-8'))
        except Exception:
            staged = []

    bucket_log = []
    for batch in BATCHES:
        recs, ended_by_wall = crawl_filter(year, batch, None, None)
        if not recs:
            continue
        # 第2层: 大字桶且遇墙 -> 按科类切分(每科类体量更小, 不易触墙)
        if len(recs) >= SPLIT_THRESHOLD and ended_by_wall:
            log(f'  {year}/{batch} 命中阈值({len(recs)})且遇墙, 按科类二次切分 ...')
            recs = []
            for cat in CATS:
                r2, w2 = crawl_filter(year, batch, cat, None)
                if not r2:
                    continue
                # 第3层: 单科类仍遇墙(>=阈值) -> 按院校类型(F/L/U) 三次切分, 彻底绕墙
                if len(r2) >= SPLIT_THRESHOLD and w2:
                    log(f'    {year}/{batch}/{cat} 仍遇墙({len(r2)}), 按院校类型三次切分 ...')
                    r3_all = []
                    for st in SCHOOL_TYPES:
                        r3, _ = crawl_filter(year, batch, cat, st)
                        r3_all += r3
                    r2 = r3_all
                recs += r2
        staged += recs
        bucket_log.append(f'{batch}={len(recs)}')
        staged_path.write_text(json.dumps(staged, ensure_ascii=False), encoding='utf-8')
        save_progress(progress)
    log(f'  {year} 分桶结果: {", ".join(bucket_log)}')

    staged_path.write_text(json.dumps(staged, ensure_ascii=False), encoding='utf-8')
    progress[key] = True
    save_progress(progress)
    log(f'  {year} 抓取完成: 暂存 {len(staged)} 条 -> {staged_path.name}')
    return True


# --------------------------- 合并 ---------------------------
def merge_all():
    if not BUILTIN_FILE.exists():
        log('builtin_data.json 不存在')
        return
    log('加载 builtin_data.json ...')
    with open(BUILTIN_FILE, 'r', encoding='utf-8') as f:
        builtin = json.load(f)
    mt = builtin.setdefault('major_toudang', {}).setdefault('黑龙江', {})

    # 统计补全前
    before = stats_mt(mt)
    log(f'补全前: {before["total"]} 条, {before["schools"]} 所院校, 有位次 {before["with_rank"]} 条, 估算 {before["estimated"]} 条')

    # 按 (year, category) 收集暂存真实数据
    staged_by_yc = defaultdict(list)
    total_staged = 0
    for year in CRAWL_YEARS:
        sp = WEBFETCH_DIR / f'hlj_eol_{year}.json'
        if not sp.exists():
            continue
        try:
            recs = json.loads(sp.read_text(encoding='utf-8'))
        except Exception:
            continue
        for r in recs:
            staged_by_yc[(str(r['year']), r['category'])].append(r)
            total_staged += 1
    log(f'暂存真实数据: {total_staged} 条, 涉及 (年,科类) {len(staged_by_yc)} 组')

    upgraded_schools = set()
    added_total = 0
    upgraded_total = 0
    for (year, cat), staged in staged_by_yc.items():
        yd = mt.setdefault(year, {})
        existing = yd.get(cat, [])
        # 建立 (校名, 专业名, 批次) -> 估算条目 索引, 用于精确升级
        est_index = {}
        for e in existing:
            if e.get('is_estimated'):
                k = (e.get('name'), e.get('major_name'), e.get('batch'))
                est_index.setdefault(k, []).append(e)
        seen = set()
        for e in existing:
            seen.add((e.get('name'), e.get('major_name'), e.get('batch'), e.get('min')))
        added = 0
        upgraded = 0
        for r in staged:
            rk = (r['name'], r['major_name'], r['batch'])
            ests = est_index.get(rk)
            if ests:
                # 精确升级: 用真实值就地替换匹配的估算条目(零数据丢失)
                e = ests[0]
                for fld in ('min', 'min_section', 'average', 'max', 'scores',
                           'ranks', 'school_id', 'sp_fxk', 'sp_sxk', 'category',
                           'year', 'batch', 'first_km'):
                    if fld in r:
                        e[fld] = r[fld]
                e['is_estimated'] = False
                e['rank_source'] = 'eol_api'
                e['source'] = 'eol.cn'
                e['major_name'] = r['major_name']
                upgraded += 1
                upgraded_schools.add(r['name'])
                continue
            # 无匹配估算 -> 作为新真实条目追加(去重)
            key2 = (r['name'], r['major_name'], r['batch'], r['min'])
            if key2 in seen:
                continue
            seen.add(key2)
            existing.append(r)
            added += 1
        yd[cat] = existing
        added_total += added
        upgraded_total += upgraded
        log(f'  {year} {cat}: 升级估算->真实 {upgraded} 条, 新增真实 {added} 条 (现 {len(existing)} 条)')

    after = stats_mt(mt)
    log(f'补全后: {after["total"]} 条, {after["schools"]} 所院校, 有位次 {after["with_rank"]} 条, 估算 {after["estimated"]} 条')
    log(f'新增真实 {added_total} 条; 升级估算->真实 {upgraded_total} 条; 涉及院校约 {len(upgraded_schools)} 所')

    log('写回 builtin_data.json ...')
    with open(BUILTIN_FILE, 'w', encoding='utf-8') as f:
        json.dump(builtin, f, ensure_ascii=False, separators=(',', ':'))
    size = BUILTIN_FILE.stat().st_size / 1024 / 1024
    log(f'完成. 文件大小 {size:.1f} MB')

    # 输出通报数据
    report = {
        'before': before, 'after': after,
        'added_total': added_total,
        'upgraded_total': upgraded_total,
        'upgraded_schools': len(upgraded_schools),
        'file_size_mb': round(size, 1),
        'delta_by_yc': delta_by_yc(before, after),
    }
    (BASE_DIR / 'hlj_eol_v2_report.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    log('通报已写入 hlj_eol_v2_report.json')


def stats_mt(mt):
    total = 0
    schools = set()
    with_rank = 0
    estimated = 0
    by_yc = {}
    for year, yd in mt.items():
        if not isinstance(yd, dict):
            continue
        for cat, items in yd.items():
            if not isinstance(items, list):
                continue
            n = len(items)
            total += n
            by_yc[f'{year}_{cat}'] = n
            for it in items:
                if isinstance(it, dict):
                    schools.add(it.get('name', ''))
                    if it.get('min_section') not in (None, '', 0):
                        with_rank += 1
                    if it.get('is_estimated'):
                        estimated += 1
    return {'total': total, 'schools': len(schools),
            'with_rank': with_rank, 'estimated': estimated, 'by_yc': by_yc}


def delta_by_yc(before, after):
    out = {}
    keys = set(before['by_yc']) | set(after['by_yc'])
    for k in sorted(keys):
        b = before['by_yc'].get(k, 0)
        a = after['by_yc'].get(k, 0)
        if a != b:
            out[k] = {'before': b, 'after': a, 'delta': a - b}
    return out


# --------------------------- 状态 ---------------------------
def show_status():
    progress = load_progress()
    print('=== 黑龙江 eol 补全进度 ===')
    for y in CRAWL_YEARS:
        done = progress.get(f'crawled_{y}', False)
        pg = progress.get(f'page_{y}', 0)
        sp = WEBFETCH_DIR / f'hlj_eol_{y}.json'
        n = len(json.loads(sp.read_text(encoding='utf-8'))) if sp.exists() else 0
        print(f'  {y}: 抓取完成={done} 末页={pg} 暂存={n}条')
    print('  2020: eol后端无数据, 无法补全真实值(保持估算)')
    # 当前数据状态
    if BUILTIN_FILE.exists():
        with open(BUILTIN_FILE, 'r', encoding='utf-8') as f:
            builtin = json.load(f)
        mt = builtin.get('major_toudang', {}).get('黑龙江', {})
        s = stats_mt(mt)
        print(f'\n当前 major_toudang[黑龙江]: {s["total"]}条, {s["schools"]}所院校, 有位次 {s["with_rank"]}, 估算 {s["estimated"]}')
        for y in sorted(mt.keys()):
            cats = mt[y]
            line = f'  {y}: '
            parts = []
            for c, its in cats.items():
                wr = sum(1 for i in its if isinstance(i, dict) and i.get('min_section') not in (None, '', 0))
                est = sum(1 for i in its if isinstance(i, dict) and i.get('is_estimated'))
                parts.append(f'{c}={len(its)}(位次{wr},估{est})')
            print(line + ' '.join(parts))


# --------------------------- 主流程 ---------------------------
def main():
    global TEST_PAGES
    args = sys.argv[1:]
    if '--reset' in args:
        save_progress({})
        print('进度已重置')
        return
    if '--status' in args:
        show_status()
        return
    if '--test' in args:
        i = args.index('--test')
        try:
            TEST_PAGES = int(args[i + 1])
        except Exception:
            TEST_PAGES = 30
    only_merge = '--merge' in args
    only_crawl = '--crawl' in args
    years = CRAWL_YEARS
    if '--year' in args:
        i = args.index('--year')
        try:
            years = [int(args[i + 1])]
        except Exception:
            pass

    WEBFETCH_DIR.mkdir(parents=True, exist_ok=True)
    progress = load_progress()

    if not only_merge:
        for year in years:
            log(f'=== 抓取 {year} ===')
            crawl_year(year, progress)
            time.sleep(INTER_YEAR_PAUSE)

    if not only_crawl:
        log('=== 合并到 builtin_data.json ===')
        merge_all()

    show_status()


if __name__ == '__main__':
    main()
