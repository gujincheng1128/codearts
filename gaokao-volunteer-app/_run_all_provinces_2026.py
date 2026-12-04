# -*- coding: utf-8 -*-
"""Round-3: 全国 2026 录取数据补全（28 个缺失省份），gaokao.cn score/special 公共 API。
黑龙江/河南/吉林已有 2026 数据会自动去重为 0，其余 28 省将被填充。
逐省写入，可续跑（靠 _safe_save_builtin 每省落盘）。
"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from gaokao_app.data_updater import DataUpdater

def log(m): print(f"[LOG] {m}", flush=True)
up = DataUpdater(log_callback=log)
res = up.fetch_all_provinces(years=[2026])
print("=== RESULT ===")
print(res)
