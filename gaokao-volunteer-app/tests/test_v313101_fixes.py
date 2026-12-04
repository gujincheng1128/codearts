# -*- coding: utf-8 -*-
"""v3.13.101 遗留问题修复防回归测试。

本轮修复项（详见 dist/高考志愿填报助手_v3.13.101_改动说明.md）：
  1. AST 守卫升级块级判定（PEP 3110：except as e 块结束后 e 被删除）
  2. GUI 事件重入（架构级）：生成方案移后台线程 + 进度弹窗删除 self.update()
  3. 导入/手动录入/更新历史按钮死代码接线 + _on_import 数据一致性
  4. score_tables 双格式统一为 dict（写入路径 + 存量迁移）
  5. 手机端 App 规划文档（HarmonyOS/Flutter）

注意：conftest 的禁网 fixture 会在测试运行前替换 socket.socket；
涉及 requests/urllib/crawl 模块的导入必须放在模块顶层（收集阶段）。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "gaokao_app"

# 涉及爬虫的模块导入放模块顶层（禁网 fixture 生效前完成收集）
from gaokao_app import crawl_score_tables, crawl_score_tables_eol
from gaokao_app.data_updater import DataUpdater
from gaokao_app.data_loader import _empty_data
from gaokao_app.engine import GaokaoEngine


def _make_app():
    """构造不启动 Tk 主循环的 GUI 实例（mock 根窗口，与 test_refactor_v31316 同模式）。"""
    with patch("gaokao_app.gui.ctk.CTk") as MockCTk:
        MockCTk.return_value = MagicMock()
        from gaokao_app.gui import GaokaoApp
        return GaokaoApp(GaokaoEngine(_empty_data()), _empty_data())


def _attach_mock(app, name):
    widget = MagicMock()
    widget.winfo_exists.return_value = True
    setattr(app, name, widget)
    return widget


# ────────────── 1. AST 守卫块级判定 ──────────────

class TestGuardBlockLevel:
    """守卫升级后对项目自身文件仍零误报（冒烟）；判据敏感度由
    tests/test_no_unbound_exception_var_v3.py 的合成源码用例锁定。"""

    def test_project_files_clean(self):
        from tests.test_no_unbound_exception_var_v3 import _find_unbound_e
        for path in sorted(APP.glob("*.py")):
            bad = _find_unbound_e(path)
            assert not bad, f"{path.name}: {bad}"


# ────────────── 2. GUI 事件重入（架构级） ──────────────
# 说明：本组用静态守卫（源码/AST 断言）锁定线程化改造语义。
# 行为测试（构造 GaokaoApp 实例）在 mock/真实 Tk 交叉环境下属性解析
# 会落入 tkinter Misc.__getattr__ 兜底（tkapp 无业务方法 → AttributeError），
# 不可靠，故不采用；线程化路径的手工验证由打包后启动实测覆盖。

class TestGenerateWorkerThreading:
    """生成方案必须移到后台线程，主线程不再 self.update() pump 事件队列。"""

    def test_worker_and_done_methods_exist(self):
        from gaokao_app.gui import GaokaoApp
        assert hasattr(GaokaoApp, "_generate_worker")
        assert hasattr(GaokaoApp, "_on_generate_done")

    def test_no_self_update_in_progress_methods(self):
        """update_progress / add_log 方法体不得含 self.update()（重入窗口已消除）。"""
        import ast
        src = (APP / "gui.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            if fn.name in ("update_progress", "add_log"):
                calls = [n for n in ast.walk(fn)
                         if isinstance(n, ast.Call)
                         and isinstance(n.func, ast.Attribute)
                         and n.func.attr == "update"
                         and isinstance(n.func.value, ast.Name)
                         and n.func.value.id == "self"]
                assert not calls, f"{fn.name} 仍含 self.update()（事件重入回归）"

    def test_on_generate_dispatches_worker_thread(self):
        """_on_generate 必须启动 _generate_worker 后台线程并管理运行标志。"""
        src = (APP / "gui.py").read_text(encoding="utf-8")
        assert "threading.Thread(" in src
        assert "target=self._generate_worker" in src, \
            "_on_generate 必须把引擎生成派发到后台线程（事件重入回归）"
        assert "_generating_worker_running" in src, \
            "必须用运行标志区分「校验失败立即恢复按钮」与「生成中等待渲染恢复」"

    def test_sync_engine_entrypoint_removed(self):
        """旧同步入口 _on_generate_run_engine（含 self.update() 重入点）必须已删除。"""
        src = (APP / "gui.py").read_text(encoding="utf-8")
        assert "def _on_generate_run_engine" not in src, \
            "旧同步生成入口仍在（self.update() 重入点回归）"

    def test_worker_thread_never_touches_tk_objects(self):
        """_generate_worker（工作线程）不得触碰 Tk/控件对象（Tk 单线程模型）。"""
        import ast
        src = (APP / "gui.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name == "_generate_worker")
        banned = {"pack", "grid", "configure", "destroy", "insert", "set", "get"}
        bad = [n.func.attr for n in ast.walk(fn)
               if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and n.func.attr in banned]
        assert not bad, f"_generate_worker 内出现 Tk 方法调用: {bad}"


# ────────────── 3. 导入按钮死代码接线 + 数据一致性 ──────────────

class TestDataManagementButtonsWired:
    """导入数据/手动录入/更新历史按钮必须挂到命令（修复前全部不可达）。"""

    def test_three_buttons_bound(self):
        src = (APP / "gui.py").read_text(encoding="utf-8")
        # 第三行按钮组必须存在且三个 command 都绑定
        assert '"导入数据"' in src and '"手动录入"' in src and '"更新历史"' in src
        assert "self._on_import" in src
        assert "self._on_manual_add" in src
        assert "self._on_show_update_history" in src

    def test_on_import_syncs_engine_data(self):
        """导入成功后必须 reload_data + 重绘统计（对齐 _on_manual_saved 模式）。

        旧写法只更新状态栏：engine 侧已清缓存但 GUI 的 builtin_data 与
        统计区不刷新，导入数据在下一次生成方案前对用户不可感知。
        """
        import ast
        src = (APP / "gui.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name == "_on_import")
        body_src = ast.get_source_segment(src, fn) or ""
        assert "reload_data()" in body_src, "_on_import 成功分支缺少 reload_data（数据一致性回归）"
        assert "_render_data_stats()" in body_src, "_on_import 成功分支缺少统计重绘"
        assert "self.builtin_data = self.engine.builtin_data" in body_src, \
            "_on_import 成功分支必须同步 GUI 侧 builtin_data"

    def test_on_show_update_history_opens_dialog(self):
        src = (APP / "gui.py").read_text(encoding="utf-8")
        fn_seg = src[src.index("def _on_show_update_history"):]
        fn_seg = fn_seg[:fn_seg.index("\n    def ", 1) if "\n    def " in fn_seg else len(fn_seg)]
        assert "UpdateHistoryDialog(self" in fn_seg, "更新历史弹窗未接线"
        assert "get_update_history()" in fn_seg, "历史数据来源缺失"


# ────────────── 4. score_tables 双格式统一（dict） ──────────────

class TestScoreTablesUnified:
    """全库 score_tables 槽位统一为 dict；两 merge 互不冲突。"""

    def test_builtin_data_no_list_slots(self):
        """存量 builtin_data.json 的 score_tables 不得再有 list 槽位。"""
        import orjson
        with open(ROOT / "builtin_data.json", "rb") as f:
            data = orjson.loads(f.read())
        st = data.get("score_tables", {})
        lists = [(p, y, c) for p, ys in st.items() if isinstance(ys, dict)
                 for y, cs in ys.items() if isinstance(cs, dict)
                 for c, t in cs.items() if isinstance(t, list)]
        assert lists == [], f"仍存在 list 槽位: {lists[:3]}"

    def test_local_merge_writes_dict(self):
        """crawl_score_tables.merge 必须写 dict 槽位（修复前写 list）。"""
        builtin = {"score_tables": {}}
        results = {"year": 2030, "provinces": {"测试省": {"categories": {
            "物理类": [{"score": 600, "count": 10}, {"score": 590, "count": 20}]}}}}
        # 签名：merge_to_builtin_data(results, builtin_data)
        out = crawl_score_tables.merge_to_builtin_data(results, builtin)
        slot = out["score_tables"]["测试省"]["2030"]["物理类"]
        assert isinstance(slot, dict)
        assert slot == {"600": 10, "590": 20}

    def test_eol_merge_writes_dict(self):
        """crawl_score_tables_eol.merge 必须写 dict 槽位（既有行为，锁定回归）。"""
        builtin = {"score_tables": {}}
        results = {"year": 2031, "provinces": {"测试省": {"categories": {
            "物理类": [{"score": 610, "count": 5}]}}}}
        out = crawl_score_tables_eol.merge_to_builtin_data(results, builtin)
        slot = out["score_tables"]["测试省"]["2031"]["物理类"]
        assert isinstance(slot, dict)
        assert slot == {"610": 5}

    def test_both_merges_interleaved_no_conflict(self):
        """两版本 merge先后运行不得抛 AttributeError（双格式冲突根因消除）。"""
        builtin = {"score_tables": {}}
        r1 = {"year": 2032, "provinces": {"测试省": {"categories": {"物理类": [
            {"score": 600, "count": 10}]}}}}
        r2 = {"year": 2032, "provinces": {"测试省": {"categories": {"物理类": [
            {"score": 590, "count": 15}]}}}}
        # 本地版 → eol 版 → 本地版（原冲突顺序）
        out = crawl_score_tables.merge_to_builtin_data(r1, builtin)
        out = crawl_score_tables_eol.merge_to_builtin_data(r2, out)
        out = crawl_score_tables.merge_to_builtin_data(r1, out)
        slot = out["score_tables"]["测试省"]["2032"]["物理类"]
        assert isinstance(slot, dict)
        assert slot["600"] == 10 and slot["590"] == 15

    def test_lookup_rank_dict_format(self):
        """_lookup_rank 对 dict 槽位返回该分数对应 count（既有消费口径）。

        注：_lookup_rank 带 ±2 分近似匹配（取最接近分数的 count），
        因此 591 近似命中 590 → 200；diff>2 的 580 无匹配 → None。
        """
        updater = DataUpdater(log_callback=None)
        st = {"2033": {"物理类": {"600": 100, "590": 200}}}
        assert updater._lookup_rank(st, "2033", "物理类", 600) == 100
        assert updater._lookup_rank(st, "2033", "物理类", 591) == 200
        assert updater._lookup_rank(st, "2033", "物理类", 580) is None


# ────────────── 5. 手机端 App 规划文档 ──────────────

class TestMobileAppPlan:
    def test_plan_document_exists(self):
        """手机端 App 规划（HarmonyOS/Flutter）必须落盘文档。"""
        candidates = list(ROOT.glob("docs/*手机端*")) + list(ROOT.glob("docs/*移动端*")) \
            + list(ROOT.glob("docs/*HarmonyOS*")) + list(ROOT.glob("docs/*Flutter*")) \
            + list(ROOT.glob("docs/*App*规划*"))
        assert candidates, "缺少手机端 App 规划文档"
        doc = candidates[0]
        text = doc.read_text(encoding="utf-8")
        assert "HarmonyOS" in text or "鸿蒙" in text
        assert "Flutter" in text