# -*- coding: utf-8 -*-
"""PYZ 解包兼容性逐模块诊断（用 Python 3.8 跑）。"""
import sys
from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader

exe, tmp = sys.argv[1], sys.argv[2]
car = CArchiveReader(exe)
pz = [n for n in car.toc if n.upper().startswith('PYZ')]
open(tmp, 'wb').write(car.extract(pz[0]))
zar = ZlibArchiveReader(tmp)
names = list(zar.toc)
print('PYZ toc total: %d' % len(names))
ok = 0
bad = []
for n in names:
    try:
        zar.extract(n)
        ok += 1
    except Exception as e:
        bad.append((n, str(e)[:70]))
print('ok=%d bad=%d' % (ok, len(bad)))
for n, e in bad[:25]:
    print('  BAD %s | %s' % (n, e))
gao = [n for n in names if n.startswith('gaokao_app')]
print('gaokao_app mods: %d' % len(gao))
for n in gao:
    try:
        zar.extract(n)
        print('  OK  %s' % n)
    except Exception as e:
        print('  BAD %s | %s' % (n, str(e)[:70]))
