# -*- coding: utf-8 -*-
"""把补全产物合并进根主数据（v3.13.76）。

前置：先跑 ``_wd_merge_check.py`` 并确认结论为「可安全合并」。

设计取舍：
  * **字节级搬运**，不做二次序列化 —— 补全落盘已是 orjson 紧凑格式
    （``OPT_NON_STR_KEYS``，无缩进），若改用 json.dump 默认分隔符会让 57 万+
    条记录虚胖十余 MB（v3.13.68 实测 15.4MB）。
  * 合并前把当前根主数据硬链接备份为 ``builtin_data_before_merge_<日期>.json``
    （同分区零拷贝，且因写入走 ``os.replace`` 而不会连带修改基线）。
  * 保留补全落点文件不动，作为第二副本。

用法：
    python _wd_merge_apply.py            # dry-run（默认）
    python _wd_merge_apply.py --apply    # 实际写入
"""
import datetime
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
CUR = os.path.join(ROOT, "builtin_data.json")
NEW = os.path.join(ROOT, ".gaokao-volunteer", "builtin_data.json")
AUTHORITY = os.path.join(ROOT, "gaokao_app", "config_paths.py")


def human(n):
    return f"{n/1048576:.1f} MB"


def authority_version():
    """从权威源 ``gaokao_app/config_paths.py`` 读当前版本号。"""
    with open(AUTHORITY, encoding="utf-8") as f:
        src = f.read()
    m = re.search(r'__version__\s*=\s*"(\d+\.\d+\.\d+)"', src)
    return m.group(1) if m else None


def sync_landing_version():
    """把落点副本的 ``version`` 对齐到权威版本，返回 (旧值, 新值)。

    为什么必须做：合并是**字节级搬运**（落点整份覆盖根），而 ``_bump_all_versions``
    在合并**之后**才执行，落点因此长期滞后一个版本。若不同步，二次合并会把根数据
    的版本号**回写旧值**（v3.13.77 实测踩到）。此处按字节精确替换，故必须校验
    ``"version":"x.y.z"`` 在全文**唯一**，否则拒绝改动。
    """
    want = authority_version()
    if not want:
        return None
    with open(NEW, "rb") as f:
        raw = f.read()
    m = re.search(rb'"version"\s*:\s*"([^"]{1,20})"', raw)
    if not m:
        return None
    have = m.group(1).decode()
    if have == want:
        return (have, have)
    if raw.count(b'"version"') != 1:
        print(f"  ⚠️ 主数据中 version 键不唯一（{raw.count(b'"version"')} 处），"
              f"拒绝字节替换；请先跑 _bump_all_versions.py --apply")
        return (have, have)
    old = m.group(0)
    new = b'"version":"' + want.encode() + b'"'
    raw = raw.replace(old, new)
    tmp = NEW + ".ver.tmp"
    with open(tmp, "wb") as f:
        f.write(raw)
    os.replace(tmp, NEW)
    return (have, want)


def main():
    apply = "--apply" in sys.argv
    if not os.path.exists(NEW):
        print(f"❌ 补全产物不存在: {NEW}")
        return 2
    if not os.path.exists(CUR):
        print(f"❌ 根主数据不存在: {CUR}")
        return 2

    # 先把落点副本的 version 对齐权威版本，避免字节搬运把根数据版本号回写旧值。
    # 仅在 --apply 时真改；dry-run 只报告。
    if apply:
        sync = sync_landing_version()
        if sync and sync[0] != sync[1]:
            print(f"落点版本已同步: {sync[0]} -> {sync[1]}")
    else:
        want = authority_version()
        with open(NEW, "rb") as f:
            m = re.search(rb'"version"\s*:\s*"([^"]{1,20})"', f.read(4096))
        have = m.group(1).decode() if m else "?"
        print(f"落点 version={have}  权威 version={want}"
              f"{'  （一致）' if have == want else '  ← --apply 时自动同步'}")

    with open(NEW, "rb") as f:
        new_raw = f.read()
    with open(CUR, "rb") as f:
        cur_raw = f.read()

    print(f"补全产物 : {human(len(new_raw))}")
    print(f"根主数据 : {human(len(cur_raw))}")
    if new_raw == cur_raw:
        print("两者字节完全相同 —— 补全无新增，无需合并")
        return 0

    # 紧凑性自检：orjson 紧凑写不含「\n  」缩进片段；若含则说明格式不对，拒绝搬运
    if b'\n  "' in new_raw[:4096]:
        print("❌ 产物疑似带缩进（非紧凑写），拒绝字节搬运以免虚胖")
        return 3

    ts = datetime.datetime.now().strftime("%Y%m%d")
    bak = os.path.join(ROOT, f"builtin_data_before_merge_{ts}.json")
    if apply:
        if not os.path.exists(bak):
            try:
                os.link(CUR, bak)
                print(f"基线已建(硬链接): {bak}")
            except OSError:
                shutil.copy2(CUR, bak)
                print(f"基线已建(复制): {bak}")
        tmp = CUR + ".tmp"
        with open(tmp, "wb") as f:
            f.write(new_raw)
        os.replace(tmp, CUR)
        # 回读校验：必须与产物字节一致
        with open(CUR, "rb") as f:
            back = f.read()
        if back != new_raw:
            print("❌ 写入后回读与产物不一致！")
            return 4
        print(f"✅ 已合并写入 {CUR}（{human(len(back))}），回读校验一致")
        print(f"   基线备份: {bak}")
        print(f"   补全产物保留: {NEW}")
    else:
        print(f"[dry-run] 将把产物字节写入 {CUR}")
        print(f"[dry-run] 将先备份基线为 {bak}")
        print(f"[dry-run] 净增 {len(new_raw) - len(cur_raw):+,} 字节")
        print("加 --apply 实际执行")
    return 0


if __name__ == "__main__":
    sys.exit(main())
