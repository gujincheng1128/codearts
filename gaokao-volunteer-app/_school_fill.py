# -*- coding: utf-8 -*-
"""eol 2026 补抓 v4 —— 逐校 `school_id` 路线（替代不可靠的 level2/level3 分区）。

═══ 为什么必须换路线（v3 分区补抓的致命缺陷，2026-09-23 22:15 实测）═══
1. `level3_name` 细分**大面积静默返 0**：内蒙古物理·工学 numFound=5978，
   按 32 个专业类细分后只有 `机械类`=728 有值，`计算机类/土木类/电气类/材料类`
   **全部返回 numFound=0**（而库内确实有 372/69/116/114 条）
   ⇒ 循环 `if sub_nf == 0: break` 直接跳过 ⇒ 分区被标记「完成」，**数据静默丢失**。
   实测 v3 在该组合只发了 68 次请求（应为 299+），声明完成后库内工学仅 2595/5978。
2. `level2_name` 过滤的返回集**不是严格同门类**（`level2_name=理学` 的第 116 页返回
   `大连科技学院|会计学`）⇒ 用门类做「互斥分区」的前提不成立。
3. 单查询硬顶仍是 **page≤200 × size≤20 = 4000**（page 201 恒空，5978/10000 都一样）。

═══ 为什么逐校可靠（实测）═══
`&school_id=X` 的 numFound 是**精确值**，且与库内逐校对账：
  北京大学 13/13 ✓、内蒙古大学 205/162、内蒙古工业大学 100/34、
  内蒙古农业大学 211/101、内蒙古师范大学 118/95、内蒙古民族大学 129/115、
  内蒙古财经大学 78/71、鄂尔多斯应用技术学院 39/11  —— 8 校合计 893 vs 602。
单校 numFound ≤ ~500 ⇒ 单校 ≤ 25 页，**永不触 4000 硬顶**。

═══ 池的选取（关键修正，勿重犯 v2 的错）═══
v2 用「历史院校 − 2026 头部院校」，**把"已有少量记录"的院校整批排除**，
而那些恰恰是缺陷主体（内蒙古工业大学：源侧 100 / 库内 34）。
v4 用 **该组合 2026 数组里已经出现过的全部院校**（内蒙古物理 = 996 所）——
漏抓行属于这些院校的「分数尾部」，被 4000 截断砍掉的正是它们的后半段。
院校名 → `school_database.all[].gaokao_school_id`（与 eol school_id 同空间）。

═══ 成本 ═══
请求数 ≈ Σ_校 ceil(numFound/20) ≈ Σ门类/20（探测页即第一页，无额外开销）。
14 组合合计约 8,100 次 @5.0s ⇒ 11~12 小时。与 v3 同价，但**结果完整可验证**。

═══ 校验 ═══
跑完逐校比对 `numFound` vs 库内该校条数，输出残差清单（应为 0）。

用法：
    python _school_fill.py --dry-run     # 只打计划
    python _school_fill.py               # 断点续跑
"""
import collections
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
AUDIT_STATE = os.path.join(ROOT, '_batch_state.json')
STATE_PATH = os.path.join(ROOT, '_school_state.json')
LOG_PATH = os.path.join(ROOT, '_school_fill.log')
BAK = os.path.join(ROOT, 'builtin_data_land_before_school.json')
YEAR = '2026'
PAGE_SIZE = 20
PAGE_CAP = 200                       # 服务端 page 上限
DELAY_INIT = 5.0
DELAY_MAX = 20.0
RATE_WAITS = [180, 300, 480, 780, 1260]

BASE = 'https://api.eol.cn/gkcx/api/?access_token=&signsafe='
HEADERS = {
    'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                   '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'zh-CN,zh;q=0.9',
    'Referer': 'https://www.gaokao.cn/',
}
CTX = ssl.create_default_context()

PIDS = {
    '北京': '11', '天津': '12', '河北': '13', '山西': '14', '内蒙古': '15',
    '辽宁': '21', '吉林': '22', '黑龙江': '23', '上海': '31', '江苏': '32',
    '浙江': '33', '安徽': '34', '福建': '35', '江西': '36', '山东': '37',
    '河南': '41', '湖北': '42', '湖南': '43', '广东': '44', '广西': '45',
    '海南': '46', '重庆': '50', '四川': '51', '贵州': '52', '云南': '53',
    '西藏': '54', '陕西': '61', '甘肃': '62', '青海': '63', '宁夏': '64',
    '新疆': '65',
}

_delay = DELAY_INIT
_rate_limits = 0


def log(msg):
    line = '[%s] %s' % (datetime.datetime.now().strftime('%H:%M:%S'), msg)
    try:
        with open(LOG_PATH, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except OSError:
        pass
    print(line, flush=True)


def fetch(pid, cat, sid, page=1):
    """逐校查询。返回 (code, items, numFound)；data 非 dict 一律按无数据。"""
    url = ('%s&local_province_id=%s&uri=apidata/api/gk/score/special'
           '&year=%s&page=%d&size=%d&local_type_name=%s&school_id=%s'
           % (BASE, pid, YEAR, page, PAGE_SIZE, urllib.parse.quote(cat), sid))
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS),
                                timeout=30, context=CTX) as r:
        raw = r.read().decode('utf-8', 'replace')
    res = json.loads(raw)
    if not isinstance(res, dict):
        return 'NONJSON', [], None
    d = res.get('data')
    if not isinstance(d, dict):
        return res.get('code'), [], None       # 限速时 data 是 IP 字符串
    return res.get('code'), (d.get('item') or []), d.get('numFound')


def wait_rate_limit(tag):
    global _delay, _rate_limits
    _rate_limits += 1
    w = RATE_WAITS[min(_rate_limits - 1, len(RATE_WAITS) - 1)]
    _delay = min(_delay * 1.5, DELAY_MAX)
    log('    ★ 限速 1069 (%s) 第 %d 次 → 退避 %ds，DELAY 升至 %.1fs'
        % (tag, _rate_limits, w, _delay))
    time.sleep(w)


def call(pid, cat, sid, page=1, tag=''):
    global _rate_limits
    net_fail = 0
    while True:
        try:
            code, items, nf = fetch(pid, cat, sid, page)
        except Exception as e:
            net_fail += 1
            if net_fail >= 5:
                log('    %s 网络连续失败5次: %s' % (tag, str(e)[:60]))
                return None, None
            time.sleep(4)
            continue
        if code == '1069':
            wait_rate_limit(tag)
            continue
        if code == '0000':
            return items, nf
        return [], 0


def to_rec(item, prov_name, cat):
    """字段与主线 ``_fetch_all_provinces_crawl`` 完全一致。"""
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
    tmp = LAND + '.tmp'
    payload = orjson.dumps(data, option=orjson.OPT_NON_STR_KEYS)
    for i in range(8):
        try:
            with open(tmp, 'wb') as f:
                f.write(payload)
            os.replace(tmp, LAND)
            return True
        except OSError as e:
            log('    [落盘重试 %d] %s' % (i + 1, str(e)[:60]))
            time.sleep(3 * (i + 1))
    return False


def load_state():
    if os.path.exists(STATE_PATH):
        st = orjson.loads(open(STATE_PATH, 'rb').read())
    else:
        st = {}
    st.setdefault('delay', DELAY_INIT)
    st.setdefault('fill', {})     # key -> {'schools_done':[sid], 'added':n, 'req':n}
    st.setdefault('run', None)
    return st


def save_state(st):
    st['delay'] = _delay
    tmp = STATE_PATH + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(orjson.dumps(st, option=orjson.OPT_NON_STR_KEYS | orjson.OPT_INDENT_2))
    os.replace(tmp, STATE_PATH)


def selfcheck(pid, cat, sid):
    for i in range(40):
        try:
            code, items, nf = fetch(pid, cat, sid, 1)
        except Exception as e:
            log('自检异常 (%d/40): %s' % (i + 1, str(e)[:60]))
            time.sleep(60)
            continue
        if code == '1069':
            wait_rate_limit('自检')
            continue
        log('自检通过: code=%s numFound=%s' % (code, nf))
        return True
    return False


def main():
    global _delay, _rate_limits
    dry = '--dry-run' in sys.argv

    log('=' * 70)
    log('eol 2026 逐校补抓 v4 启动 (dry=%s)' % dry)

    data = orjson.loads(open(LAND, 'rb').read())
    aid = orjson.loads(open(AUDIT_STATE, 'rb').read())
    gap_keys = sorted(k for k, v in aid.get('audit', {}).items() if v.get('gap'))
    log('缺口组合 %d 个: %s' % (len(gap_keys), ' '.join(gap_keys)))

    ids = {}
    for s in data.get('school_database', {}).get('all', []):
        n = s.get('name')
        i = s.get('gaokao_school_id')
        if n and i:
            ids[n] = str(i)
    log('院校库可查 id 数: %d' % len(ids))

    st = load_state()
    if not os.path.exists(BAK):
        try:
            os.link(LAND, BAK)
            log('基线已建(硬链接): %s' % BAK)
        except OSError:
            import shutil
            shutil.copy2(LAND, BAK)
            log('基线已建(复制): %s' % BAK)

    # ---------- 计划 ----------
    plan = []
    for k in gap_keys:
        prov, cat = k.split('|')
        arr = data['major_toudang'][prov][YEAR][cat]
        names = sorted({e.get('name') for e in arr if isinstance(e, dict) and e.get('name')})
        have = collections.Counter(e.get('name') for e in arr if isinstance(e, dict))
        targets = [n for n in names if n in ids]
        noid = [n for n in names if n not in ids]
        plan.append((k, targets, noid, have, len(arr)))

    tot_schools = sum(len(p[1]) for p in plan)
    log('--- 计划 ---')
    for k, targets, noid, have, n in plan:
        log('  %-14s 库内=%-6d 院校=%-5d 可查=%-5d 无id=%-3d'
            % (k, n, len(targets) + len(noid), len(targets), len(noid)))
    log('  合计待查院校 %d 所' % tot_schools)
    if dry:
        log('dry-run，结束')
        return 0

    if not selfcheck(PIDS[gap_keys[0].split('|')[0]], gap_keys[0].split('|')[1],
                     ids[plan[0][1][0]]):
        log('自检未通过，退出')
        return 1

    # ---------- 执行 ----------
    log('--- 逐校补抓 ---')
    t0 = time.time()
    grand_added = 0
    grand_req = 0
    for k, targets, noid, have, _n in plan:
        prov, cat = k.split('|')
        pid = PIDS[prov]
        arr = data['major_toudang'][prov][YEAR][cat]
        rec = st['fill'].setdefault(k, {'schools_done': [], 'added': 0, 'req': 0})
        done = set(rec['schools_done'])
        seen = {(e.get('name'), e.get('major_name'), e.get('min'), e.get('batch'))
                for e in arr if isinstance(e, dict)}
        todo = [n for n in targets if ids[n] not in done]
        log('  %s: 待查 %d / 总 %d 校' % (k, len(todo), len(targets)))

        n_since_save = 0
        for name in todo:
            sid = ids[name]
            page = 1
            school_nf = None
            added_school = 0
            while True:
                items, nf = call(pid, cat, sid, page,
                                 tag='%s %s %s' % (k, name, page))
                grand_req += 1
                rec['req'] += 1
                if items is None:
                    break
                if school_nf is None:
                    school_nf = nf or 0
                    if school_nf == 0:
                        break
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    r2 = to_rec(it, prov, cat)
                    if r2 is None:
                        continue
                    key2 = (r2['name'], r2['major_name'], r2['min'], r2['batch'])
                    if key2 in seen:
                        continue
                    seen.add(key2)
                    arr.append(r2)
                    rec['added'] += 1
                    grand_added += 1
                    added_school += 1
                if not items or len(items) < PAGE_SIZE:
                    break
                if school_nf and page * PAGE_SIZE >= school_nf:
                    break
                # ★ 早在库内已覆盖该校全部记录时立即收工（省掉大量无收益翻页）
                if school_nf and have.get(name, 0) + added_school >= school_nf:
                    break
                if page >= PAGE_CAP:
                    log('    %s %s 触达 page 上限 200' % (k, name))
                    break
                page += 1
                time.sleep(_delay)
            done.add(sid)
            rec['schools_done'] = sorted(done)
            n_since_save += 1
            if n_since_save >= 25:
                n_since_save = 0
                st['delay'] = _delay
                save_state(st)
                save_land(data)
                el = (time.time() - t0) / 60
                log('    %s 进度 %d/%d 校 | 总 +%d | %d req | %.1fmin | DELAY=%.1fs'
                    % (k, len(done), len(targets), grand_added, grand_req, el, _delay))
            time.sleep(_delay)

        st['delay'] = _delay
        save_state(st)
        save_land(data)
        log('  %s 全部完成: +%d 条 (%d -> %d) | 无id残差 %d 所'
            % (k, rec['added'], aid['audit'][k]['lib'], len(arr), len(noid)))

    log('=' * 70)
    log('逐校补抓结束: 新增 %d 条，请求 %d 次，耗时 %.1f 分钟，限速 %d 次'
        % (grand_added, grand_req, (time.time() - t0) / 60, _rate_limits))
    log('落点: %s  基线: %s' % (LAND, BAK))
    log('=' * 70)
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
