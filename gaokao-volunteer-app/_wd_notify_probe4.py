# -*- coding: utf-8 -*-
"""只读：进程存活 + 检查点 + done 标记 + 日志异常/科类纠正 扫描（不发任何网络请求）"""
import os, re, glob, subprocess, datetime

R = r'D:\CodeArts\gz\gaokao-volunteer-app'
GAO = os.path.join(R, '.gaokao-volunteer')
NOW = datetime.datetime.now()

print('== NOW %s ==' % NOW.strftime('%Y-%m-%d %H:%M:%S'))

# 1) 进程
try:
    p = subprocess.run([r'C:\Windows\System32\tasklist.exe', '/FO', 'CSV', '/NH'],
                       capture_output=True)
    out = p.stdout.decode('gbk', errors='replace')
    for line in out.splitlines():
        low = line.lower()
        if 'python' in low:
            print('[proc] ' + line.strip())
except Exception as e:
    print('[proc] ERR %s' % e)

# 2) 检查点 / done
ck = os.path.join(GAO, '.crawl_2026_ckpt.txt')
print('\n== ckpt ==')
try:
    s = open(ck, 'r', encoding='utf-8').read()
    print(s.strip())
    print('省数 = %d' % len([x for x in re.split(r'[\s,;]+', s.strip()) if x]))
except Exception as e:
    print('ERR', e)

done = os.path.join(GAO, '.crawl_2026_done')
print('\n== done marker == exists=%s content=%r mtime=%s' % (
    os.path.exists(done),
    (open(done, 'r', encoding='utf-8', errors='replace').read().strip() if os.path.exists(done) else ''),
    (datetime.datetime.fromtimestamp(os.path.getmtime(done)).strftime('%Y-%m-%d %H:%M:%S') if os.path.exists(done) else '-')))

# 3) 心跳 / pid
for f in ['.crawl_2026_heartbeat', '.crawl_2026.pid', '.crawl_2026_ckpt.txt']:
    fp = os.path.join(GAO, f)
    if os.path.exists(fp):
        mt = datetime.datetime.fromtimestamp(os.path.getmtime(fp))
        print('[file] %-26s mtime=%s  (%.1f min ago)' % (f, mt.strftime('%Y-%m-%d %H:%M:%S'), (NOW - mt).total_seconds() / 60))
    else:
        print('[file] %-26s NOT FOUND' % f)

# 4) 日志扫描
LOGS = ['_wd_run_2026.log', '_wd_run_2026_r1.log', '_allprov_2026.log', '_allprov_safe.log',
        '_batch_crawl.log', '_shard_fill.log', '_school_fill.log', '_wd_run_2026_r2.log']
LOGS += [os.path.basename(x) for x in glob.glob(os.path.join(R, '_*.log'))]
seen, logs = set(), []
for L in LOGS:
    if L not in seen:
        seen.add(L)
        logs.append(os.path.join(R, L))

PAT = {
    '科类自动纠正': re.compile(r'科类自动纠正'),
    '连续失败3次': re.compile(r'连续失败\s*3\s*次'),
    '请求失败': re.compile(r'请求失败'),
    '!!': re.compile(r'!!'),
    'Traceback': re.compile(r'Traceback'),
    '1069': re.compile(r'1069'),
    '502': re.compile(r'\b502\b'),
}
print('\n== 日志扫描 ==')
grand = {k: 0 for k in PAT}
for lp in sorted(logs):
    if not os.path.exists(lp):
        continue
    try:
        txt = open(lp, 'r', encoding='utf-8', errors='replace').read()
    except Exception:
        continue
    if not txt.strip():
        continue
    res, hits = {}, []
    for name, rx in PAT.items():
        ms = rx.findall(txt)
        if ms:
            res[name] = len(ms)
            grand[name] += len(ms)
            if name == '科类自动纠正':
                for ln in txt.splitlines():
                    if rx.search(ln):
                        hits.append(ln.strip()[:180])
    if res:
        print('%-34s %s' % (os.path.basename(lp), res))
        for h in hits:
            print('    ★ %s' % h)
print('合计: %s' % grand)

# 5) 未处理/失败明细（主线日志关键行）
main = os.path.join(R, '_wd_run_2026.log')
if os.path.exists(main):
    txt = open(main, 'r', encoding='utf-8', errors='replace').read()
    print('\n== 主线日志尾部 25 行 ==')
    for ln in txt.strip().splitlines()[-25:]:
        print('  ' + ln[:190])
