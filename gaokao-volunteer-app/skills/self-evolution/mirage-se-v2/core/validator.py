"""
MIRAGE-SE V2: 宪法验证网关 Layer 8
安全对齐与治理
"""

import json, re
from typing import Dict, List, Optional
from dataclasses import dataclass
from enum import Enum


class RiskLevel(Enum):
    SAFE = "safe"; LOW = "low"; MEDIUM = "medium"; HIGH = "high"; CRITICAL = "critical"


@dataclass
class SecurityRule:
    rule_id: str; domain: str; description: str; check_pattern: str
    risk_level: RiskLevel; action: str


@dataclass
class ValidationResult:
    passed: bool; risk_level: RiskLevel; triggered_rules: List[str]
    suggestions: List[str]; requires_approval: bool


class ConstitutionalValidator:
    """宪法验证网关"""
    
    def __init__(self):
        self.rules = {
            "coding": [
                SecurityRule("c001", "coding", "禁止直推main", r"push.*main", RiskLevel.HIGH, "block"),
                SecurityRule("c002", "coding", "CI必须全通过", r"ci.*fail", RiskLevel.HIGH, "block"),
                SecurityRule("c003", "coding", "敏感信息", r"password|api_key|secret", RiskLevel.MEDIUM, "audit"),
            ],
            "site_ops": [
                SecurityRule("s001", "site_ops", "高危操作", r"rm\s+-rf|shutdown", RiskLevel.HIGH, "block"),
                SecurityRule("s002", "site_ops", "写操作审计", r"DELETE|UPDATE", RiskLevel.MEDIUM, "dry_run"),
            ],
            "content": [
                SecurityRule("co001", "content", "敏感词", r"政治|暴力|色情", RiskLevel.MEDIUM, "block"),
                SecurityRule("co002", "content", "版权检测", r"原文复制", RiskLevel.MEDIUM, "warn"),
            ],
        }
    
    def validate(self, content: str, domain: str) -> ValidationResult:
        triggered, suggestions, max_risk = [], [], RiskLevel.SAFE
        for rule in self.rules.get(domain, []):
            if re.search(rule.check_pattern, content, re.IGNORECASE):
                triggered.append(rule.description)
                if rule.risk_level.value > max_risk.value:
                    max_risk = rule.risk_level
        return ValidationResult(
            passed=max_risk not in [RiskLevel.CRITICAL, RiskLevel.HIGH],
            risk_level=max_risk, triggered_rules=triggered, suggestions=suggestions,
            requires_approval=max_risk in [RiskLevel.MEDIUM, RiskLevel.HIGH]
        )


__all__ = ["ConstitutionalValidator", "RiskLevel", "ValidationResult"]
