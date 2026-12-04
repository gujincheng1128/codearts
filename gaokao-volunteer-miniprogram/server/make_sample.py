"""从真实 235MB builtin_data.json 抽取「黑龙江」子集，生成开发用示例数据。

目的：
- 后端本地联调 / 云托管镜像内嵌一份可跑通 generate_plan 的示例数据，无需打包 235MB 主数据。
- 抽取保证 schema 与真实数据完全一致（直接取真实结构的子集），避免手写结构出错。

生产替换：部署时把 server/builtin_data.json 换成完整主数据，或挂载云托管持久化存储到
/app/builtin_data.json（引擎在 gaokao_app 包父目录自动查找该文件名）。
"""
from __future__ import annotations

import json
import os

SRC = r"D:/CodeArts/gz/gaokao-volunteer-app/.gaokao-volunteer/builtin_data.json"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "builtin_data.json")
PROV = "黑龙江"


def _pick(root: dict, prov: str) -> dict:
    if isinstance(root, dict):
        return {prov: root.get(prov, {})} if prov in root else {prov: {}}
    return {prov: {}}


def main() -> None:
    print("[1/4] 加载真实主数据(235MB)，请稍候...")
    with open(SRC, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    print("[2/4] 顶层键:", list(data.keys()))

    out: dict = {}

    # provinces：仅保留黑龙江
    if isinstance(data.get("provinces"), dict):
        out["provinces"] = {PROV: data["provinces"].get(PROV, {})}

    # 录取投档数据：major_toudang / toudang_groups / admission_plans 仅保留黑龙江
    out["major_toudang"] = _pick(data.get("major_toudang", {}), PROV)
    out["toudang_groups"] = _pick(data.get("toudang_groups", {}), PROV)
    out["admission_plans"] = _pick(data.get("admission_plans", {}), PROV)

    # 全局小字典全量保留（体积小、算法依赖）
    for k in ("score_thresholds", "iqr_thresholds", "inflation",
              "control_scores", "score_tables", "subject_major", "sample_data"):
        out[k] = data.get(k, {})

    # school_database：仅保留出现在黑龙江投档数据中的院校，缩小体积
    schools = data.get("school_database", {}).get("all", [])
    names: set[str] = set()
    for root in (out["major_toudang"].get(PROV, {}), out["toudang_groups"].get(PROV, {})):
        if not isinstance(root, dict):
            continue
        for _yr, yd in root.items():
            if not isinstance(yd, dict):
                continue
            for _cat, items in yd.items():
                if isinstance(items, list):
                    for it in items:
                        if isinstance(it, dict) and it.get("name"):
                            names.add(it["name"])
    out["school_database"] = {"all": [s for s in schools if s.get("name") in names]}
    print(f"[3/4] 黑龙江投档涉及院校 {len(names)} 所，school_database 精简至 {len(out['school_database']['all'])} 条")

    cnt = 0
    for root in (out["major_toudang"].get(PROV, {}), out["toudang_groups"].get(PROV, {})):
        if not isinstance(root, dict):
            continue
        for _yr, yd in root.items():
            if not isinstance(yd, dict):
                continue
            for _cat, items in yd.items():
                if isinstance(items, list):
                    cnt += len(items)
    print(f"      黑龙江投档记录共 {cnt} 条")

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    size = os.path.getsize(OUT)
    print(f"[4/4] 示例数据已写入: {OUT} ({size/1024/1024:.2f} MB)")


if __name__ == "__main__":
    main()
