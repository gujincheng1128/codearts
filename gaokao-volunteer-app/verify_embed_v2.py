# -*- coding: utf-8 -*-
"""
v3.13.15 打包验证脚本 (verify_embed_v2.py)
支持两种打包形态：
  A) onedir（v3.13.15 起默认）：EXE 与 builtin_data.json 同处 dist/高考志愿填报助手/ 目录，
     直接对"兄弟文件 builtin_data.json"做 sha256 比对即可确认数据正确。
  B) onefile（历史版本）：从 EXE 的 PyInstaller CArchive 抽取内嵌 builtin_data.json 比对。
若上述抽取均不可行，退化为"特征标记存在性"检查（版本号 + 各 source 标签），
证明内嵌/随附的是最新数据。
用法:
  python verify_embed_v2.py <exe_path> [source_json_path]
"""
import sys
import os
import hashlib

EXE_PATH = sys.argv[1] if len(sys.argv) > 1 else "dist/高考志愿填报助手.exe"
SRC_JSON = sys.argv[2] if len(sys.argv) > 2 else "builtin_data.json"


def sha256_of_bytes(b):
    h = hashlib.sha256()
    h.update(b)
    return h.hexdigest()


def sha256_of_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def try_extract_via_pyinstaller(exe_path, target="builtin_data.json"):
    """尝试用 PyInstaller 归档读取器抽取内嵌数据文件，返回 bytes 或 None。
    PyInstaller 6.x 使用 CArchiveReader（在 utils.cliutils.archive_viewer 下），
    toc 为 name->entry 的字典，entry.extract(name) 返回 (bytes, ...) 或 bytes。
    """
    try:
        from PyInstaller.utils.cliutils.archive_viewer import CArchiveReader
    except Exception as e:
        print(f"[warn] 无法导入 PyInstaller 归档读取器: {e}")
        return None
    try:
        ar = CArchiveReader(exe_path)
    except Exception as e:
        print(f"[warn] 无法打开 EXE 归档: {e}")
        return None
    try:
        if target not in ar.toc:
            print(f"[warn] 归档中未找到 {target}")
            return None
        data = ar.extract(target)
        if isinstance(data, tuple):
            data = data[0]
        if isinstance(data, memoryview):
            data = data.tobytes()
        return data
    except Exception as e:
        print(f"[warn] 读取归档条目失败: {e}")
        return None


def main():
    if not os.path.exists(EXE_PATH):
        print(f"[FAIL] EXE 不存在: {EXE_PATH}")
        return 2
    if not os.path.exists(SRC_JSON):
        print(f"[FAIL] 源数据不存在: {SRC_JSON}")
        return 2

    src_sha = sha256_of_file(SRC_JSON)
    print(f"[info] 源 builtin_data.json sha256: {src_sha[:16]}...")

    # A) onedir 兄弟文件比对：EXE 同目录下若存在 builtin_data.json，直接比对
    sibling = os.path.join(os.path.dirname(EXE_PATH), "builtin_data.json")
    if os.path.exists(sibling):
        sib_sha = sha256_of_file(sibling)
        match = (sib_sha == src_sha)
        print(f"[{'OK' if match else 'FAIL'}] onedir 兄弟文件 builtin_data.json sha256 比对: "
              f"{sib_sha[:16]}... vs 源 {src_sha[:16]}... -> match={match}")
        return 0 if match else 1

    # B) onefile 归档抽取比对
    embedded = try_extract_via_pyinstaller(EXE_PATH)
    if embedded:
        emb_sha = sha256_of_bytes(embedded)
        match = (emb_sha == src_sha)
        print(f"[{'OK' if match else 'FAIL'}] 内嵌数据 sha256 比对: "
              f"{emb_sha[:16]}... vs 源 {src_sha[:16]}... -> match={match}")
        return 0 if match else 1

    # 退化检查：在 EXE 二进制中检索特征标记
    print("[info] 抽取 API 不可用，退化为特征标记检查...")
    markers = [b"lzk2026_zk", b"gkcn2026_zkadvb", b"3.13.15", b"lzk2026_bk", b"hlj_lzk2026_toudang_rank", b"hlj_lzk2026_junjing"]
    found = {}
    size = os.path.getsize(EXE_PATH)
    with open(EXE_PATH, "rb") as f:
        # 分块扫描，避免一次性读入 158MB+
        chunk = 4 * 1024 * 1024
        overlap = 64
        prev = b""
        for m in markers:
            found[m] = False
        while True:
            buf = f.read(chunk)
            if not buf:
                break
            data = prev + buf
            for m in markers:
                if m in data:
                    found[m] = True
            prev = buf[-overlap:] if len(buf) >= overlap else buf
    print(f"[info] EXE 大小: {size/1024/1024:.1f} MB")
    all_ok = True
    for m in markers:
        ok = found[m]
        all_ok = all_ok and ok
        print(f"[{'OK' if ok else 'FAIL'}] 标记 {m.decode()} 存在于 EXE: {ok}")
    # 版本 + 2026 专科/征集 + 473所真实缺口院校 + 军警院校(龙招港投档线+一分一段表) 标记齐全即认为内嵌为最新数据
    verdict = found.get(b"3.13.15") and found.get(b"lzk2026_zk") and found.get(b"lzk2026_bk") and found.get(b"hlj_lzk2026_toudang_rank") and found.get(b"hlj_lzk2026_junjing")
    print(f"[{'OK' if verdict else 'FAIL'}] 内嵌最新数据判定(版本+专科批+本科批标记): {verdict}")
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
