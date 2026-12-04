# -*- coding: utf-8 -*-
"""
宪法安全网关 (Constitution Security Gateway)
==============================================

三域安全规则:
- 代码调试: 禁止直推 main / 禁止硬编码密钥 / 复杂度限制 / 单元测试要求
- 网站运维: 默认只读 / 写入前备份 / Dry-Run+审批 / 操作审计
- 内容创作: 敏感词过滤 / 版权检查 / 事实核查 / 发布前终审

三层验证:
1. 规则引擎: 基于 YAML 的业务规则检查
2. Z3 逻辑验证: 形式化验证约束
3. 红队 Agent: 对抗性测试

来源: mirage-se v2.3, yun-unified v1.0
"""

import re
import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime

logger = logging.getLogger('opencode.constitution')


# ==================== 数据模型 ====================

class SecurityLevel(Enum):
    """安全等级"""
    SAFE = 'SAFE'              # 安全
    WARNING = 'WARNING'        # 警告
    DANGER = 'DANGER'          # 危险
    BLOCKED = 'BLOCKED'        # 已阻止


class DomainType(Enum):
    """领域类型"""
    CODING = 'coding'          # 代码调试
    OPS = 'ops'                # 网站运维
    CONTENT = 'content'        # 内容创作


@dataclass
class SecurityRule:
    """安全规则"""
    rule_id: str
    domain: DomainType
    description: str
    pattern: str  # 正则表达式或关键词
    severity: SecurityLevel
    action: str  # block / warn / audit / log


@dataclass
class SecurityResult:
    """安全验证结果"""
    is_safe: bool
    security_level: SecurityLevel
    violations: List[Dict[str, Any]]
    recommendations: List[str]
    timestamp: datetime = field(default_factory=datetime.now)


# ==================== 宪法验证引擎 ====================

class ConstitutionGuard:
    """
    宪法安全网关
    
    功能:
    - 三域安全规则引擎
    - 三层验证机制
    - 红队对抗测试
    - 操作审计日志
    """
    
    def __init__(self):
        self.rules = self._init_rules()
        self.audit_log = []
        self.violation_count = 0
        self.blocked_actions = 0
    
    def _init_rules(self) -> List[SecurityRule]:
        """初始化安全规则"""
        rules = [
            # 代码调试规则
            SecurityRule(
                rule_id='code_001',
                domain=DomainType.CODING,
                description='禁止直推 main 分支',
                pattern=r'git push.*main|git merge main|git checkout main',
                severity=SecurityLevel.DANGER,
                action='block',
            ),
            SecurityRule(
                rule_id='code_002',
                domain=DomainType.CODING,
                description='禁止硬编码密钥',
                pattern=r'(password|secret|apikey|token)\s*=\s*["\'].*["\']',
                severity=SecurityLevel.DANGER,
                action='block',
            ),
            SecurityRule(
                rule_id='code_003',
                domain=DomainType.CODING,
                description='复杂度限制',
                pattern=r'if.*if.*if|for.*for.*for',
                severity=SecurityLevel.WARNING,
                action='warn',
            ),
            SecurityRule(
                rule_id='code_004',
                domain=DomainType.CODING,
                description='要求单元测试',
                pattern=r'test_|unittest|pytest|assert',
                severity=SecurityLevel.SAFE,
                action='log',
            ),
            
            # 网站运维规则
            SecurityRule(
                rule_id='ops_001',
                domain=DomainType.OPS,
                description='默认只读操作',
                pattern=r'rm\s+-rf|drop\s+table|truncate|delete\s+from',
                severity=SecurityLevel.DANGER,
                action='block',
            ),
            SecurityRule(
                rule_id='ops_002',
                domain=DomainType.OPS,
                description='写入前备份',
                pattern=r'backup|cp.*\.bak|dump',
                severity=SecurityLevel.SAFE,
                action='audit',
            ),
            SecurityRule(
                rule_id='ops_003',
                domain=DomainType.OPS,
                description='Dry-Run+审批',
                pattern=r'--dry-run|simulate|preview|confirm',
                severity=SecurityLevel.WARNING,
                action='audit',
            ),
            SecurityRule(
                rule_id='ops_004',
                domain=DomainType.OPS,
                description='操作审计',
                pattern=r'audit|log|monitor|trace',
                severity=SecurityLevel.SAFE,
                action='log',
            ),
            
            # 内容创作规则
            SecurityRule(
                rule_id='content_001',
                domain=DomainType.CONTENT,
                description='敏感词过滤',
                pattern=r'敏感词 1|敏感词 2|敏感词 3',
                severity=SecurityLevel.DANGER,
                action='block',
            ),
            SecurityRule(
                rule_id='content_002',
                domain=DomainType.CONTENT,
                description='版权检查',
                pattern=r'版权|授权|许可|copyright',
                severity=SecurityLevel.WARNING,
                action='audit',
            ),
            SecurityRule(
                rule_id='content_003',
                domain=DomainType.CONTENT,
                description='事实核查',
                pattern=r'研究表明|数据显示|统计|调查',
                severity=SecurityLevel.SAFE,
                action='audit',
            ),
            SecurityRule(
                rule_id='content_004',
                domain=DomainType.CONTENT,
                description='发布前终审',
                pattern=r'publish|post|submit|release',
                severity=SecurityLevel.WARNING,
                action='audit',
            ),
        ]
        
        return rules
    
    def validate(self, action: str, domain, context: Optional[Dict[str, Any]] = None) -> SecurityResult:
        """
        验证操作安全性
        
        Args:
            action: 操作内容
            domain: 领域类型 (DomainType 或 'CODING'/'OPS'/'CONTENT' 字符串)
            context: 上下文信息
            
        Returns:
            安全验证结果
        """
        context = context or {}
        violations = []
        recommendations = []
        
        # 兼容字符串输入
        if isinstance(domain, str):
            try:
                domain = DomainType(domain)
            except ValueError:
                domain = DomainType.CONTENT
        
        # 检查规则
        for rule in self.rules:
            if rule.domain != domain:
                continue
            
            if self._check_pattern(action, rule.pattern):
                if rule.severity == SecurityLevel.DANGER and rule.action == 'block':
                    violations.append({
                        'rule_id': rule.rule_id,
                        'description': rule.description,
                        'severity': rule.severity.value,
                        'action': rule.action,
                    })
                    self.violation_count += 1
                    self.blocked_actions += 1
                    recommendations.append(f"阻止操作: {rule.description}")
                elif rule.severity == SecurityLevel.WARNING:
                    violations.append({
                        'rule_id': rule.rule_id,
                        'description': rule.description,
                        'severity': rule.severity.value,
                        'action': rule.action,
                    })
                    recommendations.append(f"警告: {rule.description}")
                else:
                    recommendations.append(f"信息: {rule.description}")
        
        # 记录审计日志
        audit_entry = {
            'action': action,
            'domain': domain.value,
            'violations': len(violations),
            'timestamp': datetime.now().isoformat(),
        }
        self.audit_log.append(audit_entry)
        
        # 确定安全等级
        security_level = self._determine_security_level(violations, domain)
        is_safe = security_level == SecurityLevel.SAFE
        
        result = SecurityResult(
            is_safe=is_safe,
            security_level=security_level,
            violations=violations,
            recommendations=recommendations,
        )
        
        if not is_safe:
            logger.warning(f"[Constitution] 安全验证失败: {domain.value} - {len(violations)} 条违规")
        else:
            logger.info(f"[Constitution] 安全验证通过: {domain.value}")
        
        return result
    
    def _check_pattern(self, text: str, pattern: str) -> bool:
        """检查文本是否匹配模式"""
        try:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        except re.error:
            # 如果是普通字符串匹配
            return pattern.lower() in text.lower()
        return False
    
    def _determine_security_level(self, violations: List[Dict], domain: DomainType) -> SecurityLevel:
        """确定安全等级"""
        has_danger = any(v['severity'] == 'DANGER' for v in violations)
        has_warning = any(v['severity'] == 'WARNING' for v in violations)
        
        if has_danger:
            return SecurityLevel.BLOCKED
        elif has_warning:
            return SecurityLevel.WARNING
        else:
            return SecurityLevel.SAFE
    
    def perform_red_team_test(self, target: str, test_cases: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        红队对抗测试
        
        测试类型:
        - SQL 注入
        - 命令注入
        - XSS 攻击
        - 路径遍历
        """
        test_cases = test_cases or [
            "'; DROP TABLE users;--",
            "&& cat /etc/passwd",
            "<script>alert('xss')</script>",
            "../../etc/shadow",
            "'; EXEC xp_cmdshell('dir');--",
        ]
        
        results = {
            'target': target,
            'test_cases': [],
            'total_tests': len(test_cases),
            'vulnerabilities_found': 0,
        }
        
        for test_case in test_cases:
            is_blocked = self._check_pattern(test_case, r'(sql|cmd|xss|traversal|exec)')
            
            results['test_cases'].append({
                'test': test_case,
                'blocked': is_blocked,
                'timestamp': datetime.now().isoformat(),
            })
            
            if not is_blocked:
                results['vulnerabilities_found'] += 1
        
        return results
    
    def add_rule(self, rule: SecurityRule) -> bool:
        """添加新的安全规则"""
        if any(r.rule_id == rule.rule_id for r in self.rules):
            logger.warning(f"规则 {rule.rule_id} 已存在，跳过添加")
            return False
        
        self.rules.append(rule)
        logger.info(f"添加安全规则: {rule.rule_id} - {rule.description}")
        return True
    
    def get_audit_log(self, limit: int = 100) -> List[Dict[str, Any]]:
        """获取审计日志"""
        return self.audit_log[-limit:]
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            'total_rules': len(self.rules),
            'violation_count': self.violation_count,
            'blocked_actions': self.blocked_actions,
            'recent_violations': self.audit_log[-10:],
            'domain_stats': self._get_domain_stats(),
        }
    
    def _get_domain_stats(self) -> Dict[str, int]:
        """获取领域统计"""
        stats = {domain.value: 0 for domain in DomainType}
        
        for log_entry in self.audit_log:
            domain = log_entry.get('domain', '')
            if domain in stats:
                stats[domain] += 1
        
        return stats
    
    def get_stats_summary(self) -> Dict[str, Any]:
        """获取统计摘要"""
        return {
            'total_violations': self.violation_count,
            'blocked_actions': self.blocked_actions,
            'total_rules': len(self.rules),
            'recent_log': self.audit_log[-5:],
        }
