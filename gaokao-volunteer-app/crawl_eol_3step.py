"""
EOL全国数据3步爬取脚本

Step1: 院校级API(score/school) - 补充院校级平均分/位次
Step2: 专业级API(score/special) 限制10页/科类 - 获取主要院校专业数据
Step3: 按院校逐个爬取专业分数线

反封禁策略: 2秒请求间隔, 封禁后等待10分钟自动重试
断点续爬: 进度缓存到eol_3step_progress.json

用法:
  python crawl_eol_3step.py              # 执行3步爬取
  python crawl_eol_3step.py --step1      # 只执行Step1
  python crawl_eol_3step.py --step2      # 只执行Step2
  python crawl_eol_3step.py --step3      # 只执行Step3
  python crawl_eol_3step.py --status     # 查看状态
  python crawl_eol_3step.py --reset      # 重置进度
"""

import sys
import json
import time
import re
import urllib.request
import ssl
from pathlib import Path
from datetime import datetime

BUILTIN_FILE = Path(__file__).parent / 'builtin_data.json'
PROGRESS_FILE = Path(__file__).parent / 'dist' / '.gaokao-volunteer' / 'probe_cache' / 'eol_3step_progress.json'
LOG_FILE = Path(__file__).parent / 'crawl_eol_3step_log.txt'

EOL_API = 'https://api.eol.cn/gkcx/api/'
EOL_REFERER = 'https://gaokao.eol.cn/'
PAGE_SIZE = 20
REQUEST_DELAY = 3
BLOCKED_COOLDOWN = 900
MAX_BLOCK_RETRIES = 5

PROVINCE_MAP = {
    '11': '北京', '12': '天津', '13': '河北', '14': '山西', '15': '内蒙古',
    '21': '辽宁', '22': '吉林', '23': '黑龙江', '31': '上海', '32': '江苏',
    '33': '浙江', '34': '安徽', '35': '福建', '36': '江西', '37': '山东',
    '41': '河南', '42': '湖北', '43': '湖南', '44': '广东', '45': '广西',
    '46': '海南', '50': '重庆', '51': '四川', '52': '贵州', '53': '云南',
    '54': '西藏', '61': '陕西', '62': '甘肃', '63': '青海', '64': '宁夏',
    '65': '新疆',
}

CRAWL_YEARS = [2025, 2024, 2023, 2022, 2021]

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
        if data.get('code') == '1064':
            raise Exception(f'接口已停用: {data.get("message", "")}')
        d = data.get('data', {})
        if not isinstance(d, dict):
            wait = BLOCKED_COOLDOWN + block_retry * 300
            log(f'  API被封禁(第{block_retry+1}次), 等待{wait}秒...')
            time.sleep(wait)
            continue
        return data
    raise Exception(f'API被封禁, 已重试{MAX_BLOCK_RETRIES}次')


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


def merge_record(mt_prov, tg_prov, rec):
    yr = str(rec.get('year', ''))
    cat = rec.get('category', '物理类')
    if not yr or rec.get('min') is None:
        return 0

    mt_list = mt_prov.setdefault(yr, {}).setdefault(cat, [])
    source = rec.get('source', 'eol.cn')
    dup_key = (rec.get('name', ''), rec.get('major_name', ''),
              rec.get('min'), rec.get('batch', ''), source)
    dk_set = set()
    for e in mt_list:
        if isinstance(e, dict):
            dk_set.add((e.get('name', ''), e.get('major_name', ''),
                       e.get('min'), e.get('batch', ''), e.get('source', '')))
    if dup_key not in dk_set:
        mt_list.append(rec)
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
    tg_key = (rec.get('name', ''), rec.get('min'), source)
    tg_dk = {(e.get('name', ''), e.get('min'), e.get('source', '')) for e in tg_list if isinstance(e, dict)}
    if tg_key not in tg_dk:
        tg_rec = {k: rec.get(k) for k in ('name', 'min', 'min_section', 'batch', 'source', 'province', 'category')}
        tg_rec['year'] = yr
        if rec.get('average') is not None:
            tg_rec['average'] = rec['average']
        tg_list.append(tg_rec)

    return 1


def convert_school_item(item, province_name, year, luqu_type):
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
    category = normalize_category(local_type)
    if category == '物理类' and not local_type and luqu_type == 1:
        category = '历史类'

    return {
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
        'school_id': str(item.get('school_id', '')) if item.get('school_id') else '',
    }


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


# ==================== Step 1: School-level API ====================

def step1_crawl_province(province_id, province_name):
    builtin = load_builtin()
    progress = load_progress()
    completed = set(progress.get('step1_completed', []))

    if province_id in completed:
        return 0

    log(f'Step1: {province_name}({province_id})')
    mt_prov = builtin.setdefault('major_toudang', {}).setdefault(province_name, {})
    tg_prov = builtin.setdefault('toudang_groups', {}).setdefault(province_name, {})

    prov_added = 0
    prov_pages = 0
    all_done = True

    for year in CRAWL_YEARS:
        for luqu_type in [2, 1]:
            page = 1
            while True:
                url = (f'{EOL_API}?uri=apidata/api/gk/score/school'
                       f'&year={year}&province_id={province_id}&luqu_type={luqu_type}'
                       f'&page={page}&size={PAGE_SIZE}')
                try:
                    data = eol_request_with_block_check(url)
                except Exception as e:
                    log(f'  Error: {str(e)[:80]}')
                    all_done = False
                    break

                items = data.get('data', {}).get('item', [])
                total = data.get('data', {}).get('numFound', 0)
                if not items:
                    break

                prov_pages += 1
                for item in items:
                    rec = convert_school_item(item, province_name, year, luqu_type)
                    prov_added += merge_record(mt_prov, tg_prov, rec)

                if len(items) < PAGE_SIZE or page * PAGE_SIZE >= total:
                    break
                page += 1
                time.sleep(REQUEST_DELAY)
            time.sleep(REQUEST_DELAY)

    if prov_added > 0:
        save_builtin(builtin)
    log(f'  {province_name}: Step1 +{prov_added}条 ({prov_pages}页)')

    if all_done:
        completed.add(province_id)
        progress['step1_completed'] = list(completed)
        save_progress(progress)
    else:
        log(f'  {province_name}: Step1部分完成, 下次将重试')
    return prov_added


# ==================== Step 2: Special API limited pages ====================

def step2_crawl_province(province_id, province_name, max_pages=10):
    builtin = load_builtin()
    progress = load_progress()
    completed = set(progress.get('step2_completed', []))

    if province_id in completed:
        return 0

    log(f'Step2: {province_name}({province_id}) (max {max_pages} pages/cat)')
    mt_prov = builtin.setdefault('major_toudang', {}).setdefault(province_name, {})
    tg_prov = builtin.setdefault('toudang_groups', {}).setdefault(province_name, {})

    prov_added = 0
    prov_pages = 0
    all_done = True

    for year in CRAWL_YEARS:
        for luqu_type in [2, 1]:
            for page in range(1, max_pages + 1):
                url = (f'{EOL_API}?uri=apidata/api/gk/score/special'
                       f'&year={year}&province_id={province_id}&luqu_type={luqu_type}'
                       f'&page={page}&size={PAGE_SIZE}')
                try:
                    data = eol_request_with_block_check(url)
                except Exception as e:
                    log(f'  Error: {str(e)[:80]}')
                    all_done = False
                    break

                items = data.get('data', {}).get('item', [])
                if not items:
                    break

                prov_pages += 1
                for item in items:
                    rec = convert_special_item(item, province_name)
                    prov_added += merge_record(mt_prov, tg_prov, rec)

                time.sleep(REQUEST_DELAY)
            time.sleep(REQUEST_DELAY)

    if prov_added > 0:
        save_builtin(builtin)
    log(f'  {province_name}: Step2 +{prov_added}条 ({prov_pages}页)')

    if all_done:
        completed.add(province_id)
        progress['step2_completed'] = list(completed)
        save_progress(progress)
    else:
        log(f'  {province_name}: Step2部分完成, 下次将重试')
    return prov_added


# ==================== Step 3: Per-school special scores ====================

def step3_crawl_province(province_id, province_name):
    builtin = load_builtin()
    progress = load_progress()
    completed = set(progress.get('step3_completed', []))

    if province_id in completed:
        return 0

    log(f'Step3: {province_name}({province_id})')
    mt_prov = builtin.setdefault('major_toudang', {}).setdefault(province_name, {})
    tg_prov = builtin.setdefault('toudang_groups', {}).setdefault(province_name, {})

    school_ids = set()
    for yr_data in mt_prov.values():
        if not isinstance(yr_data, dict):
            continue
        for cat_items in yr_data.values():
            if not isinstance(cat_items, list):
                continue
            for r in cat_items:
                if isinstance(r, dict) and r.get('school_id') and r.get('source') == 'eol.cn':
                    if r.get('major_name') == '院校分数线':
                        school_ids.add(r['school_id'])

    if not school_ids:
        log(f'  {province_name}: 无eol.cn院校数据, 跳过Step3')
        completed.add(province_id)
        progress['step3_completed'] = list(completed)
        save_progress(progress)
        return 0

    log(f'  {province_name}: {len(school_ids)}所学校待爬取专业分数线')

    prov_added = 0
    all_done = True
    for i, school_id in enumerate(sorted(school_ids)):
        school_name = ''
        for yr_data in mt_prov.values():
            if isinstance(yr_data, dict):
                for cat_items in yr_data.values():
                    if isinstance(cat_items, list):
                        for r in cat_items:
                            if isinstance(r, dict) and r.get('school_id') == school_id:
                                school_name = r.get('name', '')
                                break
                        if school_name:
                            break
                if school_name:
                    break

        for year in CRAWL_YEARS:
            for luqu_type in [2, 1]:
                url = (f'{EOL_API}?uri=apidata/api/gk/score/special'
                       f'&year={year}&province_id={province_id}&luqu_type={luqu_type}'
                       f'&school_id={school_id}&page=1&size={PAGE_SIZE}')
                try:
                    data = eol_request_with_block_check(url)
                except Exception:
                    all_done = False
                    continue

                items = data.get('data', {}).get('item', [])
                for item in items:
                    rec = convert_special_item(item, province_name)
                    prov_added += merge_record(mt_prov, tg_prov, rec)

                time.sleep(REQUEST_DELAY)
            time.sleep(REQUEST_DELAY)

        if (i + 1) % 10 == 0:
            log(f'  {province_name}: Step3 {i+1}/{len(school_ids)}校, +{prov_added}条')
            save_builtin(builtin)

    if prov_added > 0:
        save_builtin(builtin)
    log(f'  {province_name}: Step3完成 +{prov_added}条')

    if all_done:
        completed.add(province_id)
        progress['step3_completed'] = list(completed)
        save_progress(progress)
    else:
        log(f'  {province_name}: Step3部分完成, 下次将重试')
    return prov_added


def show_status():
    builtin = load_builtin()
    mt = builtin.get('major_toudang', {})
    progress = load_progress()

    mt_total = sum(len(recs) for p in mt.values() for y in p.values() for recs in y.values())
    eol_mt = sum(1 for p in mt.values() for y in p.values() for recs in y.values() for r in recs if isinstance(r, dict) and r.get('source') == 'eol.cn')
    has_avg = sum(1 for p in mt.values() for y in p.values() for recs in y.values() for r in recs if isinstance(r, dict) and r.get('average') is not None)
    has_major = sum(1 for p in mt.values() for y in p.values() for recs in y.values() for r in recs if isinstance(r, dict) and r.get('major_name') and r.get('major_name') not in ('', '院校分数线'))

    print(f'=== EOL 3步爬取状态 ===')
    print(f'major_toudang: {mt_total}条, eol.cn={eol_mt}, 有平均分={has_avg}, 专业分数线={has_major}')
    print(f'Step1完成: {len(progress.get("step1_completed", []))}省')
    print(f'Step2完成: {len(progress.get("step2_completed", []))}省')
    print(f'Step3完成: {len(progress.get("step3_completed", []))}省')


def main():
    if '--status' in sys.argv:
        show_status()
        return

    if '--reset' in sys.argv:
        progress = load_progress()
        progress['step1_completed'] = []
        progress['step2_completed'] = []
        progress['step3_completed'] = []
        save_progress(progress)
        print('进度已重置')
        return

    run_step1 = '--step1' in sys.argv or '--step2' not in sys.argv and '--step3' not in sys.argv
    run_step2 = '--step2' in sys.argv or '--step1' not in sys.argv and '--step3' not in sys.argv
    run_step3 = '--step3' in sys.argv or '--step1' not in sys.argv and '--step2' not in sys.argv

    progress = load_progress()

    if run_step1:
        log('========== Step 1: 院校级API (score/school) ==========')
        test_url = (f'{EOL_API}?uri=apidata/api/gk/score/school'
                    f'&year=2025&province_id=11&luqu_type=2&page=1&size=1')
        try:
            test_data = eol_request(test_url)
            if test_data.get('code') == '1064':
                log(f'  score/school接口已停用, 跳过Step1')
                progress['step1_completed'] = list(PROVINCE_MAP.keys())
                save_progress(progress)
                run_step1 = False
        except Exception:
            pass

        if run_step1:
            step1_completed = set(progress.get('step1_completed', []))
            step1_pids = [pid for pid in PROVINCE_MAP if pid not in step1_completed]
            log(f'Step1 待爬取: {len(step1_pids)}省')
            step1_total = 0
            for pid in step1_pids:
                added = step1_crawl_province(pid, PROVINCE_MAP[pid])
                step1_total += (added or 0)
                time.sleep(2)
            log(f'Step1完成: +{step1_total}条')

    if run_step2:
        log('========== Step 2: 专业级API 限制10页/科类 ==========')
        step2_completed = set(progress.get('step2_completed', []))
        step2_pids = [pid for pid in PROVINCE_MAP if pid not in step2_completed]
        log(f'Step2 待爬取: {len(step2_pids)}省')
        step2_total = 0
        for pid in step2_pids:
            added = step2_crawl_province(pid, PROVINCE_MAP[pid], max_pages=10)
            step2_total += (added or 0)
            time.sleep(2)
        log(f'Step2完成: +{step2_total}条')

    if run_step3:
        log('========== Step 3: 按院校逐个爬取专业分数线 ==========')
        step3_completed = set(progress.get('step3_completed', []))
        step3_pids = [pid for pid in PROVINCE_MAP if pid not in step3_completed]
        log(f'Step3 待爬取: {len(step3_pids)}省')
        step3_total = 0
        for pid in step3_pids:
            added = step3_crawl_province(pid, PROVINCE_MAP[pid])
            step3_total += (added or 0)
            time.sleep(2)
        log(f'Step3完成: +{step3_total}条')

    show_status()


if __name__ == '__main__':
    main()