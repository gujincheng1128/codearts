# -*- coding: utf-8 -*-
"""读取 pytest junitxml 汇总（兼容 testsuites/testsuite 根）。用法: python _xt.py <xml>"""
import sys
import xml.etree.ElementTree as ET

t = ET.parse(sys.argv[1]).getroot()
suites = [t] if t.tag == "testsuite" else list(t.iter("testsuite"))
tot = f = e = s = 0
for su in suites:
    tot += int(su.attrib.get("tests", 0))
    f += int(su.attrib.get("failures", 0))
    e += int(su.attrib.get("errors", 0))
    s += int(su.attrib.get("skipped", 0))
print("tests=%d failures=%d errors=%d skipped=%d passed=%d time=%ss" % (
    tot, f, e, s, tot - f - e - s, sum(float(x.attrib.get("time", 0)) for x in suites)))
bad = []
for tc in t.iter("testcase"):
    for child in tc:
        if child.tag in ("failure", "error"):
            bad.append((tc.get("classname"), tc.get("name"), child.get("message", "")[:300]))
print("失败/错误 %d 项" % len(bad))
for b in bad[:30]:
    print("  %s::%s\n    %s" % b)
