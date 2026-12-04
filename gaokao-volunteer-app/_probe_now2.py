import os
import re
import time

p = r'C:\Users\Administrator\.workbuddy\skills\gaokao-volunteer-exe-build\SKILL.md'
s = open(p, encoding='utf-8').read()
m = re.search(r'version:\s*["\']([^"\']+)', s)
print('技能版本:', m.group(1) if m else '?', '| 总长', len(s))
print()
q = r'D:\CodeArts\gz\gaokao-volunteer-app\_batch_main.out'
lines = open(q, encoding='utf-8', errors='replace').read().splitlines()
print('== _batch_main.out mtime %s 行数 %d ==' % (
    time.strftime('%H:%M:%S', time.localtime(os.path.getmtime(q))), len(lines)))
for l in lines[-14:]:
    print('  ' + l)
print('现在', time.strftime('%H:%M:%S'))
