"""
生成《高考志愿填报助手 · 数据补全通报》markdown。
读取 merge_all() 产出的 hlj_eol_v2_report.json 与当前 builtin_data.json,
输出人类可读的 通报文档(版本号从 config_paths 读取)。
"""
import json
import sys
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).parent
REPORT = BASE_DIR / 'hlj_eol_v2_report.json'
BUILTIN = BASE_DIR / 'builtin_data.json'
sys.path.insert(0, str(BASE_DIR))
from gaokao_app.config_paths import __version__  # noqa: E402


def stats_mt(mt):
    total = 0
    schools = set()
    with_rank = 0
    estimated = 0
    by_yc = {}
    for year, yd in mt.items():
        if not isinstance(yd, dict):
            continue
        for cat, items in yd.items():
            if not isinstance(items, list):
                continue
            n = len(items)
            total += n
            by_yc[f'{year}_{cat}'] = n
            for it in items:
                if isinstance(it, dict):
                    schools.add(it.get('name', ''))
                    if it.get('min_section') not in (None, '', 0):
                        with_rank += 1
                    if it.get('is_estimated'):
                        estimated += 1
    return {'total': total, 'schools': len(schools),
            'with_rank': with_rank, 'estimated': estimated, 'by_yc': by_yc}


def main():
    if not REPORT.exists():
        print('hlj_eol_v2_report.json 不存在, 请先运行 crawl+merge')
        return
    rep = json.loads(REPORT.read_text(encoding='utf-8'))
    with open(BUILTIN, 'r', encoding='utf-8') as f:
        builtin = json.load(f)
    mt = builtin.get('major_toudang', {}).get('黑龙江', {})
    cur = stats_mt(mt)

    before = rep.get('before', {})
    after = rep.get('after', {})
    added = rep.get('added_total', 0)
    upgraded = rep.get('upgraded_total', 0)
    schools = rep.get('upgraded_schools', 0)
    delta = rep.get('delta_by_yc', {})

    lines = []
    lines.append(f'# 高考志愿填报助手 · 黑龙江录取数据联网补全通报')
    lines.append('')
    lines.append(f'> 版本：**v{__version__}**（软件/数据修改后版本号顺次递增）')
    lines.append(f'> 生成时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    lines.append(f'> 数据源：`api.eol.cn`（gaokao.cn / 掌上高考 同源后端）')
    lines.append(f'> 补全省份：**黑龙江**（province_id=23）')
    lines.append('')
    lines.append('---')
    lines.append('')
    lines.append('## 一、本轮补全概述')
    lines.append('')
    lines.append(f'- 抓取年份：2021 / 2022 / 2023 / 2024 / 2025 / 2026（2020 经实测 eol 后端无数据，保持原有估算）。')
    lines.append(f'- 合并策略：**按专业精确升级（零数据丢失）**——仅当 eol 真实条目精确匹配既有估算条目的 `(校名, 专业名, 批次)` 时就地替换为真实值；无匹配的 eol 真实条目作为新增真实条目追加；未覆盖的估算条目全部保留。')
    lines.append(f'- 安全阀：录取最低分超出黑龙江满分 `[0,750]` 的脏值已跳过，不写入。')
    lines.append(f'- 本轮新增真实记录 **{added}** 条；将估算值升级为真实值 **{upgraded}** 条；涉及院校约 **{schools}** 所。')
    lines.append('')
    lines.append('## 二、补全前后对比（major_toudang[黑龙江]）')
    lines.append('')
    lines.append('| 指标 | 补全前 | 补全后 | 变化 |')
    lines.append('|---|---|---|---|')
    lines.append(f'| 总记录数 | {before.get("total","?")} | {after.get("total","?")} | +{after.get("total",0)-before.get("total",0)} |')
    lines.append(f'| 院校数 | {before.get("schools","?")} | {after.get("schools","?")} | +{after.get("schools",0)-before.get("schools",0)} |')
    lines.append(f'| 含位次记录 | {before.get("with_rank","?")} | {after.get("with_rank","?")} | +{after.get("with_rank",0)-before.get("with_rank",0)} |')
    lines.append(f'| 估算记录 | {before.get("estimated","?")} | {after.get("estimated","?")} | {after.get("estimated",0)-before.get("estimated",0)} |')
    lines.append('')
    lines.append('> 估算记录下降 = 越多院校/专业从"估算位次"升级为"gaokao.cn 真实位次"，数据可信度提升。')
    lines.append('')
    lines.append('## 三、各年·各学科 增量明细')
    lines.append('')
    if delta:
        lines.append('| 年份_科类 | 补全前 | 补全后 | 增量 |')
        lines.append('|---|---|---|---|')
        for k in sorted(delta.keys()):
            d = delta[k]
            lines.append(f'| {k} | {d["before"]} | {d["after"]} | +{d["delta"]} |')
    else:
        lines.append('（本轮未产生分年科类增量，详见下方"已知限制"。）')
    lines.append('')
    lines.append('## 四、当前数据全貌（黑龙江）')
    lines.append('')
    lines.append(f'- 总记录数：**{cur["total"]}** 条')
    lines.append(f'- 覆盖院校：**{cur["schools"]}** 所')
    lines.append(f'- 含位次记录：**{cur["with_rank"]}** 条')
    lines.append(f'- 仍为估算的记录：**{cur["estimated"]}** 条')
    lines.append('')
    lines.append('## 五、已知限制与说明')
    lines.append('')
    lines.append('- **eol API 限流**：gaokao.cn 后端对高频请求实施间歇性限流，深层页（如 2025 的 p3–p5）会瞬时返回空响应。本脚本已采用"跳过空页继续 + 末年尾回补"策略最大化抓取，极少数被持续限流的页可能暂缺（后续重跑可补回）。')
    lines.append('- **2020 年无数据**：eol 后端 2020 年无录取分数接口数据，该年仍维持原有估算值。')
    lines.append('- **单年上限**：eol 接口 `numFound` 被服务端钉在 10000、单页最大 20 条，且单年实际可达约 6000–8000 条；已尽力抓取至真实末页。')
    lines.append('- **零数据丢失**：合并仅升级/新增真实值，绝不删除既有记录；应用原有来自 kzhiyuan.com 的完整真实数据不受影响。')
    lines.append('')
    lines.append('---')
    lines.append('')
    lines.append(f'*本通报由 `gen_report.py` 依据 `hlj_eol_v2_report.json` 自动生成，对应交付版本 v{__version__}。*')

    out = BASE_DIR / f'高考志愿填报助手_数据补全通报_v{__version__}.md'
    out.write_text('\n'.join(lines), encoding='utf-8')
    print(f'通报已生成: {out} ({len(lines)} 行)')


if __name__ == '__main__':
    main()
