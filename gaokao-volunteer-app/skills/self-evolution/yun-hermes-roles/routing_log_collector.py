# 路由决策日志收集器

> 实际执行路由日志记录

import os
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

# 配置
LOG_DIR = Path("G:/AiSoftware/QClaw/.qclaw/logs/role-routing")
LOG_FILE_FMT = "%Y-%m%d.jsonl"
ARCHIVE_DIR = LOG_DIR / "archive"

class RoutingLogger:
    """路由决策日志收集器"""
    
    def __init__(self):
        self.log_dir = LOG_DIR
        self.log_dir.mkdir(parents=True, exist_ok=True)
        ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    
    def _get_log_file(self, date: str = None) -> Path:
        """获取当日日志文件"""
        if date is None:
            date = datetime.now().strftime("%Y-%m-%d")
        return self.log_dir / f"{date}.jsonl"
    
    def log(self, data: Dict) -> bool:
        """记录单条日志"""
        log_entry = {
            "log_id": f"rdl_{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
            "timestamp": datetime.now().isoformat(),
            **data
        }
        
        log_file = self._get_log_file()
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
        
        return log_entry["log_id"]
    
    def log_routing(self, 
                session_id: str,
                original_task: str,
                keywords: list,
                target_role: str,
                confidence: str,
                reason: str,
                status: str = "pending",
                duration_ms: int = 0,
                output_summary: str = "") -> str:
        """记录路由决策"""
        data = {
            "session_id": session_id,
            "original_task": original_task,
            "keywords_detected": keywords,
            "routing_decision": {
                "target_role": target_role,
                "confidence": confidence,
                "reason": reason
            },
            "execution": {
                "spawned": False,
                "duration_ms": duration_ms,
                "status": status
            },
            "output_summary": output_summary
        }
        return self.log(data)
    
    def log_execution(self,
                   log_id: str,
                   spawned: bool,
                   subagent_id: str = None,
                   duration_ms: int = 0,
                   status: str = "success",
                   output_summary: str = ""):
        """更新执行结果"""
        # 读取日志文件找到对应记录并更新（简化实现：直接追加新记录）
        log_entry = {
            "log_id": log_id,
            "timestamp": datetime.now().isoformat(),
            "type": "execution_update",
            "execution": {
                "spawned": spawned,
                "subagent_id": subagent_id,
                "duration_ms": duration_ms,
                "status": status
            },
            "output_summary": output_summary
        }
        
        log_file = self._get_log_file()
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
    
    def query(self, 
            start_date: str = None,
            end_date: str = None,
            role: str = None,
            limit: int = 100) -> list:
        """查询日志"""
        results = []
        
        if start_date is None:
            start_date = datetime.now().strftime("%Y-%m-%d")
        if end_date is None:
            end_date = start_date
        
        date_files = []
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        end_dt = datetime.strptime(end_date, "%Y-%m-%d")
        
        current = start_dt
        while current <= end_dt:
            date_files.append(self._get_log_file(current.strftime("%Y-%m-%d")))
            current = datetime.strptime(current.strftime("%Y-%m-%d"), "%Y-%m-%d")
            from datetime import timedelta
            current = current + timedelta(days=1)
        
        for log_file in date_files:
            if not log_file.exists():
                continue
            
            with open(log_file, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        entry = json.loads(line.strip())
                        
                        # 过滤
                        if role:
                            rd = entry.get("routing_decision", {})
                            if rd.get("target_role") != role:
                                continue
                        
                        results.append(entry)
                        
                        if len(results) >= limit:
                            break
                    except:
                        continue
            
            if len(results) >= limit:
                break
        
        return results

# 全局实例
_logger: Optional[RoutingLogger] = None

def get_logger() -> RoutingLogger:
    """获取日志器实例"""
    global _logger
    if _logger is None:
        _logger = RoutingLogger()
    return _logger