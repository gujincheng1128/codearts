# -*- coding: utf-8 -*-
"""一次性工具：把 data_updater.py 的 DataUpdater 按职责拆成若干 Mixin 模块。

机械搬运（按 AST 行列原样复制），零手抄：
  data_updater_base.py     常量 / SSL 上下文 / 模块级辅助函数
  data_updater_core.py     CoreMixin     通用基建（IO / 去重 / 合并 / 状态）
  data_updater_kzy.py      KzyMixin      快志愿源
  data_updater_chsi.py     ChsiMixin     学信网源
  data_updater_gk100.py    Gk100Mixin    GK100 源
  data_updater_eol.py      EolMixin      EOL(gaokao.cn) 源
  data_updater_auto.py     AutoMixin     自动补全编排
  data_updater_watchdog.py WatchdogMixin 长跑守护 / 断点
  data_updater.py          DataUpdater   组合（对外 API 100% 不变）

用法: python _split_dumper.py [--apply]
  不带 --apply 只做 dry-run（报告将要搬的方法与残留行）。
"""

from __future__ import annotations

import ast
import os
import shutil
import sys

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
PKG = os.path.join(ROOT, "gaokao_app")
SRC = os.path.join(PKG, "data_updater.py")

BASE_HEADER = '''# -*- coding: utf-8 -*-
"""{title}

v3.13.74 结构重构：本文件由 data_updater.py（原 {orig} 行单文件）机械拆解而来，
承载「{desc}」，通过 Mixin 注入 DataUpdater —— 对外 API 与调用方式完全不变。
"""
from __future__ import annotations

{imports}
'''

COMMON_IMPORTS = """import json
import os
import re
import time
import ssl
import threading
import http.cookiejar
import logging
from datetime import datetime
from typing import Optional, Callable, Dict, List, Any

import urllib.request
import urllib.parse

try:
    import orjson
except ImportError:
    orjson = None

from .config import (
    APP_DIR, USER_DATA_DIR, DATA_FILE, HLJ_PROVINCE_CODE, HLJ_PROVINCE_ID,
    CRAWL_BASE_URLS, DEFAULT_PROVINCE, SSL_VERIFY_ENABLED,
)
from .data_loader import save_builtin_data

# 公共基建（常量 / SSL 上下文 / 模块级辅助函数）统一在 data_updater_base 定义，
# 各 Mixin 通过星号导入复用，避免同一份常量在 8 个模块里重复八遍。
from .data_updater_base import *  # noqa: F401,F403
"""

GROUPS = [
    ("core", "data_updater_core.py", "CoreMixin", "通用基建：持久化 / 去重 / 合并 / 统计 / 状态查询", None),
    ("kzy", "data_updater_kzy.py", "KzyMixin", "kzhiyuan.com（快志愿）数据源抓取与全国批次", None),
    ("chsi", "data_updater_chsi.py", "ChsiMixin", "chsi.com.cn（学信网）数据源抓取", None),
    ("gk100", "data_updater_gk100.py", "Gk100Mixin", "gk100.com 数据源抓取与全国批次", None),
    ("eol", "data_updater_eol.py", "EolMixin", "eol.cn / gaokao.cn 数据源抓取与全国批次", None),
    ("auto", "data_updater_auto.py", "AutoMixin", "自动补全编排（多源接力 + 断点续跑）", None),
    ("watchdog", "data_updater_watchdog.py", "WatchdogMixin", "长跑守护线程与断点续跑", None),
]

MEMBERS = {
    "watchdog": [
        "_wlog", "_read_ckpt", "_append_ckpt", "run_2026_national_supplement_safe",
        "start_watchdog", "stop_watchdog", "watchdog_running", "_watchdog_loop",
    ],
    "kzy": [
        # 类级常量（kzhiyuan 字体反爬映射）
        "_SIMPLE_FONT_MAP",
        "_new_kzy_session", "_kzy_request", "_search_kzy_code_v2", "_decode_simple_font",
        "_parse_schscore_v2", "_probe_has_data_v2", "_crawl_school_v2",
        "fetch_kzhiyuan_supplement", "_kzy_supplement_step1", "_kzy_supplement_step2_step3",
        "_kzy_get_school_list", "fetch_all_provinces_kzy", "_kzy_national_province_table",
        "_kzy_national_ensure_province", "_kzy_national_crawl_province",
    ],
    "chsi": [
        "_search_chsi_school_id", "_fetch_chsi_school_scores", "_chsi_supp_build_uncovered",
        "_chsi_supp_merge_record", "fetch_chsi_supplement", "_chsi_login",
        "_chsi_fetch_scores", "_chsi_full_build_sdb", "_chsi_full_merge_record",
        "fetch_chsi_full",
    ],
    "gk100": [
        "_gk100_http_search_id", "_gk100_parse_score_number", "_gk100_parse_xuexiaofen",
        "fetch_gk100_playwright", "_gk100_collect_schools", "_gk100_step1_search",
        "_gk100_build_dedup", "_gk100_step2_loop", "_gk100_fetch_page",
        "_gk100_parse_table", "_gk100_normalize_name", "fetch_gk100_supplement",
        "fetch_gk100_national", "_gk100_national_config", "_gk100_national_crawl_province",
    ],
    "eol": [
        "fetch_eol_supplement", "_eol_supplement_step1_step2", "fetch_eol_national",
        "_eol_national_step1", "_eol_national_step2", "_eol_national_step3",
        "_fetch_eol_json_safe", "_fetch_eol_json", "_convert_eol_school_item",
        "_convert_eol_item", "_merge_eol_record", "fetch_eol_special_national",
        "_eol_special_config", "_eol_special_crawl_all", "fetch_all_provinces",
        "_fetch_all_provinces_table", "_fetch_all_provinces_crawl",
    ],
    "auto": [
        "run_auto_supplement", "_auto_supplement_prepare", "_auto_supplement_all_probed",
        "_auto_supplement_run_loop", "_auto_supplement_chsi_gk_followup",
        "_auto_supplement_stats",
    ],
    "core": [
        "__init__", "set_progress_callback", "_log", "cancel",
        "_fetch_html", "_safe_json_get", "verify_with_gaokao_cn", "_convert_item",
        "_lookup_rank", "_dedup_items", "_stats_major_toudang", "_scan_webfetch_files",
        "_load_scores_file", "integrate_data", "_save_update_history",
        "get_update_history", "_get_existing_schools_by_year",
        "run_full_update", "_run_full_update_phase1", "_run_full_update_phase2",
        "fetch_gaokao_cn_supplement", "_gaokao_cn_fetch_pages", "_gaokao_cn_merge",
        "_load_builtin_dict", "_load_builtin", "_load_json_cache", "_save_json_cache",
        "_load_probe_cache", "_save_probe_cache", "_load_crawl_cache",
        "_save_crawl_cache", "_safe_save_builtin", "_parse_score_value",
        "_parse_section_value", "_get_covered_schools", "_normalize_category",
        "_dedup_append", "_dedup_append_nested", "_merge_kzy_record",
        "_seed_dedup_caches", "_append_eol_special_mt", "_append_dedup_tg",
        "_count_school_levels", "_log_coverage", "_merge_crawl_to_builtin",
        "_count_coverage", "get_data_status", "_rebuild_toudang_groups_from_mt",
    ],
}

# base 模块承载的模块级辅助函数（行区间由脚本在 AST 里定位）
BASE_HELPERS = [
    "_ctx", "_USER_AGENT", "_EOL_API_SUCCESS", "_EOL_API_RATE_LIMIT",
    "_EOL_SPECIAL_PAGE_SIZE", "_EOL_SCHOOL_PAGE_SIZE", "_CRAWL_YEARS",
    "_CRAWL_YEARS_FULL", "_DEFAULT_CRAWL_YEAR", "_PROVINCE_NORM",
    "_HEADERS", "_EOL_HEADERS", "logger",
    "_norm_province_key", "_rec_eol_school_id", "_eol_url", "_eol_rate_limit_wait",
    "_eol_parse_score", "_eol_special_record", "_eol_school_record",
    "_collect_school_names", "_seed_mt_dedup",
]


def main():
    apply = "--apply" in sys.argv
    src_text = open(SRC, encoding="utf-8").read()
    lines = src_text.splitlines(keepends=False)
    tree = ast.parse(src_text)
    cls = None
    for nd in tree.body:
        if isinstance(nd, ast.ClassDef) and nd.name == "DataUpdater":
            cls = nd
    assert cls is not None
    # 方法 → (start, end)（含装饰器行）
    spans = {}
    for x in cls.body:
        if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = x.lineno
            for d in x.decorator_list:
                start = min(start, d.lineno)
            spans[x.name] = (start, x.end_lineno)
        elif isinstance(x, ast.Assign):  # 类级常量（如 _SIMPLE_FONT_MAP）
            for t in x.targets:
                if isinstance(t, ast.Name):
                    spans[t.id] = (x.lineno, x.end_lineno)
        elif isinstance(x, ast.ClassDef):  # 嵌套异常类等
            spans[x.name] = (x.lineno, x.end_lineno)

    # 覆盖度检查：类体内未被任何方法区间覆盖的行
    covered = set()
    for a, b in spans.values():
        covered.update(range(a, b + 1))
    residue = [i for i in range(cls.lineno + 1, cls.end_lineno + 1) if i not in covered
               and lines[i - 1].strip() and not lines[i - 1].strip().startswith("#")]
    print("[残留非注释行] %s" % residue)

    allmembers = set()
    for v in MEMBERS.values():
        allmembers |= set(v)
    missing = set(spans) - allmembers
    extra = allmembers - set(spans)
    print("[未分配方法] %s\n[多余方法] %s" % (sorted(missing), sorted(extra)))
    if missing or extra:
        print("!! 分组与源码不一致，停止")
        return 1

    if not apply:
        print("dry-run OK：%d 个方法待拆分，准备齐全。" % len(spans))
        return 0

    # 备份
    bk = os.path.join(ROOT, "_ref", "data_updater_v31373.py")
    os.makedirs(os.path.dirname(bk), exist_ok=True)
    shutil.copy2(SRC, bk)
    print("备份 ->", bk)

    # ---- 1) base ----
    # 取 import 区(1..47) + 模块级片段（按 BASE_HELPERS 的赋值/函数顺序）
    top_items = []
    for nd in tree.body:
        if isinstance(nd, ast.Assign):
            for t in nd.targets:
                if isinstance(t, ast.Name) and t.id in BASE_HELPERS:
                    top_items.append((nd.lineno, nd.end_lineno, t.id))
        elif isinstance(nd, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = nd.lineno
            for d in nd.decorator_list:
                start = min(start, d.lineno)
            if nd.name in BASE_HELPERS:
                top_items.append((start, nd.end_lineno, nd.name))
        elif isinstance(nd, ast.If):
            # SSL_VERIFY 分支里定义 _ctx
            for sub in nd.body:
                if isinstance(sub, ast.Assign):
                    for t in sub.targets:
                        if isinstance(t, ast.Name) and t.id == "_ctx":
                            top_items.append((nd.lineno, nd.end_lineno, "_ctx"))
    top_items.sort()
    seen = set()
    blocks = []
    for a, b, nm in top_items:
        if nm in seen:
            continue
        seen.add(nm)
        blocks.append((nm, a, b))
    print("base 条目 %d: %s" % (len(blocks), [b[0] for b in blocks]))

    base_lines = [
        "# -*- coding: utf-8 -*-",
        '"""DataUpdater 公共基建 —— 常量 / SSL 上下文 / 模块级辅助函数。',
        "",
        "v3.13.74 结构重构：原 data_updater.py 单文件 6043 行，其中模块级的常量与",
        "纯函数（省份归一、EOL URL 构造、限速退避、分数/位次解析、记录构建、去重播种）",
        "被 CoreMixin / KzyMixin / EolMixin 等多个 Mixin 共用。此前只能把这些",
        "依赖塞在搬不动的主文件里；本模块把它们下沉为唯一定义点，各 Mixin 星号导入复用。",
        "",
        "对外保持向后兼容：data_updater.py 仍会把这些名字 re-export，",
        "既有测试用例（``from gaokao_app.data_updater import _USER_AGENT`` 等）不受影响。",
        '"""',
        "from __future__ import annotations",
        "",
        "import json",
        "import logging",
        "import re",
        "import ssl",
        "import time",
        "import urllib.parse",
        "",
        "from typing import Dict, List, Any, Optional",
        "",
        "from .config import CRAWL_BASE_URLS, SSL_VERIFY_ENABLED",
        "",
        "try:",
        "    import orjson",
        "    _HAS_ORJSON = True",
        "except ImportError:",
        "    _HAS_ORJSON = False",
        "",
        "# 允许 ``from .data_updater_base import *`` 带走下划线开头的私有名：",
        "# 这些名字历史上就是 data_updater 的模块级 API（测试与脚本直接引用）。",
        "__all__ = [",
    ]
    for nm in ["logger", "_ctx", "_USER_AGENT", "_EOL_API_SUCCESS", "_EOL_API_RATE_LIMIT",
               "_EOL_SPECIAL_PAGE_SIZE", "_EOL_SCHOOL_PAGE_SIZE", "_CRAWL_YEARS",
               "_CRAWL_YEARS_FULL", "_DEFAULT_CRAWL_YEAR", "_PROVINCE_NORM",
               "_HEADERS", "_EOL_HEADERS", "_HAS_ORJSON",
               "_norm_province_key", "_rec_eol_school_id", "_eol_url",
               "_eol_rate_limit_wait", "_eol_parse_score", "_eol_special_record",
               "_eol_school_record", "_collect_school_names", "_seed_mt_dedup"]:
        base_lines.append('    "%s",' % nm)
    base_lines.append("]")
    base_lines.append("")
    for nm, a, b in blocks:
        base_lines.extend(lines[a - 1:b])
        base_lines.append("")
        base_lines.append("")
    open(os.path.join(PKG, "data_updater_base.py"), "w", encoding="utf-8",
         newline="\n").write("\n".join(base_lines).rstrip() + "\n")
    print("写出 data_updater_base.py")

    # ---- 2) 各 mixin ----
    for gname, fname, cname, desc, _ in GROUPS:
        members = sorted(MEMBERS[gname], key=lambda n: spans[n][0])
        body = []
        header = BASE_HEADER.format(
            title="%s —— %s" % (cname, {"core": "通用基建", "kzy": "kzhiyuan.com 数据源",
                                        "chsi": "学信网数据源", "gk100": "gk100.com 数据源",
                                        "eol": "eol.cn / gaokao.cn 数据源",
                                        "auto": "自动补全编排",
                                        "watchdog": "长跑守护与断点"}[gname]),
            orig=6043, desc=desc, imports=COMMON_IMPORTS)
        body.append(header)
        body.append('class %s:' % cname)
        body.append('    """%s' % desc)
        body.append('')
        body.append('    本 Mixin 不单独实例化，由 ``data_updater.DataUpdater`` 组合继承。')
        body.append('    方法体内的 ``self.xxx`` 调用由 MRO 解析到任意兄弟 Mixin，功能不变。')
        body.append('    """')
        body.append('')
        for nm in members:
            a, b = spans[nm]
            # 类级常量搬运到 class 体第一层即可（原本就是 4 空格缩进）
            body.extend(lines[a - 1:b])
            body.append('')
            body.append('')
        text = "\n".join(body).rstrip() + "\n"
        open(os.path.join(PKG, fname), "w", encoding="utf-8", newline="\n").write(text)
        print("写出 %-28s %3d 方法" % (fname, len(members)))

    # ---- 3) 主文件 ----
    main_text = '''# -*- coding: utf-8 -*-
"""高考志愿填报助手 - 联网数据更新模块（DataUpdater 组合入口）。

原本 DataUpdater 是 6043 行的单体类（119 个方法，承载 6 类数据源 + 自动补全 +
守护线程）。v3.13.74 按「数据源 / 职责」把它拆成 7 个 Mixin 子模块：

============  ===========================  ======================================
Mixin          模块                         职责
============  ===========================  ======================================
CoreMixin      data_updater_core.py         通用基建：IO / 去重 / 合并 / 统计
KzyMixin       data_updater_kzy.py          kzhiyuan.com 院校线与专业线
ChsiMixin      data_updater_chsi.py         学信网 chsi.com.cn
Gk100Mixin     data_updater_gk100.py        gk100.com
EolMixin       data_updater_eol.py          eol.cn / gaokao.cn（含全国批次）
AutoMixin      data_updater_auto.py         自动补全编排（多源接力）
WatchdogMixin  data_updater_watchdog.py     长跑守护线程 / 断点续跑
============  ===========================  ======================================

公共常量与模块级辅助函数下沉到 ``data_updater_base``。

**对外 API 零变化**：``DataUpdater`` 仍拥有全部 119 个方法（经 MRO 解析），
构造签名、方法名、返回值完全一致；调用方（``gui.py`` 九个数据管理按钮、
``tests/`` 与各类工具脚本）无需任何改动。

拆分的收益：① 单文件从 6043 行降到 8 个可导航模块；② 数据源之间物理隔离，
改 kzhiyuan 解析器不会再 diff 到学信网代码；③ 每个模块可独立 import 做单测；
④ 消除跨源误改风险。
"""
from __future__ import annotations

from .data_updater_base import *          # noqa: F401,F403  ← 向后兼容 re-export
from .data_updater_core import CoreMixin
from .data_updater_kzy import KzyMixin
from .data_updater_chsi import ChsiMixin
from .data_updater_gk100 import Gk100Mixin
from .data_updater_eol import EolMixin
from .data_updater_auto import AutoMixin
from .data_updater_watchdog import WatchdogMixin


class DataUpdater(CoreMixin, KzyMixin, ChsiMixin, Gk100Mixin, EolMixin,
                  AutoMixin, WatchdogMixin):
    """多数据源高考录取数据抓取/整合器（Mixin 组合壳）。

    各能力由上面的 Mixin 提供，本类只做组合。Mixin 之间的 ``self.xxx`` 互调
    由 MRO 解析，因此沿用单一 `self` 状态（进度回调 / 取消标志 / 临时目录等）。
    """
'''
    open(SRC, "w", encoding="utf-8", newline="\n").write(main_text)
    print("重写 data_updater.py（组合入口）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
