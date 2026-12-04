# -*- coding: utf-8 -*-
"""看门狗补全判据回归测试（v3.13.76）。

本轮修掉两个会让补全「跑了等于没跑」的缺陷，全部离线、不触网、不读主数据：

A. **检查点假完成**：原实现无论本省有无数据都写 ``.crawl_2026_ckpt.txt``。
   实测后果：北京/天津/山西/内蒙古/浙江 5 省长期停留在「在检查点但 2026 数据
   为 0」，后续每轮整段跳过、永久漏跑且无任何提示。现判据为「本省至少成功
   取回过一条数据（tf > 0）或确有新增（prov_added > 0）」才写检查点。

B. **请求失败无上限重试**：``_fetch_all_provinces_crawl`` 原在 except 里
   ``continue`` 且无计数，网络长期不通会让补全线程永久卡在同一页——界面上
   显示「运行中」却零进展，看门狗也察觉不到（线程还活着）。现连续 3 次失败
   即放弃该科类，且因未取回数据而不写检查点，下次仍可重试。
"""


from gaokao_app.data_updater import DataUpdater


def _make_updater(tmp_path):
    u = DataUpdater()
    u._ckpt_path = tmp_path / ".crawl_2026_ckpt.txt"
    u._ckpt_done_path = tmp_path / ".crawl_2026_done"
    u._watchdog_poll_sec = 1
    return u


def _one_province(monkeypatch, u, name="测试省"):
    """把省份表缩到 1 个省，并屏蔽真实落盘。"""
    monkeypatch.setattr(u, "_fetch_all_provinces_table",
                        lambda: {"99": {"name": name, "cats": ["物理类"]}})
    monkeypatch.setattr(u, "_load_builtin_dict", lambda: {})
    monkeypatch.setattr(u, "_safe_save_builtin", lambda b: True)


class TestCkptOnlyOnSuccess:
    """A：检查点只在「确实跑通」时写入。"""

    def test_no_data_no_ckpt(self, tmp_path, monkeypatch):
        """请求全部失败/源侧无数据（tf=0 且 prov_added=0）→ 不得写检查点。"""
        u = _make_updater(tmp_path)
        _one_province(monkeypatch, u)
        monkeypatch.setattr(u, "_fetch_all_provinces_crawl",
                            lambda *a, **k: (1, 0, 0))
        res = u.run_2026_national_supplement_safe()
        assert res["new_items"] == 0
        assert not u._ckpt_path.exists(), \
            "未取回任何数据却写了检查点 → 该省将永久漏跑（假完成回归）"
        assert any("不写检查点" in ln for ln in u._watchdog_log_lines)

    def test_fetched_but_no_new_still_writes_ckpt(self, tmp_path, monkeypatch):
        """取回了数据但无新增（已覆盖）→ 算跑通，写检查点避免每轮空翻。"""
        u = _make_updater(tmp_path)
        _one_province(monkeypatch, u)
        monkeypatch.setattr(u, "_fetch_all_provinces_crawl",
                            lambda *a, **k: (1, 0, 20))
        u.run_2026_national_supplement_safe()
        assert u._ckpt_path.exists()
        assert "测试省" in u._ckpt_path.read_text(encoding="utf-8")

    def test_new_items_writes_ckpt(self, tmp_path, monkeypatch):
        u = _make_updater(tmp_path)
        _one_province(monkeypatch, u)
        monkeypatch.setattr(u, "_fetch_all_provinces_crawl",
                            lambda *a, **k: (1, 7, 30))
        res = u.run_2026_national_supplement_safe()
        assert res["new_items"] == 7
        assert u._ckpt_path.exists()

    def test_done_mark_written_after_full_pass(self, tmp_path, monkeypatch):
        """即便某省没数据，整轮跑完仍应写 done（避免看门狗无限重拉）。"""
        u = _make_updater(tmp_path)
        _one_province(monkeypatch, u)
        monkeypatch.setattr(u, "_fetch_all_provinces_crawl",
                            lambda *a, **k: (1, 0, 0))
        res = u.run_2026_national_supplement_safe()
        assert u._ckpt_done_path.exists()
        assert res["canceled"] is False

    def test_existing_2026_data_prejump_writes_ckpt(self, tmp_path, monkeypatch):
        """预跳分支：已有 2026 数据 → 直接写检查点（原行为保留）。"""
        u = _make_updater(tmp_path)
        monkeypatch.setattr(u, "_fetch_all_provinces_table",
                            lambda: {"99": {"name": "测试省", "cats": ["物理类"]}})
        monkeypatch.setattr(u, "_load_builtin_dict",
                            lambda: {"major_toudang": {"测试省": {"2026": {"物理类": [{"a": 1}]}}}})
        monkeypatch.setattr(u, "_safe_save_builtin", lambda b: True)
        called = []
        monkeypatch.setattr(u, "_fetch_all_provinces_crawl",
                            lambda *a, **k: (called.append(1), (0, 0, 0))[1])
        u.run_2026_national_supplement_safe()
        assert u._ckpt_path.exists()
        assert not called, "已有 2026 数据的省份不应再联网爬取"


class TestCrawlFailStreak:
    """B：连续请求失败必须有上限，不得无限重试同一页。"""

    def test_gives_up_after_three_failures(self, monkeypatch):
        import gaokao_app.data_updater_eol as eol

        u = DataUpdater()
        calls = {"n": 0}

        def _boom(*a, **k):
            calls["n"] += 1
            raise OSError("network down")

        monkeypatch.setattr(eol.urllib.request, "urlopen", _boom)
        monkeypatch.setattr(eol.time, "sleep", lambda s: None)
        # 隔离科类自适应探测：本次只验证「正式抓取的失败计数」，探测单独测
        monkeypatch.setattr(u, "_eol_probe_cat", lambda *a, **k: 1)

        idx, added, fetched = u._fetch_all_provinces_crawl(
            {}, [2026], {"name": "测试省", "cats": ["物理类"]}, "99", 0, 4)
        assert calls["n"] == 3, "连续失败未在 3 次后放弃（原实现无限重试同页）"
        assert (added, fetched) == (0, 0), "全失败时不应记任何取回量"

    def test_fail_counter_resets_after_success(self, monkeypatch):
        """失败一次后成功，计数必须归零，不得累计触发放弃。"""
        import gaokao_app.data_updater_eol as eol

        u = DataUpdater()
        seq = {"i": 0}

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b'{"code":"0000","data":{"item":[],"numFound":0}}'

        def _flaky(*a, **k):
            seq["i"] += 1
            if seq["i"] == 1:
                raise OSError("transient")
            return _Resp()

        monkeypatch.setattr(eol.urllib.request, "urlopen", _flaky)
        monkeypatch.setattr(eol.time, "sleep", lambda s: None)
        monkeypatch.setattr(u, "_eol_probe_cat", lambda *a, **k: 1)

        idx, added, fetched = u._fetch_all_provinces_crawl(
            {}, [2026], {"name": "测试省", "cats": ["物理类"]}, "99", 0, 4)
        assert seq["i"] == 2, "首次失败后应重试，成功即结束该科类"
        assert (added, fetched) == (0, 0)

    def test_success_path_counts_items(self, monkeypatch):
        """正常路径：解析出的记录应计入 fetched / added。"""
        import gaokao_app.data_updater_eol as eol

        u = DataUpdater()
        payload = ('{"code":"0000","data":{"numFound":1,"item":['
                   '{"name":"某大学","spname":"计算机","min":"600",'
                   '"min_section":"5000","local_batch_name":"本科批","sg_name":"（01）"}]}}')

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return payload.encode("utf-8")

        monkeypatch.setattr(eol.urllib.request, "urlopen", lambda *a, **k: _Resp())
        monkeypatch.setattr(eol.time, "sleep", lambda s: None)
        monkeypatch.setattr(u, "_eol_probe_cat", lambda *a, **k: 1)

        builtin = {}
        idx, added, fetched = u._fetch_all_provinces_crawl(
            builtin, [2026], {"name": "测试省", "cats": ["物理类"]}, "99", 0, 4)
        assert fetched == 1 and added == 1
        recs = builtin["major_toudang"]["测试省"]["2026"]["物理类"]
        assert recs[0]["name"] == "某大学"
        assert recs[0]["min"] == 600
        assert recs[0]["min_section"] == 5000
        assert recs[0]["group_name"] == "（01）"
        assert recs[0]["source"] == "gaokao.cn"

    def test_cancel_stops_loop(self, monkeypatch):
        """取消标记必须能中断科类循环（否则停止按钮无效）。"""
        import gaokao_app.data_updater_eol as eol

        u = DataUpdater()
        u._canceled = True
        seq = {"n": 0}

        def _count(*a, **k):
            seq["n"] += 1
            raise OSError("should not be called")

        monkeypatch.setattr(eol.urllib.request, "urlopen", _count)
        monkeypatch.setattr(eol.time, "sleep", lambda s: None)
        u._fetch_all_provinces_crawl(
            {}, [2026], {"name": "测试省", "cats": ["物理类"]}, "99", 0, 4)
        assert seq["n"] == 0, "已取消仍发起请求"
