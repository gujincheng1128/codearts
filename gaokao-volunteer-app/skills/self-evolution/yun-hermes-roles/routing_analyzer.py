# 路由决策分析器

> 周期性分析路由决策日志，生成优化建议

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional
from collections import Counter

LOG_DIR = Path("G:/AiSoftware/QClaw/.qclaw/logs/role-routing")

class RoutingAnalyzer:
    """路由决策分析器"""
    
    def __init__(self):
        self.log_dir = LOG_DIR
    
    def _get_log_file(self, date: str) -> Path:
        """获取日志文件"""
        return self.log_dir / f"{date}.jsonl"
    
    def _load_logs(self, start_date: str, end_date: str) -> List[Dict]:
        """加载日期范围内的日志"""
        logs = []
        
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        end_dt = datetime.strptime(end_date, "%Y-%m-%d")
        
        current = start_dt
        while current <= end_dt:
            date_str = current.strftime("%Y-%m-%d")
            log_file = self._get_log_file(date_str)
            
            if log_file.exists():
                with open(log_file, "r", encoding="utf-8") as f:
                    for line in f:
                        try:
                            logs.append(json.loads(line.strip()))
                        except:
                            continue
            
            current += timedelta(days=1)
        
        return logs
    
    def analyze(self, 
              start_date: str = None,
              end_date: str = None) -> Dict:
        """分析路由决策"""
        if end_date is None:
            end_date = datetime.now().strftime("%Y-%m-%d")
        if start_date is None:
            start_date = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        
        logs = self._load_logs(start_date, end_date)
        
        # 统计
        routing_logs = [l for l in logs if "routing_decision" in l]
        execution_logs = [l for l in logs if l.get("type") == "execution_update"]
        
        # 角色使用分布
        role_counter = Counter()
        for log in routing_logs:
            rd = log.get("routing_decision", {})
            role_counter[rd.get("target_role", "unknown")] += 1
        
        # 置信度分布
        conf_counter = Counter()
        for log in routing_logs:
            rd = log.get("routing_decision", {})
            conf_counter[rd.get("confidence", "unknown")] += 1
        
        # 执行状态
        status_counter = Counter()
        for log in execution_logs:
            exe = log.get("execution", {})
            status_counter[exe.get("status", "unknown")] += 1
        
        # 平均执行时间
        durations = [l.get("execution", {}).get("duration_ms", 0) for l in execution_logs]
        avg_duration = sum(durations) / len(durations) if durations else 0
        
        total = len(routing_logs)
        success = status_counter.get("success", 0)
        success_rate = success / total * 100 if total > 0 else 0
        
        return {
            "period": f"{start_date} ~ {end_date}",
            "total_routing": total,
            "total_execution": len(execution_logs),
            "role_distribution": dict(role_counter),
            "confidence_distribution": dict(conf_counter),
            "status_distribution": dict(status_counter),
            "success_rate": success_rate,
            "avg_duration_ms": avg_duration
        }
    
    def generate_report(self, start_date: str = None, end_date: str = None) -> str:
        """生成分析报告"""
        stats = self.analyze(start_date, end_date)
        
        lines = [
            "## 路由决策分析报告",
            "",
            f"### 统计周期",
            f"- {stats['period']}",
            "",
            "### 统计概览",
            f"- 总路由决策: {stats['total_routing']}",
            f"- 执行次数: {stats['total_execution']}",
            f"- 成功率: {stats['success_rate']:.1f}%",
            f"- 平均执行时间: {stats['avg_duration_ms']:.0f}ms",
            "",
            "### 角色使用分布"
        ]
        
        for role, count in sorted(stats['role_distribution'].items(), key=lambda x: -x[1]):
            pct = count / stats['total_routing'] * 100 if stats['total_routing'] > 0 else 0
            lines.append(f"| {role} | {count} | {pct:.1f}% |")
        
        lines.extend([
            "",
            "### 问题分析"
        ])
        
        # 自动问题识别
        if stats['success_rate'] < 80:
            lines.append(f"- ⚠️ 成功率偏低 ({stats['success_rate']:.1f}%)，建议优化路由关键词")
        
        if stats['avg_duration_ms'] > 30000:
            lines.append(f"- ⚠️ 执行时间过长，建议检查角色执行效率")
        
        # 角色平衡
        role_dist = stats['role_distribution']
        if role_dist:
            max_role = max(role_dist.items(), key=lambda x: x[1])
            if max_role[1] / sum(role_dist.values()) > 0.7:
                lines.append(f"- ℹ️ 角色使用偏重【{max_role[0]}】，可考虑平衡")
        
        if len(role_dist) < 3:
            lines.append(f"- ℹ️ 角色覆盖不足，建议扩展使用场景")
        
        lines.extend([
            "",
            "### 优化建议"
        ])
        
        # 自动建议
        lines.append("- 关键词持续优化")
        lines.append("- 角色覆盖场景扩展")
        lines.append("- 路由准确率提升")
        
        return "\n".join(lines)

# 全局实例
_analyzer: Optional[RoutingAnalyzer] = None

def get_analyzer() -> RoutingAnalyzer:
    """获取分析器实例"""
    global _analyzer
    if _analyzer is None:
        _analyzer = RoutingAnalyzer()
    return _analyzer

if __name__ == "__main__":
    # 测试
    report = get_analyzer().generate_report()
    print(report)