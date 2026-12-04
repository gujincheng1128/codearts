# -*- coding: utf-8 -*-
"""Round-3: 全国 2026 录取数据补全（28 个缺失省份），使用匿名 EOL 公共 API。
可断点续跑：进度存于 USER_DATA_DIR/probe_cache/eol_3step_progress.json。
"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from gaokao_app.data_updater import DataUpdater

def log(m): print(f"[LOG] {m}", flush=True)
up = DataUpdater(log_callback=log)
res = up.fetch_eol_national(years=[2026])
print("=== RESULT ===")
print(res)
