# -*- coding: utf-8 -*-
"""一次性同步全部版本号同步点：以 config_paths.py 为权威源，末位 +1，全文替换。

覆盖（7 处）：
  1. gaokao_app/config_paths.py          __version__
  2. build_win7.py                        EXPECTED_VERSION
  3. verify_win7_exe.py                   EXPECTED_VERSION
  4. gaokao_app.spec                      注释头 vX.Y.Z
  5. tests/test_gui_smoke.py              版本断言
  6. tests/test_robustness_v3*.py         各轮专项断言（易漏）
  7. builtin_data.json                    顶层 "version"（orjson 原子写，不涨体积）

用法:
  python _bump_all_versions.py           # 只预览
  python _bump_all_versions.py --apply   # 实际写入
"""
import os, re, sys, glob

ROOT = os.path.dirname(os.path.abspath(__file__))
AUTHORITY = os.path.join(ROOT, "gaokao_app", "config_paths.py")
APPLY = "--apply" in sys.argv

FILES = [
    "gaokao_app/config_paths.py",
    "build_win7.py",
    "verify_win7_exe.py",
    "gaokao_app.spec",
    "tests/test_gui_smoke.py",
]
FILES += [os.path.relpath(p, ROOT) for p in
          glob.glob(os.path.join(ROOT, "tests", "test_robustness_v3*.py"))]

src = open(AUTHORITY, "r", encoding="utf-8").read()
m = re.search(r'__version__\s*=\s*"(\d+\.\d+\.\d+)"', src)
if not m:
    raise SystemExit("无法从 config_paths.py 提取 __version__")
old = m.group(1)
parts = old.split(".")
parts[-1] = str(int(parts[-1]) + 1)
new = ".".join(parts)
print(f"版本升级: {old} -> {new}   ({'APPLY' if APPLY else '预览'})\n")

total = 0
# ⚠️⚠️ 两级保护（v3.13.61 血泪，**别退化**）
#
# 问题：`tests/test_robustness_v3*.py` 会逐轮累积**叙述历史**的散文，例如
#   「v3.13.60 曾刻意休眠，因为 city 覆盖率只 51.6%」
#   「v3.13.60 引入 city_key() 归一后技术上可用」
# 这些是**历史事实**，绝不能随版本递增被改成当前版本 —— 否则文档会逐轮被污染成
# "当年的事变成了今年的事"，读者完全无法判断演进顺序。
# （v3.13.58 曾踩到"标题行"版本；v3.13.61 又踩到"散文行"版本。）
#
# ① **标题行** `"""vX.Y.Z …` = "本测试引入于该版本" → 跳过。
# ② **散文行过滤**：对会累积历史的测试文件，只替换**承载版本语义**的行
#    （含 VERSION 赋值 / 断言 `== "x.y.z"`）。纯散文一律跳过。
#
# 其余文件（config_paths / build_win7 / verify_win7_exe / spec / gui_smoke）版本号
# 天然只出现在"语义位"（赋值、断言、打包配置头），沿用整行替换。
_TITLE_RE = re.compile(r'^\s*"""v\d+\.\d+\.\d+')
_SEMANTIC_RE = re.compile(
    r'__version__|EXPECTED_VERSION|\bVERSION\b|assert'
    r'|"version"\s*:'          # 测试 fixture 里的 {"version": "x.y.z"}
    r'|\bversion\b\s*=[^=]'    # version = "x.y.z"
)
PROSE_RISK = re.compile(r'test_robustness_v3.*\.py$')

for rel in FILES:
    fp = os.path.join(ROOT, rel)
    if not os.path.exists(fp):
        print(f"  [跳过] {rel} 不存在")
        continue
    s = open(fp, "r", encoding="utf-8").read()
    prose_risk = bool(PROSE_RISK.search(rel))
    lines = s.split("\n")
    n = skipped = 0
    for i, ln in enumerate(lines):
        if _TITLE_RE.match(ln):
            skipped += 1
            continue
        if prose_risk and not _SEMANTIC_RE.search(ln):
            if old in ln:
                skipped += 1
            continue
        c = ln.count(old)
        if c:
            lines[i] = ln.replace(old, new)
            n += c
    if n == 0:
        print(f"  [--]  {rel}: 无 {old}" + (f"（保护跳过 {skipped} 行）" if skipped else ""))
        continue
    if APPLY:
        tmp = fp + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(lines))
        os.replace(tmp, fp)
    extra = f"（另保护跳过 {skipped} 行历史引用）" if skipped else ""
    print(f"  [{'改' if APPLY else '待'}]  {rel}: {n} 处{extra}")
    total += n

# builtin_data.json
try:
    import orjson
    P = os.path.join(ROOT, "builtin_data.json")
    with open(P, "rb") as f:
        raw = f.read()
    if raw[:3] == b"\xef\xbb\xbf":
        raw = raw[3:]
    data = orjson.loads(raw)
    cur = str(data.get("version"))
    if cur == old:
        if APPLY:
            data["version"] = new
            tmp = P + ".tmp"
            with open(tmp, "wb") as f:
                f.write(orjson.dumps(data, option=orjson.OPT_NON_STR_KEYS | orjson.OPT_SERIALIZE_NUMPY))
            os.replace(tmp, P)
        print(f"  [{'改' if APPLY else '待'}]  builtin_data.json: version {old} -> {new}"
              f"  ({os.path.getsize(P)/1024/1024:.1f}MB)")
        total += 1
    else:
        print(f"  [!!]  builtin_data.json version 是 {cur!r}，与 {old} 不一致，需人工确认")
except ImportError:
    print("  [跳过] builtin_data.json（缺 orjson）")

print(f"\n共 {'修改' if APPLY else '待修改'} {total} 处")
