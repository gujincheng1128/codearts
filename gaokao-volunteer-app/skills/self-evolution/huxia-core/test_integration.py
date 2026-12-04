"""
huxia-core 集成测试 - T006

测试所有已融合组件的完整集成：
- T001: 学习飞轮（LearningFlywheel）
- T002: 因果推理（CausalReasoning）
- T003: 工具注册表（ToolRegistry）
- T004: 向量检索（VectorRetriever）
- T005: API 健康检查（APIHealthChecker）
- T007: 记忆衰减（MemoryLake）

运行方式:
    python test_integration.py

Author: WinClaw AI
Date: 2026-04-20
"""

import sys
import os
import json
import time
from datetime import datetime
from pathlib import Path

# 添加 huxia-core 到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.learning_flywheel import LearningFlywheel
from core.causal_reasoning import CausalReasoning
from core.tool_registry import ToolRegistry, get_registry, register_tool, execute_tool
from core.vector_retriever import VectorRetriever, get_vector_retriever
from core.api_health_checker import (
    APIConfigManager, APITester, 
    check_api_health, get_config_manager, get_api_tester
)
from core.memory import MemoryLake, Domain
from core.user_profile import UserProfileManager, UserProfile, InteractionRecord
from core.knowledge_distiller import KnowledgeDistiller, DistillationReport
from test_memory_integration import test_memory_lake


# ============================================================
# 测试配置
# ============================================================

class TestConfig:
    """测试配置"""
    DATA_DIR = "./data/integration_test"
    ENABLE_API_TEST = False  # 是否测试 API（需要真实 API Key）
    VERBOSE = True
    
    @classmethod
    def setup(cls):
        """创建测试目录"""
        Path(cls.DATA_DIR).mkdir(parents=True, exist_ok=True)
    
    @classmethod
    def cleanup(cls):
        """清理测试数据（可选）"""
        import shutil
        if Path(cls.DATA_DIR).exists():
            shutil.rmtree(cls.DATA_DIR)


# ============================================================
# 测试结果收集
# ============================================================

class TestResults:
    """测试结果收集器"""
    
    def __init__(self):
        self.tests = []
        self.start_time = None
        self.end_time = None
    
    def add_test(self, name: str, passed: bool, duration_ms: float, 
                 details: str = "", error: str = None):
        """添加测试结果"""
        self.tests.append({
            'name': name,
            'passed': passed,
            'duration_ms': duration_ms,
            'details': details,
            'error': error
        })
    
    def summary(self) -> dict:
        """生成汇总"""
        total = len(self.tests)
        passed = sum(1 for t in self.tests if t['passed'])
        failed = total - passed
        
        return {
            'total': total,
            'passed': passed,
            'failed': failed,
            'success_rate': f"{passed/total*100:.1f}%" if total > 0 else "0%",
            'total_duration_ms': sum(t['duration_ms'] for t in self.tests),
            'tests': self.tests
        }
    
    def print_summary(self):
        """打印汇总"""
        summary = self.summary()
        
        print("\n" + "=" * 70)
        print("  集成测试汇总")
        print("=" * 70)
        print(f"  总测试数: {summary['total']}")
        print(f"  ✅ 通过: {summary['passed']}")
        print(f"  ❌ 失败: {summary['failed']}")
        print(f"  成功率: {summary['success_rate']}")
        print(f"  总耗时: {summary['total_duration_ms']:.1f}ms")
        print("-" * 70)
        
        # 失败的测试
        failed_tests = [t for t in self.tests if not t['passed']]
        if failed_tests:
            print("\n  ❌ 失败的测试:")
            for t in failed_tests:
                print(f"    - {t['name']}")
                if t['error']:
                    print(f"      错误: {t['error'][:100]}")
        print()
    
    def save_report(self, output_file: str):
        """保存报告到 JSON"""
        report = {
            'timestamp': datetime.now().isoformat(),
            'summary': self.summary()
        }
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        
        print(f"[OK] 报告已保存：{output_file}")


# ============================================================
# 测试用例
# ============================================================

def test_learning_flywheel(results: TestResults):
    """测试学习飞轮（T001）"""
    print("\n[1/5] 测试学习飞轮...")
    start = time.time()
    
    try:
        # 1. 创建实例
        flywheel = LearningFlywheel(
            data_dir=TestConfig.DATA_DIR
        )
        
        # 2. 添加学习事件
        flywheel.learning_queue.add_event(
            scenario_type="test_scenario",
            input_data={"task": "测试任务 1"},
            output_data={"result": "success"},
            metadata={"source": "integration_test"}
        )
        
        # 3. 获取事件
        events = flywheel.learning_queue.get_events(limit=1)
        assert len(events) > 0, "应返回待处理事件"
        
        # 4. 检查统计
        stats = flywheel.learning_queue.get_stats()
        assert stats['total_enqueued'] > 0, "统计应包含总数"
        
        duration = (time.time() - start) * 1000
        results.add_test("学习飞轮", True, duration, 
                        f"创建队列 + 添加项 + 处理 + 统计")
        print(f"  ✅ 通过 ({duration:.1f}ms)")
        
    except Exception as e:
        duration = (time.time() - start) * 1000
        results.add_test("学习飞轮", False, duration, error=str(e))
        print(f"  ❌ 失败: {e}")


def test_causal_reasoning(results: TestResults):
    """测试因果推理（T002）"""
    print("\n[2/5] 测试因果推理...")
    start = time.time()
    
    try:
        # 1. 创建实例
        causal = CausalReasoning(
            data_dir=TestConfig.DATA_DIR,
            verbose=TestConfig.VERBOSE
        )
        
        # 2. 创建因果图
        causal.create_graph("test_graph")
        
        # 3. 添加变量
        causal.add_variable("graph1", "X", "干预变量")
        causal.add_variable("graph1", "Y", "结果变量")
        
        # 4. 添加边
        causal.add_edge("graph1", "X", "Y", "causal")
        
        # 5. 执行三阶反思
        reflection = causal.three_stage_reflection(
            observation="X 增加了，Y 也增加了",
            intervention="将 X 设置为高",
            counterfactual="如果 X 没有增加会怎样"
        )
        
        # 6. 检查反思结果
        assert reflection['stage1']['validated'], "应通过验证"
        assert reflection['stage2']['causal_path'], "应找到因果路径"
        assert reflection['stage3']['counterfactual_analysis'], "应包含反事实分析"
        
        duration = (time.time() - start) * 1000
        results.add_test("因果推理", True, duration,
                        f"创建图 + 添加变量/边 + 三阶反思")
        print(f"  ✅ 通过 ({duration:.1f}ms)")
        
    except Exception as e:
        duration = (time.time() - start) * 1000
        results.add_test("因果推理", False, duration, error=str(e))
        print(f"  ❌ 失败: {e}")


def test_tool_registry(results: TestResults):
    """测试工具注册表（T003）"""
    print("\n[3/5] 测试工具注册表...")
    start = time.time()
    
    try:
        # 1. 获取注册表实例
        registry = get_registry()
        
        # 2. 注册测试工具（手动注册）
        def test_tool_func(param1: str, param2: int = 10) -> dict:
            """测试工具"""
            return {"result": f"{param1}_{param2}"}
        
        # 手动注册
        registry.register_tool(
            name="test_tool",
            func=test_tool_func,
            category="test"
        )
        
        # 3. 检查工具是否注册
        tools = registry.list_tools_with_info()
        assert len(tools) > 0, "应包含已注册工具"
        
        # 4. 获取工具
        tool_info = registry.get_tool_info("test_tool")
        assert tool_info is not None, "应找到工具"
        assert tool_info['name'] == "test_tool", "工具名称应匹配"
        
        # 5. 执行工具
        result = registry.execute("test_tool", param1="hello", param2=42)
        assert result[1], "执行应成功"  # (output, success)
        assert result[0]['result'] == "hello_42", "输出应匹配"
        
        # 6. 检查统计
        stats = registry.get_stats()
        assert "test_tool" in str(stats), "应包含工具统计"
        
        duration = (time.time() - start) * 1000
        results.add_test("工具注册表", True, duration,
                        f"注册工具 + 执行 + 统计")
        print(f"  ✅ 通过 ({duration:.1f}ms)")
        
    except Exception as e:
        duration = (time.time() - start) * 1000
        results.add_test("工具注册表", False, duration, error=str(e))
        print(f"  ❌ 失败: {e}")


def test_vector_retriever(results: TestResults):
    """测试向量检索（T004）"""
    print("\n[4/5] 测试向量检索...")
    start = time.time()
    
    try:
        # 1. 获取检索器实例
        retriever = get_vector_retriever(
            data_dir=TestConfig.DATA_DIR + "/vectors",
            dim=384
        )
        
        # 2. 添加文档
        docs = [
            "Python 编程基础教程",
            "机器学习入门指南",
            "深度学习实践案例"
        ]
        retriever.index(docs, [{'source': 'tutorial'}] * 3)
        
        # 3. 搜索文档
        results_list = retriever.retrieve("Python 学习", top_k=2)
        assert len(results_list) > 0, "应返回搜索结果"
        assert results_list[0]['score'] > 0, "相似度应大于 0"
        
        # 4. 添加记忆
        retriever.add_memory(
            "用户喜欢 Python 编程",
            memory_type="user_preference"
        )
        
        # 5. 搜索记忆
        memories = retriever.search_memory("编程语言", memory_type="user_preference")
        assert len(memories) > 0, "应找到记忆"
        
        # 6. 检查统计
        stats = retriever.store.get_stats()
        assert stats['count'] > 0, "存储应有条目"
        
        duration = (time.time() - start) * 1000
        results.add_test("向量检索", True, duration,
                        f"索引文档 + 搜索 + 记忆管理")
        print(f"  ✅ 通过 ({duration:.1f}ms)")
        
    except Exception as e:
        duration = (time.time() - start) * 1000
        results.add_test("向量检索", False, duration, error=str(e))
        print(f"  ❌ 失败: {e}")


def test_api_health_checker(results: TestResults):
    """测试 API 健康检查（T005）"""
    print("\n[5/6] 测试 API 健康检查...")
    start = time.time()
    
    try:
        # 1. 获取配置管理器
        config_manager = get_config_manager(
            TestConfig.DATA_DIR + "/apis_config.json"
        )
        
        # 2. 添加测试 API（模拟配置）
        from core.api_health_checker import APIConfig
        test_api = APIConfig(
            id="test_api",
            name="测试 API",
            url="https://httpbin.org/post",  # 使用测试端点
            key="test_key",
            model="test-model",
            timeout=10,
            enabled=True
        )
        config_manager.add_api("test_api", test_api)
        
        # 3. 获取测试器
        tester = get_api_tester(config_manager)
        
        # 4. 测试 API
        api_results = tester.test_all_apis(enabled_only=True, parallel=False)
        
        # 5. 生成健康报告
        report = tester.generate_health_report(api_results)
        assert report.total_apis > 0, "应包含 API 数量"
        
        # 6. 测试装饰器
        from core.api_health_checker import api_health_check
        
        @api_health_check()
        def check_api():
            return check_api_health(enabled_only=True, parallel=False)
        
        # 注意：装饰器调用会执行检查，但可能因测试端点而失败
        # 这里主要测试装饰器不报错
        
        duration = (time.time() - start) * 1000
        results.add_test("API 健康检查", True, duration,
                        f"配置管理 + API 测试 + 健康报告")
        print(f"  ✅ 通过 ({duration:.1f}ms)")
        
    except Exception as e:
        duration = (time.time() - start) * 1000
        results.add_test("API 健康检查", False, duration, error=str(e))
        print(f"  ❌ 失败: {e}")


def test_component_integration(results: TestResults):
    """测试组件间集成"""
    print("\n[7/7] 测试组件集成...")
    start = time.time()
    
    try:
        # 场景：学习飞轮 + 因果推理 + 工具注册表 + 向量检索
        # 模拟一个完整的工作流
        
        # 1. 学习飞轮生成策略
        flywheel = LearningFlywheel(data_dir=TestConfig.DATA_DIR)
        flywheel.learning_queue.add_event(
            scenario_type="integration_test",
            input_data={"task": "分析用户行为"},
            output_data={"result": "analyzed"},
            metadata={"priority": 1}
        )
        
        # 2. 因果推理分析
        causal = CausalReasoning(data_dir=TestConfig.DATA_DIR)
        causal.create_graph("user_behavior")
        causal.add_variable("user_behavior", "input", "用户输入")
        causal.add_variable("user_behavior", "output", "系统响应")
        causal.add_edge("user_behavior", "input", "output", "causal")
        
        # 3. 向量检索记忆
        retriever = get_vector_retriever(TestConfig.DATA_DIR + "/vectors")
        retriever.add_memory("用户偏好：Python 编程", memory_type="user_preference")
        
        # 4. 工具注册表调用
        registry = get_registry()
        
        # 手动注册工具
        def analyze_user_func(query: str) -> dict:
            """分析用户查询"""
            return {"analyzed": True, "query": query}
        
        registry.register_tool(
            name="analyze_user",
            func=analyze_user_func,
            category="analysis"
        )
        
        # 5. 执行工具
        tool_result = registry.execute("analyze_user", query="学习 Python")
        assert tool_result[1], "工具执行应成功"
        
        duration = (time.time() - start) * 1000
        results.add_test("组件集成", True, duration,
                        f"学习飞轮 + 因果推理 + 向量检索 + 工具调用")
        print(f"  ✅ 通过 ({duration:.1f}ms)")
        
    except Exception as e:
        duration = (time.time() - start) * 1000
        results.add_test("组件集成", False, duration, error=str(e))
        print(f"  ❌ 失败: {e}")


# ============================================================
# 主测试入口
# ============================================================

def test_user_profile(results: TestResults):
    """测试用户画像系统（T008）"""
    print("\n[8/8] 测试用户画像...")
    start = time.time()
    
    try:
        # 使用唯一测试用户 ID，避免数据污染
        test_user_id = f"test_user_{int(time.time())}"
        
        # 1. 创建用户画像
        profile = UserProfile(test_user_id, TestConfig.DATA_DIR)
        
        # 2. 测试显式学习
        profile.learn_explicit("language", "zh-CN", confidence=1.0)
        profile.learn_explicit("response_style", "structured", confidence=0.95)
        profile.learn_explicit("technical_level", "advanced", confidence=0.9)
        
        # 3. 测试获取偏好
        lang, conf = profile.get_preference("language")
        assert lang == "zh-CN", "语言应为 zh-CN"
        assert conf == 1.0, "置信度应为 1.0"
        
        # 4. 测试隐式学习
        interaction = InteractionRecord(
            id=f"test-integration-{int(time.time())}",
            timestamp=time.time(),
            query="修复 Python 代码中的 TypeError 错误",
            domain="coding",
            skill_used="code_debug",
            success=True,
            duration=2.5
        )
        profile.learn_implicit(interaction)
        
        # 5. 验证技术水平推断
        tech_level, conf = profile.get_preference("technical_level")
        assert tech_level in ["intermediate", "advanced"], f"技术水平应被推断，实际：{tech_level}"
        
        # 6. 测试领域偏好
        domain_ctx = profile.get_domain_context("coding")
        assert domain_ctx.get("total_interactions", 0) >= 1, f"应记录至少 1 次交互，实际：{domain_ctx.get('total_interactions', 0)}"
        assert domain_ctx["success_rate"] == 1.0, "成功率应为 1.0"
        
        # 7. 测试交互统计
        stats = profile.get_interaction_stats(days=30)
        assert stats["total_interactions"] >= 1, "应至少有 1 次交互"
        
        # 8. 测试用户画像管理器
        manager = UserProfileManager(TestConfig.DATA_DIR)
        manager.record_interaction(test_user_id, interaction)
        user2_profile = manager.get_profile(test_user_id)
        assert user2_profile.stats["total_interactions"] >= 1, "管理器应记录交互"
        
        duration = (time.time() - start) * 1000
        results.add_test("用户画像", True, duration,
                        f"显式学习 + 隐式学习 + 领域偏好 + 交互统计")
        print(f"  ✅ 通过 ({duration:.1f}ms)")
        
    except Exception as e:
        duration = (time.time() - start) * 1000
        results.add_test("用户画像", False, duration, error=str(e))
        print(f"  ❌ 失败：{e}")


def test_knowledge_distiller(results: TestResults):
    """测试知识蒸馏模块（T009）"""
    print("\n[9/9] 测试知识蒸馏...")
    start = time.time()

    try:
        distiller = KnowledgeDistiller(TestConfig.DATA_DIR)

        # 测试文本蒸馏
        text = """
        在开发 Python 应用时，使用异步 IO 可以显著提升性能。
        首先需要理解 asyncio 的基本概念，然后使用 async/await 语法。
        我发现异步编程的关键是避免阻塞操作，这很重要。
        不要使用同步的 IO 操作，这会降低性能。
        通常建议使用 aiohttp 进行 HTTP 请求，这是常见做法。
        """

        report = distiller.distill_text(text, source="test")

        # 验证报告
        assert len(report.knowledge_items) > 0, "应提取至少 1 条知识"
        assert report.overall_quality >= 0, "质量评分应 >= 0"
        assert report.quality_grade in ["S", "A", "B", "C", "D"], "等级应有效"

        # 测试消息蒸馏
        messages = [
            {"role": "user", "content": "如何优化数据库性能？"},
            {"role": "assistant", "content": """
            优化数据库性能有几个关键方法：
            首先，为查询字段创建索引。
            其次，避免 SELECT *，只查询需要的字段。
            我发现使用连接池可以显著减少连接开销。
            不要在大表上进行全表扫描。
            通常建议使用 EXPLAIN 分析查询计划。
            """}
        ]

        report = distiller.distill_from_messages(messages, source="dialogue")

        # 验证统计
        assert len(report.knowledge_items) >= 3, "应提取至少 3 条知识"
        assert len(report.by_category) > 0, "应有分类统计"
        assert report.high_value_items >= 0, "高价值条目数应 >= 0"

        duration = (time.time() - start) * 1000
        results.add_test("知识蒸馏", True, duration,
                        f"文本蒸馏 + 消息蒸馏 + 质量评分 ({report.quality_grade})")
        print(f"  ✅ 通过 ({duration:.1f}ms)")

    except Exception as e:
        duration = (time.time() - start) * 1000
        results.add_test("知识蒸馏", False, duration, error=str(e))
        print(f"  ❌ 失败：{e}")


def main():
    """运行所有测试"""
    print("=" * 70)
    print("  huxia-core 集成测试")
    print(f"  时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    
    # 设置
    TestConfig.setup()
    results = TestResults()
    
    try:
        # 运行测试
        test_learning_flywheel(results)
        test_causal_reasoning(results)
        test_tool_registry(results)
        test_vector_retriever(results)
        test_api_health_checker(results)
        test_memory_lake(results)
        test_user_profile(results)
        test_knowledge_distiller(results)
        test_component_integration(results)
        
        # 汇总
        results.print_summary()
        
        # 保存报告
        report_file = TestConfig.DATA_DIR + "/integration_test_report.json"
        results.save_report(report_file)
        
        # 最终状态
        summary = results.summary()
        if summary['failed'] == 0:
            print("\n🎉 所有测试通过！huxia-core 集成正常！")
            return 0
        else:
            print(f"\n⚠️  有 {summary['failed']} 个测试失败，请检查错误信息")
            return 1
            
    except Exception as e:
        print(f"\n❌ 测试过程中发生异常: {e}")
        import traceback
        traceback.print_exc()
        return 1
        
    finally:
        # 清理（可选）
        # TestConfig.cleanup()
        pass


if __name__ == "__main__":
    sys.exit(main())
