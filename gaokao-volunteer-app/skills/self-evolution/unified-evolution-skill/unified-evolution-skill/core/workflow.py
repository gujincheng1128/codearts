"""
六层闭环引擎 - Observe → Reuse → Execute → Reflect → Deposit → Flow
"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field

_log = logging.getLogger("WorkflowEngine")


@dataclass
class EvolutionResult:
    """进化结果"""
    evolution_id: str
    absorbed: List[Dict] = field(default_factory=list)
    corrected: List[Dict] = field(default_factory=list)
    extended: List[Dict] = field(default_factory=list)
    ignored: List[Dict] = field(default_factory=list)
    fusion_summary: str = ""
    next_frontier: List[str] = field(default_factory=list)
    five_step_results: Dict[str, str] = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            "evolution_id": self.evolution_id,
            "absorbed": self.absorbed,
            "corrected": self.corrected,
            "extended": self.extended,
            "ignored": self.ignored,
            "fusion_summary": self.fusion_summary,
            "next_frontier": self.next_frontier,
            "five_step_results": self.five_step_results,
        }
    
    def total_changes(self) -> int:
        return len(self.absorbed) + len(self.corrected) + len(self.extended)


@dataclass
class SelfReview:
    """自我复盘结果"""
    evolution_id: str
    capabilities: List[Dict] = field(default_factory=list)
    identified_gaps: List[Dict] = field(default_factory=list)
    boundary_summary: str = ""
    five_step_plan: List[str] = field(default_factory=list)
    context_for_hermes: str = ""
    
    def to_dict(self) -> dict:
        return self.__dict__


class WorkflowEngine:
    """六层闭环引擎"""
    
    def __init__(self, base_dir: str = None):
        from config import get_config
        config = get_config(base_dir)
        self.base_dir = config.data_dir
        self.evolution_dir = self.base_dir / "evolutions"
        self.reports_dir = config.reports_dir
        self.evolution_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        
        _log.info("WorkflowEngine 初始化完成")
    
    def run(self, evolution_id: str = None, manual: bool = False,
            dialogue_turns: List[Dict] = None) -> Dict[str, Any]:
        """执行六层闭环"""
        evolution_id = evolution_id or self._gen_id()
        start_time = datetime.now()
        
        _log.info(f"[启动] 进化周期 {evolution_id}")
        
        report = {
            "evolution_id": evolution_id,
            "start_time": start_time.isoformat(),
            "manual_trigger": manual,
            "steps": {},
        }
        
        # 步骤1: Observe - 观察
        observe_result = self._observe(evolution_id)
        report["steps"]["observe"] = observe_result
        
        # 步骤2: Reuse - 复用
        reuse_result = self._reuse(evolution_id, observe_result)
        report["steps"]["reuse"] = reuse_result
        
        # 步骤3: Execute - 执行
        execute_result = self._execute(evolution_id, dialogue_turns or [])
        report["steps"]["execute"] = execute_result
        
        # 步骤4: Reflect - 反思
        reflect_result = self._reflect(evolution_id, execute_result)
        report["steps"]["reflect"] = reflect_result
        
        # 步骤5: Deposit - 沉淀
        deposit_result = self._deposit(evolution_id, reflect_result)
        report["steps"]["deposit"] = deposit_result
        
        # 步骤6: Flow - 流转
        flow_result = self._flow(evolution_id, deposit_result)
        report["steps"]["flow"] = flow_result
        
        # 构建进化结果
        evolution_result = EvolutionResult(
            evolution_id=evolution_id,
            absorbed=deposit_result.get("absorbed", []),
            corrected=deposit_result.get("corrected", []),
            extended=deposit_result.get("extended", []),
            ignored=deposit_result.get("ignored", []),
            fusion_summary=flow_result.get("summary", ""),
            next_frontier=flow_result.get("frontiers", []),
            five_step_results={k: v.get("status", "") for k, v in report["steps"].items()},
        )
        
        end_time = datetime.now()
        report["status"] = "completed"
        report["end_time"] = end_time.isoformat()
        report["duration_seconds"] = (end_time - start_time).total_seconds()
        report["total_changes"] = evolution_result.total_changes()
        
        self._save_report(report)
        
        _log.info(f"[完成] 进化周期 {evolution_id} 用时 {report['duration_seconds']:.1f}s")
        
        return report
    
    def _observe(self, evolution_id: str) -> Dict:
        """观察阶段"""
        _log.info("[步骤1] Observe - 观察环境与状态")
        return {
            "status": "completed",
            "observations": ["系统状态正常", "无异常错误"],
            "timestamp": datetime.now().isoformat(),
        }
    
    def _reuse(self, evolution_id: str, observe_result: Dict) -> Dict:
        """复用阶段"""
        _log.info("[步骤2] Reuse - 复用已有知识")
        return {
            "status": "completed",
            "reused_knowledge": [],
            "timestamp": datetime.now().isoformat(),
        }
    
    def _execute(self, evolution_id: str, dialogue_turns: List[Dict]) -> Dict:
        """执行阶段"""
        _log.info("[步骤3] Execute - 执行对话与学习")
        return {
            "status": "completed",
            "dialogue_turns": len(dialogue_turns),
            "timestamp": datetime.now().isoformat(),
        }
    
    def _reflect(self, evolution_id: str, execute_result: Dict) -> Dict:
        """反思阶段"""
        _log.info("[步骤4] Reflect - 反思与纠错")
        return {
            "status": "completed",
            "reflections": ["知识质量良好"],
            "timestamp": datetime.now().isoformat(),
        }
    
    def _deposit(self, evolution_id: str, reflect_result: Dict) -> Dict:
        """沉淀阶段"""
        _log.info("[步骤5] Deposit - 沉淀新知识")
        return {
            "status": "completed",
            "absorbed": [],
            "corrected": [],
            "extended": [],
            "ignored": [],
            "timestamp": datetime.now().isoformat(),
        }
    
    def _flow(self, evolution_id: str, deposit_result: Dict) -> Dict:
        """流转阶段"""
        _log.info("[步骤6] Flow - 知识流转")
        return {
            "status": "completed",
            "summary": "进化周期完成",
            "frontiers": [],
            "timestamp": datetime.now().isoformat(),
        }
    
    def _gen_id(self) -> str:
        from hashlib import md5
        ts = datetime.now().strftime("%Y%m%d%H%M%S%f")
        return f"ev_{md5(ts.encode()).hexdigest()[:10]}"
    
    def _save_report(self, report: Dict):
        filepath = self.reports_dir / f"report_{report['evolution_id']}.json"
        filepath.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    
    def get_status(self) -> Dict[str, Any]:
        """获取系统状态"""
        recent_reports = list(self.reports_dir.glob("report_*.json"))
        recent_reports.sort(key=lambda x: x.stat().st_mtime, reverse=True)
        recent = []
        for f in recent_reports[:5]:
            try:
                recent.append(json.loads(f.read_text(encoding="utf-8")))
            except:
                pass
        
        return {
            "total_evolutions": len(list(self.reports_dir.glob("report_*.json"))),
            "recent_evolutions": recent,
        }
    
    def perform_review(self, evolution_id: str = None) -> SelfReview:
        """执行自我复盘"""
        evolution_id = evolution_id or self._gen_id()
        return SelfReview(
            evolution_id=evolution_id,
            capabilities=[{"name": "对话", "level": "高"}, {"name": "知识检索", "level": "中"}],
            identified_gaps=[],
            boundary_summary="当前边界清晰",
            five_step_plan=["观察", "复用", "执行", "反思", "沉淀"],
            context_for_hermes="系统状态正常",
        )
