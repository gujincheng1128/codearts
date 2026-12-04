# -*- coding: utf-8 -*-
import os
import re
import time
import json

SK = r"C:\Users\Administrator\.workbuddy\skills\gaokao-volunteer-exe-build\SKILL.md"
s = open(SK, encoding="utf-8").read()
m = re.search(r'version:\s*"([^"]+)"', s)
print("技能版本:", m.group(1) if m else "?", " 总长", len(s))

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
p = os.path.join(ROOT, "_shard_full4.out")
lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
print("shard mtime", time.strftime("%H:%M:%S", time.localtime(os.path.getmtime(p))))
for l in lines[-6:]:
    print("  " + l)
st = json.loads(open(os.path.join(ROOT, "_shard_state.json"), encoding="utf-8").read())
print("累计新增:", sum(st.get("added", {}).values()), "delay=%.1f" % st.get("delay", 0))
done = st.get("done", {})
print("已完成校数:", {k: len(v) for k, v in done.items()})
print("已完成合计:", sum(len(v) for v in done.values()))
print("现在", time.strftime("%H:%M:%S"))
