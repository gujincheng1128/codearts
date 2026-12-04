# -*- coding: utf-8 -*-
"""给 school_database.all 的院校打特色标签（honor_tags 字段）。

用法：
    python _tag_honors.py            # 预览
    python _tag_honors.py --apply    # 实际写入

设计（遵循项目数据层 SOP）：
- 幂等：先清除旧的 honor_tags 再写，重复执行结果一致。
- 备份：写入前另存 builtin_data_before_honors_<日期>.json。
- orjson 紧凑原子写：OPT_NON_STR_KEYS + 临时文件 os.replace，避免虚胖与半截写。
- 只读差异：不打标时不动原记录，保证零回归。
"""
from __future__ import annotations

import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

import orjson

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from gaokao_app.config_tags import honor_tags_for  # noqa: E402

DATA_FILE = ROOT / "builtin_data.json"
APPLY = "--apply" in sys.argv


def main() -> int:
    raw = DATA_FILE.read_bytes()
    data = orjson.loads(raw)

    schools = data.get("school_database", {}).get("all", [])
    if not isinstance(schools, list):
        print("[错误] school_database.all 非列表，终止")
        return 1

    changed = 0
    tagged = 0
    before_tags = {}
    for s in schools:
        if not isinstance(s, dict):
            continue
        name = s.get("name", "")
        new_tags = honor_tags_for(name)
        old_tags = s.get("honor_tags")
        if old_tags:
            before_tags[name] = list(old_tags)
        if new_tags:
            tagged += 1
            if list(new_tags) != list(old_tags or []):
                changed += 1
                s["honor_tags"] = list(new_tags)
        elif old_tags:
            # 幂等：名单外的校清除旧标签
            changed += 1
            s.pop("honor_tags", None)

    print(f"院校总数: {len(schools)}")
    print(f"命中标签院校: {tagged}")
    print(f"标签变更条目: {changed}")
    if before_tags:
        print(f"执行前已有 honor_tags 的院校数: {len(before_tags)}（将按权威名单重算）")

    # 样例：清华
    for s in schools:
        if s.get("name") == "清华大学":
            print("清华 honor_tags:", s.get("honor_tags"))
            break

    if not APPLY:
        print("\n(预览模式，未写入。加 --apply 实际执行)")
        return 0

    if changed == 0:
        print("\n无变更，跳过写入")
        return 0

    # 备份
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = ROOT / f"builtin_data_before_honors_{stamp}.json"
    shutil.copy2(str(DATA_FILE), str(backup))
    print(f"\n备份: {backup.name} ({backup.stat().st_size / 1024 / 1024:.1f}MB)")

    # orjson 紧凑原子写
    new_raw = orjson.dumps(
        data,
        option=orjson.OPT_NON_STR_KEYS | orjson.OPT_SERIALIZE_NUMPY,
    )
    tmp = DATA_FILE.with_suffix(".json.honors_tmp")
    tmp.write_bytes(new_raw)
    os.replace(str(tmp), str(DATA_FILE))
    print(f"写入: {DATA_FILE.name} {len(raw)/1024/1024:.1f}MB → {len(new_raw)/1024/1024:.1f}MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
