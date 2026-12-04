# -*- coding: utf-8 -*-
"""eol 科类名自适应纠正 —— 「整省静默返 0」缺陷回归测试（v3.13.76）。

背景（真事故）：``_fetch_all_provinces_table`` 里的科类名写死，而高考改革会让
科类名整体变更：

* 3+3 省份（北京/天津/上海/浙江/山东/海南）源侧只有「综合」；
* 2024/2025 起转 3+1+2 的省（河南/山西/内蒙古/四川/陕西/贵州/云南/甘肃/青海/宁夏）
  源侧已改叫「物理类/历史类」。

表里若仍写「理科/文科」或「物理类/历史类」，请求会返回 **numFound=0**，上层据此
判定「源侧无数据」→ 不写检查点、也不报错，**整省静默漏抓且无人察觉**。
实测 16 省中招（北京 1836 / 天津 1431 / 上海 521 / 浙江 10000 / 山东 10000 /
海南 1257 / 河南 4308 / 山西 2831 / 内蒙古 10000 / 四川 2790 / 陕西 1735 /
贵州 10000 / 云南 2046 / 甘肃 1835 / 青海 739 / 宁夏 933 条曾全部漏掉）。

修复：新增 ``_resolve_province_cats`` —— 首选科类为 0 时按 ``_CAT_SYSTEMS``
（综合 → 物理类 → 理科）依次回退试探，命中即采用。

全部离线、不触网、不读主数据。
"""
from gaokao_app.data_updater import DataUpdater


def _updater():
    u = DataUpdater()
    u._watchdog_poll_sec = 1
    return u


def _payload(name="某大学", cat_ignored=""):
    return ('{"code":"0000","data":{"numFound":1,"item":['
            '{"name":"%s","spname":"计算机","min":"600",'
            '"local_batch_name":"本科批"}]}}' % name)


class _Resp:
    def __init__(self, body):
        self._b = body.encode("utf-8")

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestResolveProvinceCats:
    """科类解析五分支。"""

    def test_preferred_has_data_keeps_cats(self, monkeypatch):
        u = _updater()
        seen = []

        def probe(pid, year, cat):
            seen.append(cat)
            return 5

        monkeypatch.setattr(u, "_eol_probe_cat", probe)
        cats, ok = u._resolve_province_cats("99", 2026, "测试省", ["物理类", "历史类"])
        assert ok is True and cats == ["物理类", "历史类"]
        assert seen == ["物理类"], "首选有数据时不得多发探测请求"

    def test_falls_back_to_zonghe(self, monkeypatch):
        """3+3 省份：表写物理类（返 0）→ 自动纠正为「综合」。"""
        u = _updater()
        msgs = []
        monkeypatch.setattr(u, "_log", msgs.append)
        monkeypatch.setattr(u, "_eol_probe_cat",
                            lambda pid, year, cat: 100 if cat == "综合" else 0)
        monkeypatch.setattr("gaokao_app.data_updater_eol.time.sleep", lambda s: None)
        cats, ok = u._resolve_province_cats("11", 2026, "北京", ["物理类", "历史类"])
        assert ok is True and cats == ["综合"]
        assert any("科类自动纠正" in m for m in msgs), \
            "纠正过程必须留痕（静默纠正会让人以为源侧真没数据）"

    def test_falls_back_to_wuli(self, monkeypatch):
        """转新高考省份：表写理科（返 0）→ 自动纠正为物理类/历史类。"""
        u = _updater()
        monkeypatch.setattr(u, "_eol_probe_cat",
                            lambda pid, year, cat: 8 if cat == "物理类" else 0)
        monkeypatch.setattr("gaokao_app.data_updater_eol.time.sleep", lambda s: None)
        cats, ok = u._resolve_province_cats("41", 2026, "河南", ["理科", "文科"])
        assert ok is True and cats == ["物理类", "历史类"]

    def test_all_empty_means_no_data(self, monkeypatch):
        u = _updater()
        monkeypatch.setattr(u, "_eol_probe_cat", lambda pid, year, cat: 0)
        monkeypatch.setattr("gaokao_app.data_updater_eol.time.sleep", lambda s: None)
        cats, ok = u._resolve_province_cats("99", 2026, "测试省", ["理科", "文科"])
        assert ok is False, "三种体系全 0 时才算源侧无数据"
        assert cats == ["理科", "文科"], "无数据时应保持原值（调用方据此跳过）"

    def test_probe_failure_not_treated_as_empty(self, monkeypatch):
        """★ 探测失败(-1) 绝不能等同于「无数据」，否则网络抖动会静默漏抓整省。"""
        u = _updater()
        monkeypatch.setattr(u, "_eol_probe_cat", lambda pid, year, cat: -1)
        cats, ok = u._resolve_province_cats("99", 2026, "测试省", ["物理类", "历史类"])
        assert ok is True and cats == ["物理类", "历史类"]

    def test_returns_copy_not_same_object(self, monkeypatch):
        u = _updater()
        monkeypatch.setattr(u, "_eol_probe_cat", lambda pid, year, cat: 3)
        src = ["物理类", "历史类"]
        cats, _ = u._resolve_province_cats("99", 2026, "测试省", src)
        assert cats == src and cats is not src, "不得把省份表里的列表对象直接暴露出去"


class TestCrawlUsesResolvedCats:
    """爬取层必须真的用纠正后的科类。"""

    def _patch_net(self, monkeypatch, u, body):
        import gaokao_app.data_updater_eol as eol
        monkeypatch.setattr(eol.urllib.request, "urlopen", lambda *a, **k: _Resp(body))
        monkeypatch.setattr(eol.time, "sleep", lambda s: None)

    def test_records_land_in_corrected_category(self, monkeypatch):
        u = _updater()
        monkeypatch.setattr(u, "_eol_probe_cat",
                            lambda pid, year, cat: 1 if cat == "综合" else 0)
        self._patch_net(monkeypatch, u, _payload())
        builtin = {}
        _, added, fetched = u._fetch_all_provinces_crawl(
            builtin, [2026], {"name": "北京", "cats": ["物理类", "历史类"]}, "11", 0, 2)
        assert added == 1 and fetched == 1
        assert "综合" in builtin["major_toudang"]["北京"]["2026"], \
            "纠正后的科类未生效 —— 数据仍会落到错误的 category 上"
        rec = builtin["major_toudang"]["北京"]["2026"]["综合"][0]
        assert rec["category"] == "综合" and rec["local_type_name"] == "综合"

    def test_no_data_skips_all_requests(self, monkeypatch):
        """源侧确无数据 → 不得再发正式抓取请求，也不产生任何条目。"""
        u = _updater()
        monkeypatch.setattr(u, "_eol_probe_cat", lambda pid, year, cat: 0)
        monkeypatch.setattr("gaokao_app.data_updater_eol.time.sleep", lambda s: None)
        hits = []
        import gaokao_app.data_updater_eol as eol
        monkeypatch.setattr(eol.urllib.request, "urlopen", lambda *a, **k: hits.append(1))
        builtin = {}
        _, added, fetched = u._fetch_all_provinces_crawl(
            builtin, [2026], {"name": "测试省", "cats": ["理科", "文科"]}, "99", 0, 2)
        assert (added, fetched) == (0, 0)
        assert not hits, "已判定源侧无数据，却仍发起正式抓取"

    def test_cancel_skips_probe(self, monkeypatch):
        """取消后连探测请求都不该发（原实现会在取消态下继续联网）。"""
        u = _updater()
        u._canceled = True
        n = []
        monkeypatch.setattr(u, "_eol_probe_cat", lambda pid, year, cat: n.append(1) or 1)
        import gaokao_app.data_updater_eol as eol
        monkeypatch.setattr(eol.urllib.request, "urlopen", lambda *a, **k: n.append(2))
        monkeypatch.setattr(eol.time, "sleep", lambda s: None)
        u._fetch_all_provinces_crawl(
            {}, [2026], {"name": "测试省", "cats": ["物理类"]}, "99", 0, 2)
        assert not n


class TestTotalTasksCountsCats:
    """任务总数必须按各省实际科类数求和（3+3 省只有 1 个科类）。"""

    def test_total_tasks_sum_of_cats(self, tmp_path, monkeypatch):
        u = _updater()
        u._ckpt_path = tmp_path / ".ck"
        u._ckpt_done_path = tmp_path / ".done"
        monkeypatch.setattr(u, "_fetch_all_provinces_table", lambda: {
            "11": {"name": "甲省", "cats": ["综合"]},
            "12": {"name": "乙省", "cats": ["物理类", "历史类"]},
        })
        monkeypatch.setattr(u, "_load_builtin_dict", lambda: {})
        monkeypatch.setattr(u, "_safe_save_builtin", lambda b: True)
        seen = {}

        def fake_crawl(builtin, years, pinfo, pid, task_idx, total_tasks):
            seen["total"] = total_tasks
            seen.setdefault("pinfos", []).append(pinfo)
            return task_idx + len(pinfo["cats"]), 0, 0

        monkeypatch.setattr(u, "_fetch_all_provinces_crawl", fake_crawl)
        u.run_2026_national_supplement_safe()
        assert seen["total"] == 3, "硬编码 ×2 会让进度虚高（应为 1+2=3 而非 2×2=4）"
        # 科类解析发生在 crawl 内部（需要联网探测），watchdog 只负责传原始表
        assert [p["cats"] for p in seen["pinfos"]] == [["综合"], ["物理类", "历史类"]], \
            "省份表应已修正（3+3 省为「综合」，新高考省为物理类/历史类）"
