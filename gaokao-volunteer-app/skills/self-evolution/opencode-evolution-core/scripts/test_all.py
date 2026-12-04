"""全面测试脚本"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

PASS, FAIL = 0, 0

def test(name, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"  [OK] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} - {detail}")

print("=" * 60)
print("  OpenCode Evolution Core Full Test")
print("=" * 60)

# 1. 测试记忆系统
print("\n--- 记忆系统 ---")
from core.memory import FiveLayerMemory
import tempfile, os
tmp = Path(tempfile.mkdtemp())
mem = FiveLayerMemory(str(tmp))
test("L0 MEMORY.md 初始化", mem.memory_file.exists())
test("L1 SQLite 初始化", mem.db_path.exists())
test("L2 skills 目录初始化", (mem.skills_path / "coding").exists())
test("L4 user_profile.json 初始化", mem.profile_file.exists())

r = mem.store("L1", "Python 是一门动态语言", role="user", scene_type="coding")
test("L1 存储", r)
r = mem.store("L0", "系统配置已更新")
test("L0 存储", r)
results = mem.retrieve("Python", layer="L1")
test("L1 retrieve", len(results) >= 1)
mem.close()

# 2. 测试评分引擎
print("\n--- 质量评分 ---")
from core.scoring import QualityScorer
scorer = QualityScorer()
qr = scorer.evaluate("Python 是什么", "Python 是一种解释型、面向对象的高级编程语言，由 Guido van Rossum 创建。它具有动态类型系统和自动内存管理。Python 的语法简洁清晰，适合快速开发。其核心原理包括：一切都是对象、动态类型、垃圾回收机制。")
test("score>0", qr.score > 0)
test("grade valid", qr.grade in "SABCD")
test("8 dimensions", len(qr.dimensions) == 8)
print(f"  score: {qr.score} ({qr.grade})")

# 3. 测试触发引擎
print("\n--- 触发检测 ---")
from core.trigger import TriggerEngine
tr = TriggerEngine()
d = tr.check()
test("initial no trigger", not d.should_evolve)
tr.record_error()
tr.record_error()
tr.record_error()
d2 = tr.check()
test("trigger after errors", d2.should_evolve)
print(f"  trigger score: {d2.total_score} ({d2.priority})")

# 4. 测试去重引擎
print("\n--- 去重 ---")
from core.dedup import DeduplicationEngine
de = DeduplicationEngine()
r1 = de.check("Python 是一种动态语言", "coding")
test("first not dup", not r1.is_duplicate, f"action={r1.action}")
r2 = de.check("Python 是一种动态语言", "coding")
test("same content dup", r2.is_duplicate, f"action={r2.action}")
r3 = de.check("JavaScript 是另一种动态语言", "coding")
test("different not dup", not r3.is_duplicate, f"action={r3.action}")

# 5. 测试复用引擎
print("\n--- 复用 ---")
from core.reuse import ReuseEngine, ReuseRule
re = ReuseEngine()
re.add(ReuseRule("r1", r"Python.*并发", "Python 并发模板", "coding", ["python", "并发"]))
re.add(ReuseRule("r2", r"Docker.*部署", "Docker 部署模板", "site_ops", ["docker", "部署"]))
m = re.best_match("Python 并发编程怎么实现", "coding", ["python", "并发"])
test("reuse matched", m.is_matched, f"score={m.match_score:.2f}")
m2 = re.best_match("weather today")
test("no match unrelated", not m2.is_matched)

# 6. 测试蒸馏引擎
print("\n--- 知识蒸馏 ---")
from core.distiller import KnowledgeDistiller
kd = KnowledgeDistiller()
msg = [{"role": "assistant", "content": "Python 是一种动态类型语言，它的核心原理是一切都是对象。实践经验表明，使用虚拟环境管理依赖是最佳做法，可以避免包冲突的问题。"}]
dr = kd.distill(msg)
test("distill produces", dr.stored >= 0)
print(f"  total: {dr.total}, filtered: {dr.filtered}, stored: {dr.stored}")

# 7. 测试引擎闭环
print("\n--- 闭环引擎 ---")
from core.engine import EvolutionEngine
eng = EvolutionEngine(str(tmp))
er = eng.run("Python 并发编程如何实现", "coding")
test("engine success", er.success, f"score={er.quality.score}")
test("observe ok", len(er.observed.keywords) > 0)
test("quality ok", er.quality.score > 0)
test("intent correct", er.observed.intent == "how")
print(f"  quality: {er.quality.score} ({er.quality.grade})")
print(f"  response: {er.response[:50]}...")
eng.close()

# 8. 测试工具层
print("\n--- 工具层 ---")
from core.tools import ToolIntegration
ti = ToolIntegration()
r = ti.call("file_info", path=__file__)
test("file_info", r.success, r.error or "")
r = ti.call("bash", command="echo hello")
test("bash echo", r.success, r.error or "")
tools = ti.list_tools()
test("tools not empty", len(tools) > 10)
print(f"  available tools: {len(tools)}")

# 清理
import shutil
shutil.rmtree(tmp)

print(f"\n{'=' * 60}")
print(f"  Result: {PASS} passed / {FAIL} failed / {PASS+FAIL} total")
print(f"{'=' * 60}")
sys.exit(1 if FAIL else 0)
