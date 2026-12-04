# -*- coding: utf-8 -*-
"""只读：检测 DataUpdater 方法重名 / 跨组分 self 调用分布（为 Mixin 拆分做准备）。"""
import ast
import collections
import io
import os

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
SRC = os.path.join(ROOT, "gaokao_app", "data_updater.py")

# 分组规则：按方法名前缀/关键词划分归属
GROUPS = [
    ("core", None),
    ("net", ("_fetch_html", "_safe_json_get", "verify_with_gaokao_cn", "_convert_item",
             "_lookup_rank", "_dedup_items", "_stats_major_toudang", "_scan_webfetch_files",
             "_load_scores_file", "integrate_data", "_save_update_history", "get_update_history",
             "_get_existing_schools_by_year", "run_full_update", "_run_full_update_phase1",
             "_run_full_update_phase2", "_load_builtin_dict", "_load_builtin",
             "_load_json_cache", "_save_json_cache", "_load_probe_cache", "_save_probe_cache",
             "_load_crawl_cache", "_save_crawl_cache", "_safe_save_builtin",
             "_parse_score_value", "_parse_section_value", "_get_covered_schools",
             "_normalize_category", "_dedup_append", "_dedup_append_nested",
             "_merge_kzy_record", "_seed_dedup_caches", "_append_eol_special_mt",
             "_append_dedup_tg", "_count_school_levels", "_log_coverage",
             "_merge_crawl_to_builtin", "_count_coverage", "get_data_status",
             "__init__", "set_progress_callback", "_log", "cancel",
             "_rebuild_toudang_groups_from_mt")),
    ("kzy", ("_new_kzy_session", "_kzy_request", "_search_kzy_code_v2", "_decode_simple_font",
             "_parse_schscore_v2", "_probe_has_data_v2", "_crawl_school_v2",
             "fetch_kzhiyuan_supplement", "_kzy_supplement_step1", "_kzy_supplement_step2_step3",
             "_kzy_get_school_list", "fetch_all_provinces_kzy", "_kzy_national_province_table",
             "_kzy_national_ensure_province", "_kzy_national_crawl_province")),
    ("chsi", ("_search_chsi_school_id", "_fetch_chsi_school_scores", "_chsi_supp_build_uncovered",
              "_chsi_supp_merge_record", "fetch_chsi_supplement", "_chsi_login",
              "_chsi_fetch_scores", "_chsi_full_build_sdb", "_chsi_full_merge_record",
              "fetch_chsi_full")),
    ("gk100", ("_gk100_http_search_id", "_gk100_parse_score_number", "_gk100_parse_xuexiaofen",
               "fetch_gk100_playwright", "_gk100_collect_schools", "_gk100_step1_search",
               "_gk100_build_dedup", "_gk100_step2_loop", "_gk100_fetch_page",
               "_gk100_parse_table", "_gk100_normalize_name", "fetch_gk100_supplement",
               "fetch_gk100_national", "_gk100_national_config", "_gk100_national_crawl_province")),
    ("eol", ("fetch_eol_supplement", "_eol_supplement_step1_step2", "fetch_eol_national",
             "_eol_national_step1", "_eol_national_step2", "_eol_national_step3",
             "_fetch_eol_json_safe", "_fetch_eol_json", "_convert_eol_school_item",
             "_convert_eol_item", "_merge_eol_record", "fetch_eol_special_national",
             "_eol_special_config", "_eol_special_crawl_all", "fetch_all_provinces",
             "_fetch_all_provinces_table", "_fetch_all_provinces_crawl")),
    ("auto", ("run_auto_supplement", "_auto_supplement_prepare", "_auto_supplement_all_probed",
              "_auto_supplement_run_loop", "_auto_supplement_chsi_gk_followup",
              "_auto_supplement_stats")),
    ("watchdog", ("_wlog", "_read_ckpt", "_append_ckpt", "run_2026_national_supplement_safe",
                  "start_watchdog", "stop_watchdog", "_watchdog_loop")),
]

HELPERS = ("_norm_province_key", "_rec_eol_school_id", "_eol_url", "_eol_rate_limit_wait",
           "_eol_parse_score", "_eol_special_record", "_eol_school_record",
           "_collect_school_names", "_seed_mt_dedup")


def main():
    src = open(SRC, encoding="utf-8", errors="replace").read()
    tree = ast.parse(src)
    out = io.StringIO()
    cls = None
    funcs = collections.OrderedDict()
    for nd in tree.body:
        if isinstance(nd, ast.ClassDef) and nd.name == "DataUpdater":
            cls = nd
    names = collections.Counter()
    for x in cls.body:
        if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names[x.name] += 1
            funcs[x.name] = (x.lineno, x.end_lineno)
    dup = [k for k, v in names.items() if v > 1]
    out.write("方法总数 %d，唯一 %d，重名 %s\n\n" % (sum(names.values()), len(names), dup or "无"))

    assigned = {}
    for gname, members in GROUPS:
        if members is None:
            continue
        for m in members:
            assigned[m] = gname
    miss = [n for n in funcs if n not in assigned]
    out.write("未分组方法: %s\n\n" % (miss or "无"))

    # 每个方法内部引用的 self.xxx / 模块级名字，用于算跨组耦合
    allnames = set(funcs)
    helper_names = set(HELPERS)
    cnt = collections.defaultdict(lambda: collections.Counter())
    for name, (a, b) in funcs.items():
        g = assigned.get(name, "?")
        seg = ast.parse("if 1:\n" + "\n".join("    " + l for l in src.splitlines()[a - 1:b]))
        for sub in ast.walk(seg):
            if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) \
                    and sub.value.id == "self":
                callee = sub.attr
                if callee in allnames:
                    cnt[g][(callee, assigned.get(callee, "?"))] += 1
            elif isinstance(sub, ast.Name) and sub.id in helper_names:
                cnt[g][(sub.id, "helper")] += 1
    out.write("=== 各组跨组依赖 (调用方组 → 被调方组) ===\n")
    for g in ["net", "kzy", "chsi", "gk100", "eol", "auto", "watchdog"]:
        cc = collections.Counter()
        for (callee, cg), n in cnt[g].items():
            cc[(cg, callee)] += n
        ext = [(k, v) for k, v in cc.items() if k[0] != g]
        ext.sort(key=lambda x: -x[1])
        out.write("\n[%s] 外部依赖 top25:\n" % g)
        for (cg, callee), n in ext[:25]:
            out.write("   %-8s %-42s x%d\n" % (cg, callee, n))
    text = out.getvalue()
    open(os.path.join(ROOT, "_plan_out.txt"), "w", encoding="utf-8").write(text)
    print(text[:4000])


if __name__ == "__main__":
    main()
