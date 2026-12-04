# -*- coding: utf-8 -*-
"""eol 2026 全量补抓 v3 —— 用「学科门类 / 专业类」分区绕过页数硬顶。

═══ 为什么要重做（v2 的致命缺陷）═══
v2 的候选池 = 「历史院校 − 2026 头部院校」。这**整批排除了"已有少量记录的院校"**，
而那些院校恰恰是缺陷主体：它的其余记录从未被抓。

═══ 已实证的服务端约束（今日多轮只读探针）═══
1. `score/special` 的 `page` 上限 = **200**（page>=201 恒空），`size` 白名单仅 {5,10,20}
   ⇒ **单次查询最多返回 4000 条**，超出静默丢弃（`page_size`/`limit`/放大 size 全部无效）。
2. 未分区查询的 `numFound` **在 10000 处封顶**（伪值）：浙江·综合 报 10000，
   而 Σ12 门类 = **19,008**；库内仅 4,214 ⇒ 实际缺 ~78%。
3. **过滤参数确有生效**（v2 之前误判为"被忽略"）：
   * `level2_name=<门类>`  ✅ 生效（工学 7057 / 医学 1362 / 哲学 30 …）
   * `level3_name=<专业类>` ✅ 生效（医学 1298）
   * `local_batch_name=<批次>` ✅ 生效（普通类二段 7235、普通类提前批 15）
   * `local_batch_id` / `batch_name` / `level1_name` ❌ 无效（1074 / 被忽略）
   * 分数/排序类参数（min_score/order/sort…）❌ 全被忽略

═══ 策略 ═══
* Phase 1 审计（每组合 1 次请求）：读未分区 `numFound`；`numFound <= 库内` ⇒ 完整，否则标记缺口。
* Phase 2 定量（每缺口组合 ~31 次）：Σ(12 本科门类 + 19 专科大类) 得真实总量。
* Phase 3 补抓：逐分区翻页取全；分区 numFound > 4000 时按 `level3_name`（静态专业类表）再细分。
* 记录字段与去重键 `(name, major_name, min, batch)` 与主线/v2 完全一致；幂等可重跑。

═══ 速率 ═══
DELAY=5.0s（今日 2793 次请求零 1069 的实测值）；遇 1069 退避 180/300/480/780/1260s 后重试同页。

用法：
    python _batch_crawl.py --audit          # 只做 Phase 1（~37 次请求）
    python _batch_crawl.py --size KNOWN     # Phase 1+2（补齐缺口定量）
    python _batch_crawl.py                  # 全量（断点续跑）
    python _batch_crawl.py --dry-run        # 只打计划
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
STATE_PATH = os.path.join(ROOT, '_batch_state.json')
LOG_PATH = os.path.join(ROOT, '_batch_crawl.log')
BAK = os.path.join(ROOT, 'builtin_data_land_before_batch.json')
YEAR = '2026'
PAGE_SIZE = 20
PAGE_CAP = 200                       # 服务端 page 上限
QUERY_MAX = PAGE_SIZE * PAGE_CAP     # 4000 = 单次查询可拿到的硬上限
NUMFOUND_CAP = 10000                 # 未分区 numFound 的封顶伪值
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

# 本科 12 门类 → 其下专业类（用于 level2 分区仍 >4000 时的二次细分）
BENKE = {
    '哲学': ['哲学类'],
    '经济学': ['经济学类', '财政学类', '金融学类', '经济与贸易类'],
    '法学': ['法学类', '政治学类', '社会学类', '民族学类',
             '马克思主义理论类', '公安学类'],
    '教育学': ['教育学类', '体育学类'],
    '文学': ['中国语言文学类', '外国语言文学类', '新闻传播学类'],
    '历史学': ['历史学类'],
    '理学': ['数学类', '物理学类', '化学类', '天文学类', '地理科学类',
             '大气科学类', '海洋科学类', '地球物理学类', '地质学类',
             '生物科学类', '心理学类', '统计学类'],
    '工学': ['力学类', '机械类', '仪器类', '材料类', '能源动力类', '电气类',
             '电子信息类', '自动化类', '计算机类', '土木类', '水利类',
             '测绘类', '化工与制药类', '地质类', '矿业类', '纺织类', '轻工类',
             '交通运输类', '海洋工程类', '航空航天类', '兵器类', '核工程类',
             '农业工程类', '林业工程类', '环境科学与工程类', '生物医学工程类',
             '食品科学与工程类', '建筑类', '安全科学与工程类', '生物工程类',
             '公安技术类', '交叉工程类'],
    '农学': ['植物生产类', '自然保护与环境生态类', '动物生产类', '动物医学类',
             '林学类', '水产类', '草学类'],
    '医学': ['基础医学类', '临床医学类', '口腔医学类', '公共卫生与预防医学类',
             '中医学类', '中西医结合类', '药学类', '中药学类', '法医学类',
             '医学技术类', '护理学类'],
    '管理学': ['管理科学与工程类', '工商管理类', '农业经济管理类', '公共管理类',
               '图书情报与档案管理类', '物流管理与工程类', '工业工程类',
               '电子商务类', '旅游管理类'],
    '艺术学': ['艺术学理论类', '音乐与舞蹈学类', '戏剧与影视学类', '美术学类',
               '设计学类'],
}

# 专科 19 大类（无下钻表，若 >4000 只能记录残差）
ZHUANKE = ['农林牧渔大类', '资源环境与安全大类', '能源动力与材料大类',
           '土木建筑大类', '水利大类', '装备制造大类', '生物与化工大类',
           '轻工纺织大类', '食品药品与粮食大类', '交通运输大类',
           '电子与信息大类', '医药卫生大类', '财经商贸大类', '旅游大类',
           '文化艺术大类', '新闻传播大类', '教育与体育大类',
           '公安与司法大类', '公共管理与服务大类']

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


def fetch(pid, cat, page=1, level2=None, level3=None, batch=None):
    """返回 (code, items, numFound)。data 非 dict 一律按无数据（限速时 data 是 IP 串）。"""
    url = (BASE + '&local_province_id=%s' % pid +
           '&uri=apidata/api/gk/score/special'
           '&year=%s&page=%d&size=%d' % (YEAR, page, PAGE_SIZE) +
           '&local_type_name=%s' % urllib.parse.quote(cat))
    if level2:
        url += '&level2_name=%s' % urllib.parse.quote(level2)
    if level3:
        url += '&level3_name=%s' % urllib.parse.quote(level3)
    if batch:
        url += '&local_batch_name=%s' % urllib.parse.quote(batch)
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS),
                                timeout=30, context=CTX) as r:
        raw = r.read().decode('utf-8', 'replace')
    res = json.loads(raw)
    if not isinstance(res, dict):
        return 'NONJSON', [], None
    code = res.get('code')
    d = res.get('data')
    if not isinstance(d, dict):
        return code, [], None
    return code, (d.get('item') or []), d.get('numFound')


def to_rec(item, prov_name, cat):
    """字段与主线 ``_fetch_all_provinces_crawl`` / v2 完全一致。"""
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
    """原子落盘 + 占用重试（200MB 文件会被瞬时占用）。"""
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
    st.setdefault('audit', {})     # key -> {'numfound':n,'lib':n,'gap':bool}
    st.setdefault('size', {})      # key -> {'total':Σ,'parts':{门类:n}}
    st.setdefault('fill', {})      # key -> {'parts_done':[tag,...],'added':n}
    return st


def save_state(st):
    st['delay'] = _delay
    tmp = STATE_PATH + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(orjson.dumps(st, option=orjson.OPT_NON_STR_KEYS | orjson.OPT_INDENT_2))
    os.replace(tmp, STATE_PATH)


def wait_rate_limit(tag):
    global _delay, _rate_limits
    _rate_limits += 1
    w = RATE_WAITS[min(_rate_limits - 1, len(RATE_WAITS) - 1)]
    _delay = min(_delay * 1.5, DELAY_MAX)
    log('    ★ 限速 1069 (%s) 第 %d 次 → 退避 %ds，DELAY 升至 %.1fs'
        % (tag, _rate_limits, w, _delay))
    time.sleep(w)


def call(pid, cat, tag, page=1, level2=None, level3=None, batch=None):
    """单次请求，内含 1069 退避与真异常重试。返回 (items, numFound)。"""
    global _rate_limits
    net_fail = 0
    while True:
        try:
            code, items, nf = fetch(pid, cat, page, level2, level3, batch)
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


def selfcheck(pid, cat):
    """等 IP 恢复（1069 则退避）；最多 40 轮 ≈ 可等十余小时。"""
    for i in range(40):
        try:
            code, items, nf = fetch(pid, cat, 1)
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
    global _delay
    dry = '--dry-run' in sys.argv
    audit_only = '--audit' in sys.argv
    size_only = '--size' in sys.argv

    log('=' * 70)
    log('eol 2026 分区补抓 v3 启动 (dry=%s audit=%s size=%s)' % (dry, audit_only, size_only))

    data = orjson.loads(open(LAND, 'rb').read())
    st = load_state()
    _delay = st.get('delay', DELAY_INIT)

    mt = data.get('major_toudang', {})
    combos = []
    for prov in sorted(mt):
        y = mt[prov].get(YEAR) if isinstance(mt[prov], dict) else None
        if not isinstance(y, dict):
            continue
        for cat in sorted(y):
            arr = y[cat]
            if isinstance(arr, list) and arr:
                combos.append((prov, cat, len(arr)))
    log('库内 2026 组合数: %d' % len(combos))

    # ---------- Phase 1: 审计 ----------
    if not st.get('audit') or not all('%s|%s' % (p, c) in st['audit'] for p, c, _ in combos):
        if not selfcheck(PIDS[combos[0][0]], combos[0][1]):
            log('自检未通过，退出')
            return 1
        log('--- Phase 1 审计（未分区 numFound vs 库内）---')
        for prov, cat, lib in combos:
            key = '%s|%s' % (prov, cat)
            if key in st['audit']:
                a = st['audit'][key]
                log('  %-6s %-5s 库内=%-6d numFound=%-6s %s (缓存)'
                    % (prov, cat, lib, a['numfound'], '缺口' if a['gap'] else '完整'))
                continue
            items, nf = call(PIDS[prov], cat, key)
            nf = nf or 0
            gap = nf > lib
            st['audit'][key] = {'numfound': nf, 'lib': lib, 'gap': gap}
            save_state(st)
            log('  %-6s %-5s 库内=%-6d numFound=%-6d %s  缺口下界=%d'
                % (prov, cat, lib, nf, '❌ 缺口' if gap else '✅ 完整',
                   max(0, nf - lib)))
            time.sleep(_delay)
    else:
        log('Phase 1 审计已缓存，跳过')

    gap_keys = sorted(k for k, v in st['audit'].items() if v['gap'])
    log('--- 审计汇总: 缺口组合 %d 个 ---' % len(gap_keys))
    for k in gap_keys:
        v = st['audit'][k]
        log('   %-14s 库内=%-6d numFound=%-6d 缺口下界=%d'
            % (k, v['lib'], v['numfound'], max(0, v['numfound'] - v['lib'])))

    if dry:
        log('dry-run，结束')
        return 0
    if audit_only:
        log('--audit 模式，结束')
        return 0

    # ---------- Phase 2: 定量（Σ门类） ----------
    log('--- Phase 2 分区分量（Σ门类）---')
    for k in gap_keys:
        if k in st['size']:
            continue
        prov, cat = k.split('|')
        pid = PIDS[prov]
        tot = 0
        parts = {}
        for m in list(BENKE) + ZHUANKE:
            items, nf = call(pid, cat, '%s %s' % (k, m), level2=m)
            nf = nf or 0
            parts[m] = nf
            tot += nf
            time.sleep(_delay)
        st['size'][k] = {'total': tot, 'parts': parts}
        save_state(st)
        lib = st['audit'][k]['lib']
        log('  %-14s 库内=%-6d Σ门类=%-6d 缺=%d (%.0f%%)'
            % (k, lib, tot, max(0, tot - lib),
               100.0 * (1 - lib / tot) if tot else 0))
        big = {m: n for m, n in parts.items() if n > 0}
        log('       非空分区 %d 个: %s' % (len(big), ' '.join('%s=%d' % x for x in big.items())))

    if size_only:
        log('--size 模式，结束')
        return 0

    # ---------- Phase 3: 补抓 ----------
    if not os.path.exists(BAK):
        try:
            os.link(LAND, BAK)
            log('落点基线已建(硬链接): %s' % BAK)
        except OSError:
            import shutil
            shutil.copy2(LAND, BAK)
            log('落点基线已建(复制): %s' % BAK)

    log('--- Phase 3 分区补抓 ---')
    t0 = time.time()
    grand_added = 0
    grand_req = 0
    grand_skip = 0

    for k in gap_keys:
        prov, cat = k.split('|')
        pid = PIDS[prov]
        parts = st['size'][k]['parts']
        rec = st['fill'].setdefault(k, {'parts_done': [], 'added': 0})
        arr = data['major_toudang'][prov][YEAR][cat]
        seen = {(e.get('name'), e.get('major_name'), e.get('min'), e.get('batch'))
                for e in arr if isinstance(e, dict)}
        # 已有记录按门类计数 ⇒ 已在库内覆盖全的分区可直接跳过（幂等，不丢数据）
        have_by_l2 = {}
        for e in arr:
            if isinstance(e, dict):
                l2 = e.get('level2_name')
                if l2:
                    have_by_l2[l2] = have_by_l2.get(l2, 0) + 1

        for m, nf in sorted(parts.items(), key=lambda x: -x[1]):
            if nf <= 0:
                continue
            tag = m
            if tag in rec['parts_done']:
                continue
            if have_by_l2.get(m, 0) >= nf:
                log('  %s %s: numFound=%d 已被库内 %d 条覆盖 → 跳过'
                    % (k, m, nf, have_by_l2.get(m, 0)))
                rec['parts_done'].append(tag)
                save_state(st)
                continue

            # 分区 >4000 ⇒ 用 level3 细分；无细分表（专科大类）则记录残差并跳过
            subs = [(None, nf)]
            if nf > QUERY_MAX:
                subs = [(l3, None) for l3 in BENKE.get(m, [])]
                if not subs:
                    log('  %s %s: numFound=%d 超上限但无二级细分表 → 跳过（残差）'
                        % (k, m, nf))
                    rec['parts_done'].append(tag)
                    save_state(st)
                    grand_skip += nf
                    continue

            for l3, _ in subs:
                sub_nf = None
                page = 1
                while True:
                    items, nf2 = call(pid, cat, '%s %s %s' % (k, m, l3 or ''),
                                      page=page, level2=m, level3=l3)
                    grand_req += 1
                    if items is None:
                        break
                    if sub_nf is None:
                        sub_nf = nf2 or 0
                        if sub_nf == 0:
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
                    if not items or len(items) < PAGE_SIZE:
                        break
                    if sub_nf and page * PAGE_SIZE >= sub_nf:
                        break
                    if page >= PAGE_CAP:
                        log('    %s %s %s 触达 page 上限 200，中止该子分区'
                            % (k, m, l3 or ''))
                        break
                    page += 1
                    time.sleep(_delay)
                time.sleep(_delay)
            rec['parts_done'].append(tag)
            st['delay'] = _delay
            save_state(st)
            if save_land(data) is False:
                log('    ★ 落盘失败（未抛出），请检查磁盘')
            el = (time.time() - t0) / 60
            log('  %s %s: 分区完成，本组合累计 +%d | 总 +%d | %d req | %.1fmin | DELAY=%.1fs'
                % (k, m, rec['added'], grand_added, grand_req, el, _delay))

        log('  %s 全部完成: +%d 条 (%d -> %d)'
            % (k, rec['added'], st['audit'][k]['lib'], len(arr)))

    log('=' * 70)
    log('分区补抓结束: 新增 %d 条，请求 %d 次，跳过分区残差 %d 条，耗时 %.1f 分钟，限速 %d 次'
        % (grand_added, grand_req, grand_skip, (time.time() - t0) / 60, _rate_limits))
    log('落点: %s  基线: %s' % (LAND, BAK))
    log('=' * 70)
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
