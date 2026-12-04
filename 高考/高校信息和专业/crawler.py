import time
import json
import logging
import threading

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

import requests
from database import (
    clear_all_data, batch_insert_schools, batch_insert_majors,
    batch_insert_school_major, batch_insert_scores, clear_crawl_state,
    get_crawl_state, set_crawl_state
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36"
}

SCHOOL_CODE_URL = "https://static-data.gaokao.cn/www/2.0/school/school_code.json?a=www.gaokao.cn"
SCHOOL_INFO_TPL = "https://static-data.gaokao.cn/www/2.0/school/{}/info.json"
SPECIAL_INFO_TPL = "https://static-data.gaokao.cn/www/2.0/special/{}/info.json"
SCORE_URL_TPL = "https://static-data.gaokao.cn/www/2.0/schoolspecialscore/{}/{}/{}.json"

REQUEST_INTERVAL = 1.5
BATCH_SIZE = 50
SCORE_BATCH = 100
SCORE_PROVINCE_ID = 23
SCORE_YEARS = [2025, 2024, 2023, 2022, 2021]


class CrawlControl:
    def __init__(self):
        self._paused = False
        self._cancelled = False
        self._lock = threading.Lock()

    def pause(self):
        with self._lock:
            self._paused = True

    def resume(self):
        with self._lock:
            self._paused = False

    def cancel(self):
        with self._lock:
            self._cancelled = True
            self._paused = False

    @property
    def is_cancelled(self):
        with self._lock:
            return self._cancelled

    def wait_if_paused(self):
        while True:
            with self._lock:
                if self._cancelled:
                    return True
                if not self._paused:
                    return False
            time.sleep(0.1)


def fetch_json(url, retries=3):
    for attempt in range(retries):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            logger.warning(f"请求失败 [{attempt+1}/{retries}]: {url[:60]}... {e}")
            if attempt < retries - 1:
                time.sleep(2)
    return None


def parse_school_info(data):
    d = data.get("data", {})
    school_id = int(d.get("school_id", 0))
    if school_id == 0:
        return None
    tags = [label.get("name", "") for label in d.get("label_list", [])]
    return {
        "id": school_id,
        "name": d.get("name", ""),
        "city": d.get("city_name", ""),
        "level": d.get("level_name", ""),
        "type": d.get("type_name", ""),
        "nature": d.get("school_nature_name", ""),
        "belong": d.get("belong", ""),
        "tags": ",".join(tags),
        "founded_year": str(d.get("create_date", "")),
    }


def parse_special_info(data):
    d = data.get("data", {})
    sid = int(d.get("id", 0))
    if sid == 0:
        return None
    rate_str = d.get("rate", "50:50")
    parts = rate_str.split(":")
    male_ratio = float(parts[0]) / 100.0 if len(parts) == 2 else 0.5
    female_ratio = float(parts[1]) / 100.0 if len(parts) == 2 else 0.5
    salary = int(d.get("salaryavg", 0))
    return {
        "id": sid,
        "name": d.get("name", ""),
        "code": d.get("code", ""),
        "year": d.get("limit_year", ""),
        "degree": d.get("degree", ""),
        "salary": f"{salary}元/月" if salary else "",
        "category": d.get("type", ""),
        "male_ratio": male_ratio,
        "female_ratio": female_ratio,
    }


def crawl_data(progress_callback=None, status_callback=None, control=None, resume=False):
    def report(msg):
        logger.info(msg)
        if progress_callback:
            progress_callback(msg)

    def save_state(phase, **kwargs):
        set_crawl_state("phase", phase)
        for k, v in kwargs.items():
            set_crawl_state(k, str(v))
        if status_callback:
            payload = {"phase": phase}
            payload.update(kwargs)
            status_callback(payload)

    def wait_or_cancelled():
        if control:
            if control.is_cancelled:
                report("采集已取消")
                return True
            if control.wait_if_paused():
                report("采集已取消")
                return True
        return False

    # ── Resume detection ──
    if resume:
        phase = get_crawl_state("phase")
        if phase == "done":
            report("数据已完整采集，无需重复操作")
            return
        elif phase in ("schools", "specials", "scores"):
            label_map = {"schools": "院校", "specials": "专业", "scores": "录取分数"}
            report(f"检测到未完成的采集任务（阶段: {label_map.get(phase, phase)}），继续采集...")
        else:
            report("未检测到有效进度，重新开始")
            resume = False
            clear_all_data()
            clear_crawl_state()
    else:
        report("清空旧数据...")
        clear_all_data()
        clear_crawl_state()

    existing_phase = get_crawl_state("phase") if resume else ""
    need_school_phase = existing_phase not in ("specials", "scores")
    need_special_phase = existing_phase not in ("scores",)

    # Shared state for resume across phases
    school_id_list = []
    special_ids_set = set()
    school_fetched = school_errors = 0

    # ═══════════════════════════════════════════
    # PHASE 1+2: School list + school details
    # ═══════════════════════════════════════════
    if need_school_phase:
        report("步骤1/5: 拉取院校列表...")
        result = fetch_json(SCHOOL_CODE_URL)
        if not result or "data" not in result:
            report("错误: 无法获取院校列表")
            return
        school_id_list = sorted(set(
            int(info["school_id"]) for info in result["data"].values()
        ))
        report(f"共发现 {len(school_id_list)} 所院校")

        report("步骤2/5: 采集院校详情...")
        all_schools = []
        all_relations = []

        if resume and existing_phase == "schools":
            start_idx = int(get_crawl_state("school_last_idx") or "-1") + 1
            school_fetched = int(get_crawl_state("school_fetched") or "0")
            school_errors = int(get_crawl_state("school_errors") or "0")
            saved = get_crawl_state("special_ids_json")
            if saved:
                special_ids_set = set(json.loads(saved))
            report(f"从第 {start_idx+1} 所院校继续...")
        else:
            start_idx = 0
            school_fetched = 0
            school_errors = 0

        total = len(school_id_list)
        for idx in range(start_idx, total):
            if wait_or_cancelled():
                return

            sid = school_id_list[idx]
            report(f"  院校 {idx+1}/{total} (ID={sid})...")
            data = fetch_json(SCHOOL_INFO_TPL.format(sid))
            if not data:
                school_errors += 1
            else:
                school = parse_school_info(data)
                if school:
                    all_schools.append((
                        school["id"], school["name"], school["city"],
                        school["level"], school["type"], school["nature"],
                        school["belong"], school["tags"], school["founded_year"]
                    ))
                    school_fetched += 1
                    for sp in data.get("data", {}).get("special", []):
                        try:
                            sp_id = int(sp["special_id"])
                            special_ids_set.add(sp_id)
                            all_relations.append((school["id"], sp_id))
                        except (ValueError, KeyError):
                            pass
                else:
                    school_errors += 1

            if status_callback:
                status_callback({
                    "phase": "schools", "current": idx + 1,
                    "total": total, "fetched": school_fetched,
                    "errors": school_errors,
                })

            time.sleep(REQUEST_INTERVAL)

            if len(all_schools) >= BATCH_SIZE:
                batch_insert_schools(all_schools)
                batch_insert_school_major(all_relations)
                save_state("schools",
                    school_last_idx=idx, school_fetched=school_fetched,
                    school_errors=school_errors,
                    special_ids_json=json.dumps(sorted(special_ids_set)))
                report(f"  已写入 {len(all_schools)} 所院校, {len(all_relations)} 条关联")
                all_schools.clear()
                all_relations.clear()

        if all_schools:
            batch_insert_schools(all_schools)
            batch_insert_school_major(all_relations)
            last_idx = total - 1
        else:
            last_idx = max(start_idx - 1, total - 1) if total > 0 else -1

        save_state("specials",
            school_last_idx=last_idx, school_fetched=school_fetched,
            school_errors=school_errors,
            special_ids_json=json.dumps(sorted(special_ids_set)),
            special_total=len(special_ids_set))
        report(f"院校采集完成: 成功 {school_fetched}, 失败 {school_errors}")
        report(f"共涉及 {len(special_ids_set)} 个不同专业")

    elif existing_phase == "scores":
        school_fetched = int(get_crawl_state("school_fetched") or "0")
        school_errors = int(get_crawl_state("school_errors") or "0")
        special_ids_json = get_crawl_state("special_ids_json")
        if special_ids_json:
            special_ids_set = set(json.loads(special_ids_json))
        report("跳过院校和专业采集阶段，直接从录取分数阶段继续...")
    else:
        school_fetched = int(get_crawl_state("school_fetched") or "0")
        school_errors = int(get_crawl_state("school_errors") or "0")
        special_ids_json = get_crawl_state("special_ids_json")
        if special_ids_json:
            special_ids_set = set(json.loads(special_ids_json))
        report("跳过院校采集阶段，直接从专业阶段继续...")

    # ═══════════════════════════════════════════
    # PHASE 3: Special details
    # ═══════════════════════════════════════════
    if need_special_phase:
        special_ids = sorted(special_ids_set)
        if not special_ids:
            report("未发现专业数据，跳过专业采集")
        else:
            report("步骤3/5: 采集专业详情...")

            if resume and existing_phase == "specials":
                start_idx = int(get_crawl_state("special_last_idx") or "-1") + 1
                major_fetched = int(get_crawl_state("special_fetched") or "0")
                major_errors = int(get_crawl_state("special_errors") or "0")
                report(f"从第 {start_idx+1} 个专业继续...")
            else:
                start_idx = 0
                major_fetched = 0
                major_errors = 0

            all_majors = []
            major_total = len(special_ids)

            for idx in range(start_idx, major_total):
                if wait_or_cancelled():
                    return

                spid = special_ids[idx]
                report(f"  专业 {idx+1}/{major_total} (ID={spid})...")
                data = fetch_json(SPECIAL_INFO_TPL.format(spid))
                if not data:
                    major_errors += 1
                else:
                    major = parse_special_info(data)
                    if major:
                        all_majors.append((
                            major["id"], major["name"], major["code"],
                            major["year"], major["degree"], major["salary"],
                            major["category"], major["male_ratio"], major["female_ratio"]
                        ))
                        major_fetched += 1
                    else:
                        major_errors += 1

                if status_callback:
                    status_callback({
                        "phase": "specials", "current": idx + 1,
                        "total": major_total, "fetched": major_fetched,
                        "errors": major_errors,
                    })

                time.sleep(REQUEST_INTERVAL)

                if len(all_majors) >= BATCH_SIZE:
                    batch_insert_majors(all_majors)
                    save_state("specials",
                        special_last_idx=idx, special_fetched=major_fetched,
                        special_errors=major_errors)
                    report(f"  已写入 {len(all_majors)} 个专业")
                    all_majors.clear()

            if all_majors:
                batch_insert_majors(all_majors)

            save_state("scores",
                special_last_idx=major_total - 1 if major_total > 0 else 0,
                special_fetched=major_fetched,
                special_errors=major_errors)
            report(f"专业采集完成: 成功 {major_fetched}, 失败 {major_errors}")

    # ═══════════════════════════════════════════
    # PHASE 4: Admission scores (黑龙江)
    # ═══════════════════════════════════════════
    report("步骤4/5: 采集黑龙江省历年录取分数...")

    with __import__("database").get_db() as db:
        school_rows = db.execute("SELECT id FROM school ORDER BY id").fetchall()
    school_ids_for_score = [r["id"] for r in school_rows]

    if not school_ids_for_score:
        report("无院校数据，跳过录取分数")
        save_state("done")
        return

    score_pairs = [(sid, year) for sid in school_ids_for_score for year in SCORE_YEARS]
    score_total = len(score_pairs)
    report(f"共 {len(school_ids_for_score)} 所院校 × {len(SCORE_YEARS)} 年 = {score_total} 个请求")

    if resume and existing_phase == "scores":
        score_idx = int(get_crawl_state("score_idx") or "-1") + 1
        score_fetched = int(get_crawl_state("score_fetched") or "0")
        score_errors = int(get_crawl_state("score_errors") or "0")
        score_404 = int(get_crawl_state("score_404") or "0")
        score_items = int(get_crawl_state("score_items") or "0")
        report(f"从第 {score_idx+1}/{score_total} 个请求继续...")
    else:
        score_idx = 0
        score_fetched = score_errors = score_404 = score_items = 0

    all_scores = []

    for si in range(score_idx, score_total):
        if wait_or_cancelled():
            save_state("scores",
                score_idx=max(0, si - 1), score_fetched=score_fetched,
                score_errors=score_errors, score_404=score_404,
                score_items=score_items)
            return

        sid, year = score_pairs[si]
        sid_pos = next((i + 1 for i, s in enumerate(school_ids_for_score) if s == sid), 0)
        report(f"  请求 {si+1}/{score_total} (学校 {sid_pos}/{len(school_ids_for_score)}, {year}年, ID={sid})...")

        url = SCORE_URL_TPL.format(sid, year, SCORE_PROVINCE_ID)
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            if resp.status_code == 404:
                score_404 += 1
                time.sleep(REQUEST_INTERVAL)
                continue
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as e:
            score_errors += 1
            logger.warning(f"分数请求失败: {url[:60]}... {e}")
            time.sleep(REQUEST_INTERVAL)
            continue

        data_dict = data.get("data", {})
        pair_items = 0
        for major_info in data_dict.values():
            items = major_info.get("item", [])
            for item in items:
                try:
                    spid = int(item.get("special_id", 0))
                except (ValueError, TypeError):
                    continue
                if spid == 0:
                    continue
                all_scores.append((
                    sid, spid, year,
                    item.get("type") or "",
                    item.get("batch") or "",
                    item.get("sp_name") or "",
                    item.get("zslx_name") or "",
                    item.get("local_batch_name") or "",
                    item.get("min") or "",
                    item.get("max") or "",
                    item.get("average") or "",
                    item.get("min_section") or "",
                    item.get("lq_num") or "",
                    item.get("info") or "",
                    item.get("sg_name") or "",
                    item.get("sg_info") or "",
                ))
                pair_items += 1

        score_fetched += 1
        score_items += pair_items

        if status_callback:
            status_callback({
                "phase": "scores", "current": si + 1,
                "total": score_total, "fetched": score_fetched,
                "errors": score_errors, "items": score_items,
            })

        time.sleep(REQUEST_INTERVAL)

        if len(all_scores) >= SCORE_BATCH:
            batch_insert_scores(all_scores)
            report(f"  已写入 {len(all_scores)} 条录取分数")
            save_state("scores",
                score_idx=si, score_fetched=score_fetched,
                score_errors=score_errors, score_404=score_404,
                score_items=score_items)
            all_scores.clear()

    if all_scores:
        batch_insert_scores(all_scores)

    save_state("done",
        score_idx=score_total - 1, score_fetched=score_fetched,
        score_errors=score_errors, score_404=score_404,
        score_items=score_items)
    report(f"录取分数采集完成: 有数据 {score_fetched}, 无数据(404) {score_404}, 失败 {score_errors}")
    report(f"共写入 {score_items} 条录取分数记录")
    report("步骤5/5: 所有数据更新完成！")
