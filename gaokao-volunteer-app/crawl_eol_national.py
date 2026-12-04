"""
EOL (gaokao.eol.cn) 全国专业分数线爬取脚本

数据来源: api.eol.cn/gkcx/api/ - 专业分数线API
覆盖: 全国31省, 2021-2025年, 物理类/历史类(理科/文科)
数据粒度: 专业级 - 每校每年每科类每批次每专业1条
字段: 院校名、专业名、最低分、平均分、最高分、最低位次、批次、科类、选科要求

用法:
  python crawl_eol_national.py              # 爬取所有省份
  python crawl_eol_national.py 23           # 只爬取黑龙江(23)
  python crawl_eol_national.py --status     # 查看当前数据状态
  python crawl_eol_national.py --reset      # 重置进度缓存
"""

import sys
import os
import json
import time
import re
import urllib.request
import urllib.parse
import ssl
from pathlib import Path
from datetime import datetime

BUILTIN_FILE = Path(__file__).parent / 'builtin_data.json'
PROGRESS_FILE = Path(__file__).parent / 'dist' / '.gaokao-volunteer' / 'probe_cache' / 'eol_national_progress.json'
LOG_FILE = Path(__file__).parent / 'crawl_eol_national_log.txt'

PROVINCE_MAP = {
    '11': '北京', '12': '天津', '13': '河北', '14': '山西', '15': '内蒙古',
    '21': '辽宁', '22': '吉林', '23': '黑龙江', '31': '上海', '32': '江苏',
    '33': '浙江', '34': '安徽', '35': '福建', '36': '江西', '37': '山东',
    '41': '河南', '42': '湖北', '43': '湖南', '44': '广东', '45': '广西',
    '46': '海南', '50': '重庆', '51': '四川', '52': '贵州', '53': '云南',
    '54': '西藏', '61': '陕西', '62': '甘肃', '63': '青海', '64': '宁夏',
    '65': '新疆',
}

EOL_API = 'https://api.eol.cn/gkcx/api/'
EOL_REFERER = 'https://gaokao.eol.cn/'
PAGE_SIZE = 20
CRAWL_YEARS = [2025, 2024, 2023, 2022, 2021]
REQUEST_DELAY = 3  # seconds between requests to avoid rate limiting
BLOCKED_COOLDOWN = 600  # seconds to wait when blocked

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'


def log(msg):
    line = f'[{datetime.now().strftime("%H:%M:%S")}] {msg}'
    print(line, flush=True)
    try:
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass


def eol_request(url, retries=3):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': UA,
                'Accept': 'application/json, text/plain, */*',
                'Referer': EOL_REFERER,
                'Origin': 'https://gaokao.eol.cn',
            })
            with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(2)
            else:
                raise


def normalize_category(raw):
    if not raw:
        return '物理类'
    raw = raw.strip()
    if raw in ('物理', '物理类', '理科', '综合', '综合类'):
        if raw in ('综合', '综合类'):
            return '综合类'
        if raw in ('理科',):
            return '物理类'
        return raw
    if raw in ('历史', '历史类', '文科'):
        return '历史类' if '历史' in raw else '文科'
    return raw


def convert_item(item, province_name):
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
    category = normalize_category(local_type)

    spname = item.get('spname') or item.get('sp_name') or item.get('major_name') or ''
    school_name = item.get('name', '')
    year = item.get('year', '')
    batch = item.get('local_batch_name', '') or item.get('zslx_name', '')

    rec = {
        'name': school_name,
        'major_name': spname,
        'min': min_score,
        'min_section': min_section,
        'average': average,
        'max': max_score,
        'batch': batch,
        'year': str(year),
        'category': category,
        'province': province_name,
        'source': 'eol.cn',
    }

    sp_fxk = item.get('sp_fxk', '')
    sp_sxk = item.get('sp_sxk', '')
    if sp_fxk:
        rec['sp_fxk'] = sp_fxk
    if sp_sxk:
        rec['sp_sxk'] = sp_sxk

    school_id = item.get('school_id', '')
    if school_id:
        rec['school_id'] = str(school_id)

    return rec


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


def crawl_province(province_id, province_name):
    builtin = load_builtin()
    progress = load_progress()
    completed = set(progress.get('completed_provinces', []))

    key = f'{province_id}'
    if key in completed:
        log(f'{province_name}({province_id}) 已完成, 跳过')
        return 0

    log(f'\n=== {province_name}({province_id}) ===')

    mt_prov = builtin.setdefault('major_toudang', {}).setdefault(province_name, {})
    tg_prov = builtin.setdefault('toudang_groups', {}).setdefault(province_name, {})

    prov_added = 0
    prov_pages = 0
    prov_errors = 0

    for year in CRAWL_YEARS:
        for luqu_type in [2, 1]:
            if prov_errors > 10:
                log(f'  错误过多, 跳过剩余')
                break

            page = 1
            year_type_added = 0

            while True:
                url = (f'{EOL_API}?uri=apidata/api/gk/score/special'
                       f'&year={year}&province_id={province_id}&luqu_type={luqu_type}'
                       f'&page={page}&size={PAGE_SIZE}')

                try:
                    data = eol_request(url)
                except Exception as e:
                    log(f'  {year} luqu_type={luqu_type} page={page}: {str(e)[:60]}')
                    prov_errors += 1
                    break

                data_obj = data.get('data', {})
                if not isinstance(data_obj, dict):
                    log(f'  API被封锁, 等待{BLOCKED_COOLDOWN}秒...')
                    time.sleep(BLOCKED_COOLDOWN)
                    try:
                        data = eol_request(url)
                        data_obj = data.get('data', {})
                    except Exception:
                        prov_errors += 1
                        break
                    if not isinstance(data_obj, dict):
                        log(f'  仍然被封, 跳过此省份')
                        prov_errors += 1
                        break
                items = data_obj.get('item', [])
                total = data_obj.get('numFound', 0)

                if not items:
                    break

                prov_pages += 1

                for item in items:
                    rec = convert_item(item, province_name)
                    if rec['min'] is None:
                        continue

                    yr = rec['year']
                    cat = rec['category']

                    mt_list = mt_prov.setdefault(yr, {}).setdefault(cat, [])
                    dup_key = (rec['name'], rec['major_name'], rec['min'], rec['batch'], 'eol.cn')
                    dk_set = set()
                    for e in mt_list:
                        if isinstance(e, dict):
                            dk_set.add((e.get('name', ''), e.get('major_name', ''),
                                       e.get('min'), e.get('batch', ''), e.get('source', '')))
                    if dup_key not in dk_set:
                        mt_list.append(rec)
                        prov_added += 1
                        year_type_added += 1
                    else:
                        for e in mt_list:
                            if isinstance(e, dict):
                                ek = (e.get('name', ''), e.get('major_name', ''),
                                      e.get('min'), e.get('batch', ''), e.get('source', ''))
                                if ek == dup_key:
                                    if rec.get('average') is not None and e.get('average') is None:
                                        e['average'] = rec['average']
                                    if rec.get('max') is not None and e.get('max') is None:
                                        e['max'] = rec['max']
                                    break

                    tg_list = tg_prov.setdefault(yr, {}).setdefault(cat, [])
                    tg_key = (rec['name'], rec['min'], 'eol.cn')
                    tg_dk = {(e.get('name', ''), e.get('min'), e.get('source', '')) for e in tg_list if isinstance(e, dict)}
                    if tg_key not in tg_dk:
                        tg_rec = {k: rec.get(k) for k in ('name', 'min', 'min_section', 'batch', 'source', 'province', 'category')}
                        tg_rec['year'] = yr
                        if rec.get('average') is not None:
                            tg_rec['average'] = rec['average']
                        tg_list.append(tg_rec)

                if len(items) < PAGE_SIZE or page * PAGE_SIZE >= total:
                    break

                page += 1
                time.sleep(REQUEST_DELAY)

            if year_type_added > 0:
                log(f'  {year} luqu_type={luqu_type}: +{year_type_added}')

            time.sleep(REQUEST_DELAY)

    if prov_added > 0:
        save_builtin(builtin)
        log(f'  {province_name}: +{prov_added}条 from {prov_pages}页')
    else:
        log(f'  {province_name}: 无新增')

    completed.add(key)
    progress['completed_provinces'] = list(completed)
    save_progress(progress)

    return prov_added


def show_status():
    builtin = load_builtin()
    mt = builtin.get('major_toudang', {})
    progress = load_progress()
    completed = set(progress.get('completed_provinces', []))

    print('=== EOL全国专业分数线数据状态 ===')
    mt_total = sum(len(recs) for p in mt.values() for y in p.values() for recs in y.values())
    eol_mt = sum(1 for p in mt.values() for y in p.values() for recs in y.values() for r in recs if isinstance(r, dict) and r.get('source') == 'eol.cn')
    has_avg = sum(1 for p in mt.values() for y in p.values() for recs in y.values() for r in recs if isinstance(r, dict) and r.get('average') is not None)
    has_major = sum(1 for p in mt.values() for y in p.values() for recs in y.values() for r in recs if isinstance(r, dict) and r.get('major_name') and r.get('major_name') not in ('', '院校分数线'))
    print(f'major_toudang: {mt_total}条, eol.cn={eol_mt}, 有平均分={has_avg}, 有专业名={has_major}')

    for pname in sorted(mt.keys()):
        eol_c = sum(1 for y in mt[pname].values() for recs in y.values() for r in recs if isinstance(r, dict) and r.get('source') == 'eol.cn')
        avg_c = sum(1 for y in mt[pname].values() for recs in y.values() for r in recs if isinstance(r, dict) and r.get('average') is not None)
        major_c = sum(1 for y in mt[pname].values() for recs in y.values() for r in recs if isinstance(r, dict) and r.get('major_name') and r.get('major_name') not in ('', '院校分数线'))
        print(f'  {pname}: eol={eol_c}, avg={avg_c}, major={major_c}')

    print(f'\n已完成省份: {sorted(completed)}')
    remaining = [PROVINCE_MAP[k] for k in PROVINCE_MAP if k not in completed]
    print(f'待爬取({len(remaining)}): {", ".join(remaining)}')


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
        pids_to_crawl = [pid for pid in target_pids if pid in PROVINCE_MAP]
    else:
        progress = load_progress()
        completed = set(progress.get('completed_provinces', []))
        pids_to_crawl = [pid for pid in PROVINCE_MAP if pid not in completed]

    print(f'待爬取省份: {len(pids_to_crawl)}')
    total_added = 0
    for pid in pids_to_crawl:
        added = crawl_province(pid, PROVINCE_MAP[pid])
        total_added += (added or 0)

    print(f'\n总计新增: {total_added}条')
    show_status()


if __name__ == '__main__':
    main()