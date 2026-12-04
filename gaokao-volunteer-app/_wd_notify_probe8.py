# -*- coding: utf-8 -*-
import json, os, io, sys
ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
LAND = os.path.join(ROOT, '.gaokao-volunteer')
o = io.StringIO()


def counts(path, label):
    d = json.load(open(path, 'rb'))
    mt = d.get('major_toudang') or {}
    det, tot = {}, 0
    for p, v in mt.items():
        y = v.get('2026') if isinstance(v, dict) else None
        n = -1
        if isinstance(y, list):
            n = len(y)
        elif isinstance(y, dict):
            n = sum(len(x) for x in y.values() if isinstance(x, list))
        det[p] = n
        if n > 0:
            tot += n
    print('%s version=%s 省=%d 2026合计=%d 非list省=%s'
          % (label, d.get('version'), len(mt), tot,
             [k for k, x in det.items() if x < 0]), file=o)
    return det


print('type check:', file=o)
_d = json.load(open(os.path.join(LAND, 'builtin_data.json'), 'rb'))
print('  mt[黑龙江][2026] =', type(_d['major_toudang']['黑龙江']['2026']).__name__, file=o)
del _d

dl = counts(os.path.join(LAND, 'builtin_data.json'), '落点')
dr = counts(os.path.join(ROOT, 'builtin_data.json'), '根  ')
R2_16 = ['北京', '天津', '山西', '内蒙古', '上海', '浙江', '山东', '河南', '海南',
         '四川', '贵州', '云南', '陕西', '甘肃', '青海', '宁夏']
print('R2-16 落点:', ' '.join('%s=%s' % (k, dl.get(k)) for k in R2_16), file=o)
print('R2-16 合计:', sum(dl.get(k, 0) for k in R2_16), file=o)
diff = {k: dl.get(k, 0) - dr.get(k, 0) for k in dl if dl.get(k, 0) != dr.get(k, 0)}
print('分叉(落点-根):', diff, '合计=', sum(diff.values()), file=o)
R3 = ['内蒙古', '吉林', '山东', '河北', '河南', '浙江', '福建', '贵州', '重庆']
print('R3 相关省 落点/根:', {k: (dl.get(k), dr.get(k)) for k in R3}, file=o)
sys.stdout.buffer.write(o.getvalue().encode('utf-8'))
