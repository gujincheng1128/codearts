# -*- coding: utf-8 -*-
"""Round-3 安全版：全国 2026 录取数据补全。
改进：每省完成后立即原子落盘到项目根 builtin_data.json（不再依赖 .gaokao-volunteer）；
try/finally 兜底保存；进程中断后重跑靠 dedup 续跑（已完成省 +0）。
"""
import sys, io, os, time, threading
# v3.13.75：原 `sys.stdout = io.TextIOWrapper(...)` 是「二次包装」写法 ——
# 被 import（或 stdout 已被包装）时会触发 ValueError: I/O operation on closed file。
# 改用幂等的 reconfigure，既不二次包装也不动 buffer 所有权。
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
DATA_FILE = os.path.join(ROOT, "builtin_data.json")
import orjson, json

from gaokao_app.data_updater import DataUpdater
import gaokao_app.data_updater as du

# 覆盖 save：同时写项目根（原子）
_orig_save = du.save_builtin_data
def _patched_save(data, compact=True):
    ok_user = _orig_save(data, compact=compact)  # USER_DATA_DIR
    # 直接原子写项目根
    try:
        tmp = DATA_FILE + ".tmp"
        with open(tmp, "wb") as f:
            f.write(orjson.dumps(data, option=orjson.OPT_SERIALIZE_NUMPY | orjson.OPT_NON_STR_KEYS))
        os.replace(tmp, DATA_FILE)
        print(f"[SAVE] 项目根 builtin_data.json 落盘成功", flush=True)
        return True
    except Exception as e:
        print(f"[SAVE-ERR] 项目根落盘失败: {e}", flush=True)
        return ok_user
du.save_builtin_data = _patched_save
du.DataUpdater._safe_save_builtin = lambda self, b: _patched_save(b, compact=True)

def log(m): print(f"[LOG] {m}", flush=True)

up = DataUpdater(log_callback=log)

# 加载项目根 builtin
builtin = up._load_builtin_dict()
if builtin is None:
    print("ERROR: 内置数据加载失败")
    raise SystemExit(1)

PROV = up._fetch_all_provinces_table()
years = [2026]
total_tasks = len(PROV) * len(years) * 2

# 断点续跑检查点：记录已完成省份，重跑时整段跳过（不调 API）
# v3.13.75：改用**带点**文件名，与软件内嵌看门狗 / 外部看门狗三方统一；
# 旧的无点文件若存在则一次性并入，并保留 .migrated 副本。
USER_DIR = os.path.join(ROOT, ".gaokao-volunteer")
os.makedirs(USER_DIR, exist_ok=True)
CKPT = os.path.join(USER_DIR, ".crawl_2026_ckpt.txt")
DONE_FILE = os.path.join(USER_DIR, ".crawl_2026_done")
PID_FILE = os.path.join(USER_DIR, ".crawl_2026.pid")
HB_FILE = os.path.join(USER_DIR, ".crawl_2026.heartbeat")
_LEGACY_CKPT = os.path.join(USER_DIR, "crawl_2026_ckpt.txt")

finished = set()
for _p in (CKPT, _LEGACY_CKPT):
    if os.path.exists(_p):
        try:
            finished |= {l.strip() for l in open(_p, encoding='utf-8', errors='replace') if l.strip()}
        except Exception:
            pass
if finished:
    with open(CKPT, 'w', encoding='utf-8') as f:      # 合并落盘，此后只认带点文件
        f.write("".join(n + "\n" for n in sorted(finished)))
    if os.path.exists(_LEGACY_CKPT):
        try:
            os.replace(_LEGACY_CKPT, _LEGACY_CKPT + ".migrated")
        except Exception:
            pass
log(f"检查点已完成省份: {sorted(finished) if finished else '无'}")

# ── 存活心跳（v3.13.75）──
# 外部看门狗原先靠 wmic 读命令行判断本进程是否存活，而 wmic 在 Win10/11 已被弃用、
# 且常被安全软件/策略拦截；解码失败时判据会恒为「已死」→ 每 60s 重拉一次，
# 多个进程并发写同一份 builtin_data.json。现改为本进程主动写心跳 + PID，
# 看门狗只读文件判断，零外部命令依赖，也不会被编码问题带偏。
_hb_stop = threading.Event()


def _heartbeat_loop():
    """每 30s 刷新一次心跳时间戳（单省抓取可能跑很久，不能只在省间刷）。"""
    while not _hb_stop.wait(30):
        try:
            with open(HB_FILE, 'w', encoding='utf-8') as f:
                f.write(str(int(time.time())))
        except Exception:
            pass


try:
    # 新任务开始：清掉上一轮的完成标记，否则看门狗会认为无事可做而不重拉
    if os.path.exists(DONE_FILE):
        os.remove(DONE_FILE)
    with open(PID_FILE, 'w', encoding='utf-8') as f:
        f.write(str(os.getpid()))
    with open(HB_FILE, 'w', encoding='utf-8') as f:
        f.write(str(int(time.time())))
except Exception:
    pass
threading.Thread(target=_heartbeat_loop, daemon=True).start()

def mark_finished(name):
    try:
        with open(CKPT, 'a', encoding='utf-8') as f:
            f.write(name + "\n")
    except Exception:
        pass

def save_root():
    try:
        tmp = DATA_FILE + ".tmp"
        with open(tmp, "wb") as f:
            f.write(orjson.dumps(builtin, option=orjson.OPT_SERIALIZE_NUMPY | orjson.OPT_NON_STR_KEYS))
        os.replace(tmp, DATA_FILE)
        print(f"[SAVE] 项目根 builtin_data.json 落盘成功", flush=True)
    except Exception as e:
        print(f"[SAVE-ERR] {e}", flush=True)

try:
    idx = 0
    for pid, pinfo in PROV.items():
        if up._canceled:
            break
        if pinfo['name'] in finished:
            log(f"{pinfo['name']} 检查点已完成, 跳过")
            continue
        # 预检：若该项目根已有非空的 2026 数据，整省跳过（避免对已覆盖省空翻 400 页）
        _mt = builtin.get('major_toudang', {}).get(pinfo['name'], {})
        if isinstance(_mt, dict) and _mt.get('2026'):
            _cnt = sum(len(v) for v in _mt['2026'].values() if isinstance(v, list))
            if _cnt > 0:
                log(f"{pinfo['name']} 已有 2026 数据({_cnt}条), 跳过")
                mark_finished(pinfo['name'])
                continue
        idx, added, tf = up._fetch_all_provinces_crawl(builtin, years, pinfo, pid, idx, total_tasks)
        mark_finished(pinfo['name'])
        if added > 0:
            log(f"{pinfo['name']} 2026 合计 +{added} 条 -> 落盘")
            save_root()
        else:
            log(f"{pinfo['name']} 2026 无新增(已覆盖或无可补) 跳过落盘")
    log("=== 全国爬取循环结束 ===")
    save_root()
    # v3.13.75：显式落完成标记，作为看门狗的主判据（日志标记会被历史内容干扰）
    try:
        with open(DONE_FILE, 'w', encoding='utf-8') as f:
            f.write('done')
    except Exception:
        pass
except Exception as e:
    log(f"!! 异常: {type(e).__name__}: {e}")
    save_root()
    raise
finally:
    save_root()
    # 收尾：停心跳并撤掉 pid/心跳文件。若因异常中断（未写 done），
    # 看门狗会据此判定「已死」并按检查点续跑 —— 正是期望行为。
    _hb_stop.set()
    for _f in (PID_FILE, HB_FILE):
        try:
            if os.path.exists(_f):
                os.remove(_f)
        except Exception:
            pass
print("=== DONE ===")
