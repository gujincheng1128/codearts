# -*- coding: utf-8 -*-
"""4000 截断分片补抓 v2（v3.13.76 → 3.13.77）。

═══ v1 的两个缺陷（已实测坐实，本版修复）═══
1. **限速被误判为网络异常**：eol 限速响应为
     {"code":"1069","message":"访问太过频繁，请稍后再试","data":"<你的IP>"}
   `data` 是**字符串**。v1 的 `d = res.get('data') or {}` 后直接 `d.get('item')`
   → `AttributeError: 'str' object has no attribute 'get'` → 落入 except 重试分支，
   每校白白重试 6 次 × 4s，且**退避逻辑从未触发**（限速计数恒 0），
   频繁重试进一步加剧限速。v2：先取 code，`data` 非 dict 一律视为无数据。
2. **截断组合判据被自身增量污染**：v1 用 `len(2026数组) == 4000` 定位目标组合。
   小样跑完后数组变成 4002~4135，再跑全量时只认出 2 个组合（河南/福建，恰为小样 +0 的）。
   v2：目标清单**固化为快照**写入 state，首次用容差 `>= 3995` 推导，之后只读快照。

═══ 策略（不变）═══
逐校请求 `score/special?school_id=X`（唯一可用绕行，已实证），
池 = (该省 2021–2025 历史院校) − (2026 已抓院校)，记录字段与去重键
`(name, major_name, min, batch)` 与主线完全一致。

═══ 速率与限速 ═══
* 基础间隔 DELAY=3.0s；每遇一次 1069，DELAY = min(DELAY × 1.5, 15)。
* 1069 走退避序列 180/300/480/780/1260s，退避后重试同一校（不计失败次数）。
* 启动自检：先探测 1 次，若 1069 则按退避序列等待至恢复再开始。
* 连续 5 次**真异常**（网络层）才放弃该校。

用法：
    python _shard_fill.py                  # 全量（断点续跑）
    python _shard_fill.py --limit 5        # 每组合只抓 5 所
    python _shard_fill.py --dry-run        # 只打计划
    python _shard_fill.py --reset-targets  # 强制重新推导目标快照
"""
import datetime
import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request

import orjson

ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
LAND = os.path.join(ROOT, '.gaokao-volunteer', 'builtin_data.json')
STATE_PATH = os.path.join(ROOT, '_shard_state.json')
BAK = os.path.join(ROOT, 'builtin_data_land_before_shard.json')
LOG_PATH = os.path.join(ROOT, '_shard_fill.log')
YEAR = '2026'
PAGE_SIZE = 20
DELAY_INIT = 5.0   # 与主线等效速率（主线 sleep(5)/页 已实测可行）；3.0 触发过 1069 长冷却
DELAY_MAX = 20.0
RATE_WAITS = [180, 300, 480, 780, 1260]
TRUNC_TOL = 3995   # 首次推导截断组合的下界（小样最多 +135，取下界）
TRUNC_MAX = 4300   # 上界：排除黑龙江/辽宁等本地源大省（6000~22000 条），它们不是 eol 截断

PIDS = {
    '北京': '11', '天津': '12', '河北': '13', '山西': '14', '内蒙古': '15',
    '辽宁': '21', '吉林': '22', '黑龙江': '23', '上海': '31', '江苏': '32',
    '浙江': '33', '安徽': '34', '福建': '35', '江西': '36', '山东': '37',
    '河南': '41', '湖北': '42', '湖南': '43', '广东': '44', '广西': '45',
    '海南': '46', '重庆': '50', '四川': '51', '贵州': '52', '云南': '53',
    '西藏': '54', '陕西': '61', '甘肃': '62', '青海': '63', '宁夏': '64',
    '新疆': '65',
}

BASE = 'https://api.eol.cn/gkcx/api/?access_token=&signsafe='
HEADERS = {
    'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                   '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'zh-CN,zh;q=0.9',
    'Referer': 'https://www.gaokao.cn/',
}
CTX = ssl.create_default_context()

_delay = DELAY_INIT
_rate_limits = 0


def log(msg):
    line = f'[{datetime.datetime.now().strftime("%H:%M:%S")}] {msg}'
    try:
        with open(LOG_PATH, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except OSError:
        pass
    print(line, flush=True)


def fetch(pid, cat, sid, page=1):
    """返回 (code, items, numFound, message)。

    ★ v2 关键：先取 code，`data` 非 dict 一律按无数据返回（限速时 data 是 IP 字符串）。
    """
    url = (BASE + f'&local_province_id={pid}'
           f'&uri=apidata/api/gk/score/special'
           f'&year={YEAR}&page={page}&size={PAGE_SIZE}'
           f'&local_type_name={urllib.parse.quote(cat)}'
           f'&school_id={urllib.parse.quote(str(sid))}')
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
        raw = r.read().decode('utf-8', 'replace')
    res = json.loads(raw)
    if not isinstance(res, dict):
        return 'NONJSON', [], None, repr(raw[:120])
    code = res.get('code')
    d = res.get('data')
    if not isinstance(d, dict):
        return code, [], None, str(res.get('message', ''))[:80]
    return code, (d.get('item') or []), d.get('numFound'), ''


def to_rec(item, prov_name, cat):
    """与主线 data_updater_eol._fetch_all_provinces_crawl 完全一致的字段构建。"""
    name = (item.get('name') or '').strip()
    if not name:
        return None
    spname = item.get('spname', '') or item.get('sp_name', '')
    ms = item.get('min')
    if ms in ('-', '', None):
        return None
    try:
        ms = int(ms)
    except (ValueError, TypeError):
        return None
    msec = item.get('min_section')
    if msec in ('-', '', None, 0):
        msec = None
    else:
        try:
            msec = int(msec)
        except (ValueError, TypeError):
            msec = None
    rec = {
        'name': name, 'major_name': spname, 'min': ms, 'min_section': msec,
        'batch': item.get('local_batch_name', '') or '',
        'year': YEAR, 'category': cat, 'source': 'gaokao.cn',
        'local_type_name': cat, 'province': prov_name,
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
    return rec


def save_land(data):
    """原子落盘 + 占用重试。

    实测坑（16:00 中断）：``os.replace`` 偶发 ``PermissionError WinError 5``——
    200MB+ 的落点文件被外部进程（杀软扫描 / 校验时启动的 GUI 进程）瞬时占用。
    当时脚本直接抛异常退出，白跑 10 分钟。改为退避重试：占用不是错误，
    只是慢；重试仍失败才抛（此时 tmp 保留，数据不丢）。
    """
    tmp = LAND + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(orjson.dumps(data, option=orjson.OPT_NON_STR_KEYS))
    last = None
    for i in range(12):
        try:
            os.replace(tmp, LAND)
            return
        except PermissionError as e:
            last = e
            if i == 0:
                print('       [提示] 落点被占用，退避重试中…', flush=True)
            time.sleep(2.0 + 2.0 * i)
    raise last


def load_state():
    if os.path.exists(STATE_PATH):
        try:
            st = json.loads(open(STATE_PATH, encoding='utf-8').read())
            if isinstance(st, dict):
                st.setdefault('done', {})
                st.setdefault('added', {})
                return st
        except Exception:
            pass
    return {'done': {}, 'added': {}}


def save_state(st):
    tmp = STATE_PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE_PATH)


def derive_targets(data):
    """按 2026 数组长度 >= TRUNC_TOL 推导截断组合（仅首次使用）。"""
    mt = data.get('major_toudang', {})
    out = []
    for prov, yd in mt.items():
        if not isinstance(yd, dict) or prov not in PIDS:
            continue
        y26 = yd.get(YEAR)
        if not isinstance(y26, dict):
            continue
        for cat, arr in y26.items():
            if isinstance(arr, list) and TRUNC_TOL <= len(arr) <= TRUNC_MAX:
                out.append({'prov': prov, 'pid': PIDS[prov], 'cat': cat,
                            'len_at_derive': len(arr)})
    out.sort(key=lambda t: t['prov'])
    return out


def build_pool(data, t):
    """池 = (该省历史年份院校) − (2026 已抓院校)；返回 (有ID列表, 无ID列表)。"""
    yd = data['major_toudang'][t['prov']]
    arr = yd[YEAR][t['cat']]
    present = {e.get('name') for e in arr if isinstance(e, dict) and e.get('name')}
    hist = set()
    for y2, yd2 in yd.items():
        if str(y2) == YEAR or not isinstance(yd2, dict):
            continue
        for a2 in yd2.values():
            if isinstance(a2, list):
                for e in a2:
                    if isinstance(e, dict) and e.get('name'):
                        hist.add(e['name'])
    pool = sorted(hist - present)
    lib = data.get('school_database', {}).get('all', [])
    lib_id = {}
    for s in lib:
        if isinstance(s, dict):
            n, i = s.get('name'), s.get('gaokao_school_id')
            if n and i:
                lib_id.setdefault(n, str(i))
    have = [n for n in pool if n in lib_id]
    miss = [n for n in pool if n not in lib_id]
    return have, miss, lib_id


def wait_rate_limit(tag):
    """限速退避（v2：正确触发，v1 从未触发过）。"""
    global _rate_limits, _delay
    _rate_limits += 1
    w = RATE_WAITS[min(_rate_limits - 1, len(RATE_WAITS) - 1)]
    _delay = min(_delay * 1.5, DELAY_MAX)
    log(f'    ⚠ 限速1069 第{_rate_limits}次 ({tag})，退避 {w}s，'
        f'DELAY 提升至 {_delay:.1f}s')
    time.sleep(w)


def selfcheck():
    """启动自检：确认 IP 已恢复（1069 则按退避序列等待）。

    上限 40 次 ≈ 最长可等 ~14h，确保长冷却解除后自动开工（无需人工重启）。
    """
    for i in range(40):
        try:
            code, items, nf, msg = fetch('52', '物理类', '31', 1)
        except Exception as e:
            log(f'  自检异常 {type(e).__name__}: {str(e)[:80]}')
            code = None
        if code == '0000':
            log(f'  自检通过（第{i+1}次探测，返回 {len(items)} 条）')
            return True
        if code == '1069':
            w = RATE_WAITS[min(i, len(RATE_WAITS) - 1)]
            log(f'  自检：IP 仍处限速冷却（code=1069），等待 {w}s')
            time.sleep(w)
        else:
            log(f'  自检：code={code} {msg}，5s 后重试')
            time.sleep(5)
    log('  自检未通过，仍继续（会在请求中持续退避）')
    return False


def main():
    global _delay
    limit = None
    if '--limit' in sys.argv:
        limit = int(sys.argv[sys.argv.index('--limit') + 1])
    dry = '--dry-run' in sys.argv
    reset = '--reset-targets' in sys.argv

    log('=' * 66)
    log(f'4000 截断分片补抓 v2 启动 (limit={limit} dry={dry} reset_targets={reset})')
    data = orjson.loads(open(LAND, 'rb').read())
    st = load_state()

    if reset or not isinstance(st.get('targets'), list) or not st['targets']:
        st['targets'] = derive_targets(data)
        save_state(st)
        log(f'★ 目标清单已推导并固化: {len(st["targets"])} 个组合')
    else:
        log(f'★ 目标清单读自固化快照: {len(st["targets"])} 个组合')

    for t in st['targets']:
        have, miss, lib_id = build_pool(data, t)
        t['pool_size'] = len(have)
        t['pool_noid'] = len(miss)
    st['delay'] = st.get('delay', _delay)
    save_state(st)

    tot = sum(t['pool_size'] for t in st['targets'])
    log(f'候选池合计 {tot} 所（有 ID）；@{(DELAY_INIT + 0.4):.1f}s/校 约 '
        f'{tot * (DELAY_INIT + 0.4) / 3600:.1f}h')
    for t in st['targets']:
        done = len(st['done'].get(f"{t['prov']}|{t['cat']}", []))
        log(f"  {t['prov']:<5}{t['cat']:<5} 池={t['pool_size']:<5}"
            f"无ID={t['pool_noid']:<4} 已完成={done}")
    if dry:
        log('dry-run，结束')
        return 0

    if not os.path.exists(BAK):
        try:
            os.link(LAND, BAK)
            log(f'落点基线已建(硬链接): {BAK}')
        except OSError:
            import shutil
            shutil.copy2(LAND, BAK)
            log(f'落点基线已建(复制): {BAK}')

    selfcheck()

    t0 = time.time()
    grand_added = 0
    grand_req = 0
    grand_fail = 0

    for t in st['targets']:
        key = f"{t['prov']}|{t['cat']}"
        have, miss, lib_id = build_pool(data, t)
        done_ids = set(st['done'].get(key, []))
        pool = [s for s in have if s not in done_ids]
        if limit is not None:
            pool = pool[:limit]
        if not pool:
            log(f'{key}: 无待抓（已完成）')
            continue

        arr = data['major_toudang'][t['prov']][YEAR][t['cat']]
        seen = {(e.get('name'), e.get('major_name'), e.get('min'), e.get('batch'))
                for e in arr if isinstance(e, dict)}
        pre_len = len(arr)
        log(f'{key}: 开始，待抓 {len(pool)} 校（现有 {pre_len} 条）')
        added_here = 0

        for i, sname in enumerate(pool, 1):
            sid = lib_id.get(sname)
            if not sid:
                continue
            page = 1
            while True:
                code = None
                items, nf, msg = [], None, ''
                net_fail = 0
                while True:
                    try:
                        code, items, nf, msg = fetch(t['pid'], t['cat'], sid, page)
                        grand_req += 1
                        break
                    except Exception as e:
                        grand_req += 1
                        net_fail += 1
                        if net_fail >= 5:
                            log(f'    {sname} 网络连续失败5次放弃: '
                                f'{type(e).__name__}: {str(e)[:60]}')
                            grand_fail += 1
                            break
                        time.sleep(4)
                if net_fail >= 5:
                    break
                if code == '1069':
                    wait_rate_limit(f'{key} {sname}')
                    continue                      # 退避后重试同一页
                if code == '0000':
                    for it in items:
                        if not isinstance(it, dict):
                            continue
                        if (it.get('name') or '').strip() in {e.get('name') for e in arr
                                                             if isinstance(e, dict)}:
                            continue
                        rec = to_rec(it, t['prov'], t['cat'])
                        if rec is None:
                            continue
                        k = (rec['name'], rec['major_name'], rec['min'], rec['batch'])
                        if k in seen:
                            continue
                        seen.add(k)
                        arr.append(rec)
                        added_here += 1
                    if not items or len(items) < PAGE_SIZE or (nf and page * PAGE_SIZE >= nf):
                        break
                    page += 1
                    time.sleep(_delay)
                    continue
                # 其它 code（无数据/参数问题）：换个校
                if code not in ('0000', None):
                    log(f'    {sname} code={code} {msg}（跳过该校）')
                break

            done_ids.add(sname)
            time.sleep(_delay)
            if i % 20 == 0 or i == len(pool):
                el = time.time() - t0
                log(f'    [{i}/{len(pool)}] {key} 本组合+{added_here} '
                    f'总+{grand_added + added_here} | {grand_req} req | '
                    f'{el/60:.1f}min | DELAY={_delay:.1f}s')
                st['done'][key] = sorted(done_ids)
                st['added'][key] = added_here
                st['delay'] = _delay
                save_land(data)
                save_state(st)

        st['done'][key] = sorted(done_ids)
        st['added'][key] = added_here
        st['delay'] = _delay
        save_land(data)
        save_state(st)
        grand_added += added_here
        log(f'{key}: 完成 +{added_here} 条 ({pre_len} -> {len(arr)})')

    log('-' * 66)
    log(f'分片补抓结束: 新增 {grand_added} 条，请求 {grand_req} 次，'
        f'网络放弃 {grand_fail} 校，耗时 {(time.time() - t0)/60:.1f} 分钟，'
        f'限速 {_rate_limits} 次，末 DELAY={_delay:.1f}s')
    log(f'落点: {LAND}  基线: {BAK}')
    log('=' * 66)
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
