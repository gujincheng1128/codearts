"""
EOL全国专业分数线爬取脚本 (score/special API)

策略: 爬取2024+2025年全国31省专业分数线数据
- 包含: 最低分, 平均分, 最高分, 选科要求, school_id
- score/school接口已停用(code 1064), 仅使用score/special
- 每页10条, 5秒间隔, 每120页主动暂停3分钟, 封禁后等待30分钟自动重试(最多5次)
- 断点续爬: 进度缓存到eol_progress.json

用法:
  python crawl_eol_special.py              # 执行爬取
  python crawl_eol_special.py --status     # 查看状态
  python crawl_eol_special.py --reset      # 重置进度
"""

import sys
import json
import time
import urllib.request
import ssl
from pathlib import Path
from datetime import datetime

BUILTIN_FILE = Path(__file__).parent / 'builtin_data.json'
PROGRESS_FILE = Path(__file__).parent / 'dist' / '.gaokao-volunteer' / 'probe_cache' / 'eol_progress.json'
LOG_FILE = Path(__file__).parent / 'crawl_eol_special_log.txt'

EOL_API = 'https://api.eol.cn/gkcx/api/'
EOL_REFERER = 'https://gaokao.eol.cn/'
PAGE_SIZE = 10
MAX_PAGES = 400
REQUEST_DELAY = 5
BLOCKED_COOLDOWN = 600
MAX_BLOCK_RETRIES = 5
PAUSE_EVERY_PAGES = 120
PAUSE_DURATION = 180

PROVINCE_MAP = {
    '11': '北京', '12': '天津', '13': '河北', '14': '山西', '15': '内蒙古',
    '21': '辽宁', '22': '吉林', '23': '黑龙江', '31': '上海', '32': '江苏',
    '33': '浙江', '34': '安徽', '35': '福建', '36': '江西', '37': '山东',
    '41': '河南', '42': '湖北', '43': '湖南', '44': '广东', '45': '广西',
    '46': '海南', '50': '重庆', '51': '四川', '52': '贵州', '53': '云南',
    '54': '西藏', '61': '陕西', '62': '甘肃', '63': '青海', '64': '宁夏',
    '65': '新疆',
}

CRAWL_YEARS = [2025, 2024]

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
                'User-Agent': UA, 'Accept': 'application/json, text/plain, */*',
                'Referer': EOL_REFERER, 'Origin': 'https://gaokao.eol.cn',
            })
            with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(3)
            else:
                raise


def eol_request_with_block_check(url):
    for block_retry in range(MAX_BLOCK_RETRIES):
        data = eol_request(url)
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
            log(f'  API异常(第{block_retry+1}次) code={code} msg={msg} data_type={type(d).__name__}')
            if code and code not in ('0000', '0'):
                wait = 30 + block_retry * 30
                log(f'    疑似临时错误, 等待{wait}秒...')
            else:
                wait = BLOCKED_COOLDOWN + block_retry * 120
                log(f'    疑似封禁, 等待{wait}秒...')
            time.sleep(wait)
            continue
        return data
    raise Exception(f'API异常, 已重试{MAX_BLOCK_RETRIES}次')


def normalize_category(raw):
    if not raw:
        return '物理类'
    raw = raw.strip()
    if raw in ('综合', '综合类'):
        return '综合类'
    if raw in ('理科',):
        return '物理类'
    if raw in ('文科',):
        return '历史类'
    return raw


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


def build_dedup_set(mt_list):
    dk = set()
    for e in mt_list:
        if isinstance(e, dict):
            dk.add((e.get('name', ''), e.get('major_name', ''),
                   e.get('min'), e.get('batch', ''), e.get('source', '')))
    return dk


def build_tg_dedup_set(tg_list):
    dk = set()
    for e in tg_list:
        if isinstance(e, dict):
            dk.add((e.get('name', ''), e.get('min'), e.get('source', '')))
    return dk


def merge_record(mt_prov, tg_prov, rec, mt_dk_cache, tg_dk_cache):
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
        mt_dk_cache[cache_key_mt] = build_dedup_set(mt_list)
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
                    for field in ['average', 'max', 'ctrl_line', 'school_code', 'sp_fxk', 'sp_sxk', 'school_id']:
                        if rec.get(field) is not None and e.get(field) is None:
                            e[field] = rec[field]
                    break
        return 0

    tg_list = tg_prov.setdefault(yr, {}).setdefault(cat, [])
    cache_key_tg = (yr, cat)
    if cache_key_tg not in tg_dk_cache:
        tg_dk_cache[cache_key_tg] = build_tg_dedup_set(tg_list)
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


def convert_special_item(item, province_name):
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


def crawl_province(province_id, province_name):
    builtin = load_builtin()
    progress = load_progress()
    completed = set(progress.get('completed', []))
    page_progress = progress.setdefault('page_progress', {})

    if province_id in completed:
        return 0

    log(f'{province_name}({province_id})')
    mt_prov = builtin.setdefault('major_toudang', {}).setdefault(province_name, {})
    tg_prov = builtin.setdefault('toudang_groups', {}).setdefault(province_name, {})

    prov_added = 0
    prov_pages = 0
    prov_duplicates = 0
    all_done = True
    mt_dk_cache = {}
    tg_dk_cache = {}

    for year in CRAWL_YEARS:
        for luqu_type in [2, 1]:
            pp_key = f'{province_id}_{year}_{luqu_type}'
            start_page = page_progress.get(pp_key, 1)
            page = start_page

            if start_page > 1:
                log(f'  续爬 {province_name} y={year} lt={luqu_type} from page={start_page}')

            while True:
                url = (f'{EOL_API}?uri=apidata/api/gk/score/special'
                       f'&year={year}&province_id={province_id}&luqu_type={luqu_type}'
                       f'&page={page}&size={PAGE_SIZE}')
                try:
                    data = eol_request_with_block_check(url)
                except Exception as e:
                    log(f'  Error: {str(e)[:80]}')
                    all_done = False
                    page_progress[pp_key] = page
                    save_progress(progress)
                    break

                items = data.get('data', {}).get('item', [])
                total = data.get('data', {}).get('numFound', 0)
                if not items:
                    page_progress[pp_key] = page
                    save_progress(progress)
                    break

                prov_pages += 1
                for item in items:
                    rec = convert_special_item(item, province_name)
                    added = merge_record(mt_prov, tg_prov, rec, mt_dk_cache, tg_dk_cache)
                    if added:
                        prov_added += 1
                    else:
                        prov_duplicates += 1

                if page % 40 == 0:
                    log(f'  {province_name} y={year} lt={luqu_type} page={page}/{(total+19)//20} +{prov_added}')
                    save_builtin(builtin)
                    page_progress[pp_key] = page
                    save_progress(progress)

                if len(items) < PAGE_SIZE or page * PAGE_SIZE >= total or page >= MAX_PAGES:
                    page_progress[pp_key] = page + 1
                    save_progress(progress)
                    break
                page += 1
                time.sleep(REQUEST_DELAY)
                if page % PAUSE_EVERY_PAGES == 0:
                    log(f'  主动暂停{PAUSE_DURATION}秒 (已爬{page}页, +{prov_added}条)')
                    save_builtin(builtin)
                    page_progress[pp_key] = page
                    save_progress(progress)
                    time.sleep(PAUSE_DURATION)
            time.sleep(REQUEST_DELAY)

    if prov_added > 0 or prov_pages > 0:
        save_builtin(builtin)
    log(f'  {province_name}: +{prov_added}条 dup={prov_duplicates} ({prov_pages}页)')

    if all_done:
        completed.add(province_id)
        progress['completed'] = list(completed)
        save_progress(progress)
    else:
        log(f'  {province_name}: 部分完成, 下次将续爬')
    return prov_added


def show_status():
    builtin = load_builtin()
    mt = builtin.get('major_toudang', {})
    progress = load_progress()

    mt_total = sum(len(recs) for p in mt.values() for y in p.values() for recs in y.values())
    eol_mt = sum(1 for p in mt.values() for y in p.values() for recs in y.values() for r in recs if isinstance(r, dict) and r.get('source') == 'eol.cn')
    has_avg = sum(1 for p in mt.values() for y in p.values() for recs in y.values() for r in recs if isinstance(r, dict) and r.get('average') is not None)
    has_max = sum(1 for p in mt.values() for y in p.values() for recs in y.values() for r in recs if isinstance(r, dict) and r.get('max') is not None)
    has_major = sum(1 for p in mt.values() for y in p.values() for recs in y.values() for r in recs if isinstance(r, dict) and r.get('major_name') and r.get('major_name') not in ('', '院校分数线'))

    print(f'=== EOL专业分数线爬取状态 ===')
    print(f'major_toudang: {mt_total}条, eol.cn={eol_mt}, 有平均分={has_avg}, 有最高分={has_max}, 专业分数线={has_major}')
    print(f'已完成: {len(progress.get("completed", []))}/31省')
    print(f'待完成: {[PROVINCE_MAP[pid] for pid in PROVINCE_MAP if pid not in set(progress.get("completed", []))]}')


def main():
    if '--status' in sys.argv:
        show_status()
        return

    if '--reset' in sys.argv:
        progress = load_progress()
        progress['completed'] = []
        save_progress(progress)
        print('进度已重置')
        return

    progress = load_progress()
    completed = set(progress.get('completed', []))
    pending = [pid for pid in PROVINCE_MAP if pid not in completed]

    log(f'========== EOL专业分数线爬取 (2024+2025) ==========')
    log(f'待爬取: {len(pending)}省')

    total_added = 0
    for pid in pending:
        added = crawl_province(pid, PROVINCE_MAP[pid])
        total_added += (added or 0)
        time.sleep(300)

    log(f'========== 爬取完成: +{total_added}条 ==========')
    show_status()


if __name__ == '__main__':
    main()