# -*- coding: utf-8 -*-
"""看门狗进度只读探针：检查点/落点/进程/日志尾巴。"""
import os, sys, json, time, subprocess

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
CKPT = os.path.join(ROOT, ".crawl_2026_ckpt.txt")
DONE = os.path.join(ROOT, ".crawl_2026_done")
LAND = os.path.join(ROOT, ".gaokao-volunteer", "builtin_data.json")
CUR = os.path.join(ROOT, ".gaokao-volunteer", "_crawl_current.txt")
LOG = os.path.join(ROOT, ".gaokao-volunteer", "crawl_2026.log")
WDLOG = os.path.join(ROOT, ".gaokao-volunteer", "_watchdog_2026.log")


def tail(path, n=12):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        return "".join(lines[-n:])
    except Exception as e:
        return "(读取失败 %s)" % e


def main():
    out = []
    out.append("== 检查点 (已完成省份) ==")
    if os.path.exists(CKPT):
        txt = open(CKPT, "r", encoding="utf-8", errors="replace").read().strip()
        provs = [p for p in txt.replace("\n", ",").split(",") if p.strip()]
        out.append("已完成 %d 省: %s" % (len(provs), " ".join(provs)))
    else:
        out.append("(无检查点文件)")
    out.append("done 标记: %s" % ("有" if os.path.exists(DONE) else "无"))

    out.append("")
    out.append("== 当前正在爬 ==")
    out.append(tail(CUR, 5) if os.path.exists(CUR) else "(无 _crawl_current.txt)")

    out.append("")
    out.append("== 落点数据 ==")
    if os.path.exists(LAND):
        sz = os.path.getsize(LAND)
        mt = time.strftime("%H:%M:%S", time.localtime(os.path.getmtime(LAND)))
        out.append("大小 %.1f MB  最后写入 %s" % (sz / 1048576.0, mt))
    else:
        out.append("(落点不存在)")

    out.append("")
    out.append("== python 进程 ==")
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq python.exe", "/FO", "CSV"],
                           capture_output=True, timeout=20)
        txt = (r.stdout or b"").decode("gbk", "replace")
        c = txt.count("python.exe")
        out.append("python.exe 进程数: %d" % c)
        for ln in txt.strip().splitlines()[1:8]:
            out.append("  " + ln)
    except Exception as e:
        out.append("(tasklist 失败 %s)" % e)

    out.append("")
    out.append("== 爬取日志尾巴 ==")
    out.append(tail(LOG, 15) if os.path.exists(LOG) else "(无 crawl_2026.log)")

    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
