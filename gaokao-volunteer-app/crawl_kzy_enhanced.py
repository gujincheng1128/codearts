"""
kzhiyuan.com 增强版全国爬取脚本

增强功能:
  1. 提取省控线(ctrl_line)和院校代码(school_code)
  2. 补全已有院校的缺失年份数据
  3. 支持断点续爬(进度缓存)
  4. 去重逻辑包含source字段，避免kzhiyuan数据被gk100去重

用法:
  python crawl_kzy_enhanced.py              # 爬取所有省份
  python crawl_kzy_enhanced.py 44           # 只爬取广东(44)
  python crawl_kzy_enhanced.py --status     # 查看当前数据状态
  python crawl_kzy_enhanced.py --reset      # 重置进度缓存
"""

import sys
import os
import json
import time
import re
import urllib.request
import urllib.parse
import http.cookiejar
import ssl
from pathlib import Path
from datetime import datetime

BUILTIN_FILE = Path(__file__).parent / 'builtin_data.json'
PROGRESS_FILE = Path(__file__).parent / 'dist' / '.gaokao-volunteer' / 'probe_cache' / 'kzy_enhanced_progress.json'
LOG_FILE = Path(__file__).parent / 'crawl_kzy_enhanced_log.txt'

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
    '61': {'name': '陕西', 'cats': ['理科', '文科']},
    '62': {'name': '甘肃', 'cats': ['理科', '文科']},
    '63': {'name': '青海', 'cats': ['理科', '文科']},
    '64': {'name': '宁夏', 'cats': ['理科', '文科']},
    '65': {'name': '新疆', 'cats': ['理科', '文科']},
}

CRAWL_YEARS = ['2025', '2024', '2023', '2022', '2021']

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
KZY_BASE = 'https://www.kzhiyuan.com'

SIMPLE_FONT_MAP = {
    'a0': '0', 'a1': '1', 'a2': '2', 'a3': '3', 'a4': '4',
    'a5': '5', 'a6': '6', 'a7': '7', 'a8': '8', 'a9': '9',
}

WENLI_MAP = {'物理类': 2, '历史类': 2, '理科': 2, '文科': 1, '综合类': 3}


def log(msg):
    line = f'[{datetime.now().strftime("%H:%M:%S")}] {msg}'
    sys.stdout.write(line + '\n')
    sys.stdout.flush()
    try:
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass


def new_session():
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(cj),
        urllib.request.HTTPSHandler(context=ctx)
    )
    req = urllib.request.Request(KZY_BASE + '/', headers={'User-Agent': UA})
    opener.open(req, timeout=10)
    return opener


def kzy_request(opener, url, timeout=15):
    req = urllib.request.Request(url, headers={
        'User-Agent': UA,
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Referer': KZY_BASE + '/',
    })
    with opener.open(req, timeout=timeout) as resp:
        return resp.read().decode('utf-8')


def get_school_list(opener, province_code, max_pages=50):
    all_schools = []
    for page in range(1, max_pages + 1):
        data = urllib.parse.urlencode({'filter_province[]': province_code}).encode('utf-8')
        url = f'{KZY_BASE}/mobile/school/get_sch_list?page={page}'
        req = urllib.request.Request(url, data=data, headers={
            'User-Agent': UA,
            'Accept': 'application/json, text/javascript, */*; q=0.01',
            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'X-Requested-With': 'XMLHttpRequest',
            'Origin': KZY_BASE,
            'Referer': f'{KZY_BASE}/mobile/school/index',
        })
        try:
            with opener.open(req, timeout=15) as resp:
                body = resp.read().decode('utf-8')
            result = json.loads(body)
        except Exception:
            break
        lists = result.get('data', {}).get('lists', [])
        if not lists:
            break
        all_schools.extend(lists)
        total = result.get('data', {}).get('total', 0)
        if len(all_schools) >= total:
            break
        time.sleep(0.3)
    return all_schools


def normalize_category(raw):
    raw = raw.strip()
    if raw in ('物理', '物理类', '理科'):
        return '物理类'
    if raw in ('历史', '历史类', '文科'):
        return '历史类'
    if raw in ('综合', '综合类', '不限'):
        return '综合类'
    return raw


def parse_schscore(html, school_name, kzy_code, year, wenli, province_name):
    try:
        decoded = re.sub(r'([a-z]\d)', lambda m: SIMPLE_FONT_MAP.get(m.group(1), m.group(1)), html)
        tbody = re.search(r'<tbody>(.*?)</tbody>', decoded, re.DOTALL)
        if not tbody or '<td' not in tbody.group(1):
            return []
    except Exception:
        return []
    results = []
    for row in re.findall(r'<tr[^>]*>.*?</tr>', tbody.group(1), re.DOTALL):
        cells = [re.sub(r'<[^>]+>', '', c).strip() for c in re.findall(r'<td[^>]*>(.*?)</td>', row, re.DOTALL)]
        if len(cells) < 4:
            continue
        try:
            school_code = ''
            ctrl_line = None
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
                if ctrl_str and ctrl_str not in ('-', '--', '', 'None'):
                    try:
                        ctrl_line = int(float(ctrl_str))
                    except (ValueError, TypeError):
                        pass
            elif len(cells) >= 6:
                mv_str = cells[1]
                ms_str = cells[2]
                bt = cells[3] if len(cells) > 3 else ''
                ct = ''
            else:
                mv_str = cells[1] if len(cells) > 1 else ''
                ms_str = cells[2] if len(cells) > 2 else ''
                bt = cells[3] if len(cells) > 3 else ''
                ct = ''
            if mv_str in ('-', '--', '', 'None'):
                continue
            mv = int(float(mv_str))
            ms = int(float(ms_str)) if ms_str not in ('-', '--', '', 'None') else None
            cat = normalize_category(ct)
            if cat == '物理类' and not ct and wenli == 1:
                cat = '历史类'
            rec = {
                'name': school_name,
                'major_name': '',
                'kzy_code': kzy_code,
                'province': province_name,
                'local_type_name': cat,
                'min': mv,
                'min_section': ms,
                'batch': bt,
                'year': str(year),
                'category': cat,
                'scores': {str(year): mv},
                'ranks': {str(year): ms} if ms else {},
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


def load_builtin():
    with open(BUILTIN_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_builtin(data):
    with open(BUILTIN_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_progress():
    if PROGRESS_FILE.exists():
        try:
            return json.loads(PROGRESS_FILE.read_text(encoding='utf-8'))
        except Exception:
            pass
    return {}


def save_progress(progress):
    PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROGRESS_FILE.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')


def get_school_missing_years(mt_prov, school_name, years):
    present_years = set()
    for yr, yd in mt_prov.items():
        if not isinstance(yd, dict):
            continue
        for cat, recs in yd.items():
            if isinstance(recs, list):
                for r in recs:
                    if isinstance(r, dict) and r.get('name') == school_name:
                        present_years.add(yr)
    return [y for y in years if y not in present_years]


def get_schools_in_province(mt_prov):
    schools = set()
    for yr, yd in mt_prov.items():
        if not isinstance(yd, dict):
            continue
        for cat, recs in yd.items():
            if isinstance(recs, list):
                for r in recs:
                    if isinstance(r, dict) and r.get('name'):
                        schools.add(r['name'])
    return schools


def crawl_school(opener, kzy_code, school_name, province_code, province_name, years, wenli_list):
    all_records = []
    for year in years:
        for wenli in wenli_list:
            url = f'{KZY_BASE}/index/school/schscore.html?kzy_code={kzy_code}&procode={province_code}&year={year}&wenli={wenli}'
            try:
                html = kzy_request(opener, url)
                records = parse_schscore(html, school_name, kzy_code, int(year), wenli, province_name)
                all_records.extend(records)
            except Exception:
                pass
            time.sleep(0.5)
    return all_records


def merge_records(mt_prov, tg_prov, records):
    added = 0
    for rec in records:
        yr = str(rec.get('year', ''))
        cat = rec.get('category', '物理类')
        if not yr or rec.get('min') is None:
            continue

        mt_list = mt_prov.setdefault(yr, {}).setdefault(cat, [])
        dup_key = (rec.get('name', ''), rec.get('major_name', ''), rec.get('min'), rec.get('batch', ''), 'kzhiyuan.com')
        dk_set = set()
        for e in mt_list:
            if isinstance(e, dict):
                dk_set.add((e.get('name', ''), e.get('major_name', ''), e.get('min'), e.get('batch', ''), e.get('source', '')))
        if dup_key not in dk_set:
            mt_list.append(rec)
            added += 1
        else:
            for e in mt_list:
                if isinstance(e, dict):
                    ek = (e.get('name', ''), e.get('major_name', ''), e.get('min'), e.get('batch', ''), e.get('source', ''))
                    if ek == dup_key:
                        if rec.get('ctrl_line') is not None and e.get('ctrl_line') is None:
                            e['ctrl_line'] = rec['ctrl_line']
                        if rec.get('school_code') and not e.get('school_code'):
                            e['school_code'] = rec['school_code']
                        break

        tg_list = tg_prov.setdefault(yr, {}).setdefault(cat, [])
        tg_key = (rec.get('name', ''), rec.get('min'), 'kzhiyuan.com')
        tg_dk = {(e.get('name', ''), e.get('min'), e.get('source', '')) for e in tg_list if isinstance(e, dict)}
        if tg_key not in tg_dk:
            tg_rec = {k: rec.get(k) for k in ('name', 'min', 'min_section', 'batch', 'source', 'province', 'category')}
            tg_rec['year'] = yr
            if rec.get('ctrl_line') is not None:
                tg_rec['ctrl_line'] = rec['ctrl_line']
            tg_list.append(tg_rec)
    return added


def show_status():
    builtin = load_builtin()
    mt = builtin.get('major_toudang', {})
    progress = load_progress()
    completed = set(progress.get('completed_provinces', []))

    print('=== KZ增强爬取数据状态 ===')
    for pname in sorted(mt.keys()):
        total = sum(len(recs) for yd in mt[pname].values() if isinstance(yd, dict)
                    for recs in yd.values() if isinstance(recs, list))
        years = sorted(mt[pname].keys())
        ctrl_count = sum(1 for yd in mt[pname].values() if isinstance(yd, dict)
                        for recs in yd.values() if isinstance(recs, list)
                        for r in recs if isinstance(r, dict) and r.get('ctrl_line') is not None)
        code_count = sum(1 for yd in mt[pname].values() if isinstance(yd, dict)
                        for recs in yd.values() if isinstance(recs, list)
                        for r in recs if isinstance(r, dict) and r.get('school_code'))
        print(f'  {pname}: {total}条, years={years}, ctrl_line={ctrl_count}, school_code={code_count}')

    print(f'\n已完成省份: {sorted(completed)}')
    remaining = [PROVINCES_KZY[k]['name'] for k in PROVINCES_KZY if k not in completed]
    print(f'待爬取({len(remaining)}): {", ".join(remaining)}')


def crawl_province(pid, pinfo):
    builtin = load_builtin()
    progress = load_progress()
    completed = set(progress.get('completed_provinces', []))

    if pid in completed:
        log(f'{pinfo["name"]}({pid}) 已完成, 跳过')
        return 0

    prov_name = pinfo['name']
    log(f'\n=== {prov_name}({pid}) ===')

    mt_prov = builtin.setdefault('major_toudang', {}).setdefault(prov_name, {})
    tg_prov = builtin.setdefault('toudang_groups', {}).setdefault(prov_name, {})

    existing_schools = get_schools_in_province(mt_prov)

    try:
        opener = new_session()
    except Exception as e:
        log(f'  session失败: {str(e)[:60]}')
        return 0

    school_list = get_school_list(opener, pid)
    log(f'  院校列表: {len(school_list)}所 (已有{len(existing_schools)}所)')

    if not school_list:
        log(f'  无院校列表')
        completed.add(pid)
        progress['completed_provinces'] = list(completed)
        save_progress(progress)
        return 0

    prov_added = 0
    prov_new = 0
    prov_updated = 0
    session_count = 0

    for school_info in school_list:
        school_name = school_info.get('title', '')
        kzy_code = str(school_info.get('kzy_code', ''))
        if not school_name or not kzy_code:
            continue

        missing_years = get_school_missing_years(mt_prov, school_name, CRAWL_YEARS)
        has_ctrl = any(r.get('ctrl_line') is not None
                      for yd in mt_prov.values() if isinstance(yd, dict)
                      for recs in yd.values() if isinstance(recs, list)
                      for r in recs if isinstance(r, dict) and r.get('name') == school_name)

        if not missing_years and has_ctrl:
            continue

        years_to_crawl = missing_years if missing_years else CRAWL_YEARS
        wenli_list = [2, 1]

        try:
            records = crawl_school(opener, kzy_code, school_name, pid, prov_name, years_to_crawl, wenli_list)
        except Exception:
            try:
                opener = new_session()
                session_count = 0
            except Exception:
                break
            continue

        if records:
            added = merge_records(mt_prov, tg_prov, records)
            prov_added += added
            if school_name not in existing_schools:
                prov_new += 1
                existing_schools.add(school_name)
            elif added > 0:
                prov_updated += 1

        session_count += 1
        if session_count >= 50:
            try:
                opener = new_session()
                session_count = 0
            except Exception:
                break

        time.sleep(0.5)

    if prov_added > 0:
        save_builtin(builtin)
        log(f'  {prov_name}: +{prov_added}条 (新{prov_new}校, 补{prov_updated}校)')
    else:
        log(f'  {prov_name}: 无新增')

    completed.add(pid)
    progress['completed_provinces'] = list(completed)
    save_progress(progress)

    return prov_added


def main():
    if '--status' in sys.argv:
        show_status()
        return

    if '--reset' in sys.argv:
        progress = load_progress()
        progress['completed_provinces'] = []
        save_progress(progress)
        print('进度已重置')
        return

    target_pids = [a for a in sys.argv[1:] if not a.startswith('-')]

    if target_pids:
        pids_to_crawl = [pid for pid in target_pids if pid in PROVINCES_KZY]
    else:
        progress = load_progress()
        completed = set(progress.get('completed_provinces', []))
        pids_to_crawl = [pid for pid in PROVINCES_KZY if pid not in completed]

    print(f'待爬取省份: {len(pids_to_crawl)}')
    total_added = 0
    for pid in pids_to_crawl:
        added = crawl_province(pid, PROVINCES_KZY[pid])
        total_added += (added or 0)

    print(f'\n总计新增: {total_added}条')
    show_status()


if __name__ == '__main__':
    main()