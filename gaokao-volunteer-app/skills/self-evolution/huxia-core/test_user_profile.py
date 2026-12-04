"""
用户画像测试模块
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from core.user_profile import UserProfile, UserProfileManager, InteractionRecord


def test_user_profile():
    """测试用户画像基本功能"""
    print("\n[TEST] 测试用户画像...")
    
    # 1. 创建用户画像
    profile = UserProfile("test_user", "./data/test")
    
    # 2. 测试显式学习
    profile.learn_explicit("language", "zh-CN", confidence=1.0)
    profile.learn_explicit("response_style", "structured", confidence=0.95)
    profile.learn_explicit("technical_level", "advanced", confidence=0.9)
    
    # 3. 测试获取偏好
    lang, conf = profile.get_preference("language")
    assert lang == "zh-CN", f"语言应为 zh-CN，实际：{lang}"
    assert conf == 1.0, f"置信度应为 1.0，实际：{conf}"
    
    style, conf = profile.get_preference("response_style")
    assert style == "structured", f"风格应为 structured，实际：{style}"
    
    # 4. 测试隐式学习
    interaction = InteractionRecord(
        id="test-001",
        timestamp=time.time(),
        query="修复 Python 代码中的 TypeError 错误，需要添加空值检查",
        domain="coding",
        skill_used="code_debug",
        success=True,
        duration=2.5
    )
    profile.learn_implicit(interaction)
    
    # 5. 测试技术水平推断
    tech_level, conf = profile.get_preference("technical_level")
    assert tech_level in ["intermediate", "advanced"], f"技术水平应被推断，实际：{tech_level}"
    
    # 6. 测试领域偏好
    domain_ctx = profile.get_domain_context("coding")
    assert domain_ctx["total_interactions"] == 1, "应记录 1 次交互"
    assert domain_ctx["success_rate"] == 1.0, "成功率应为 1.0"
    
    # 7. 测试交互统计
    stats = profile.get_interaction_stats(days=30)
    assert stats["total_interactions"] >= 1, "应至少有 1 次交互"
    
    # 8. 测试获取所有偏好
    all_prefs = profile.get_all_preferences()
    assert "language" in all_prefs, "应包含语言偏好"
    assert "technical_level" in all_prefs, "应包含技术水平偏好"
    
    print("  ✅ 用户画像测试通过")
    return True


def test_user_profile_manager():
    """测试用户画像管理器"""
    print("\n[TEST] 测试用户画像管理器...")
    
    # 1. 创建管理器
    manager = UserProfileManager("./data/test", default_user_id="default")
    
    # 2. 测试获取或创建
    profile1 = manager.get_or_create_profile("user1")
    profile2 = manager.get_or_create_profile("user2")
    
    assert profile1 is not None, "应创建 user1 画像"
    assert profile2 is not None, "应创建 user2 画像"
    assert profile1 is not profile2, "应是不同对象"
    
    # 3. 测试记录交互
    interaction = InteractionRecord(
        id="test-002",
        timestamp=time.time(),
        query="分析网站性能数据",
        domain="site_ops",
        skill_used="performance_analysis",
        success=True,
        duration=3.0
    )
    manager.record_interaction("user1", interaction)
    
    # 4. 验证交互已记录
    user1_profile = manager.get_profile("user1")
    assert user1_profile.stats["total_interactions"] == 1, "应记录 1 次交互"
    
    print("  ✅ 用户画像管理器测试通过")
    return True


if __name__ == "__main__":
    try:
        test_user_profile()
        test_user_profile_manager()
        print("\n✅ 所有用户画像测试通过！")
    except Exception as e:
        print(f"\n❌ 测试失败：{e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
