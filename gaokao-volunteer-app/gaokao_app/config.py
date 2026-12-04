"""
高考志愿填报助手 - 配置与常量

版本号规则：修改后顺次递增

本文件为聚合入口，所有符号从子模块导出。
"""
from __future__ import annotations

from .config_paths import *  # noqa: F401,F403  (聚合 re-export)
from .config_policy import *  # noqa: F401,F403  (聚合 re-export)
from .config_region import *  # noqa: F401,F403  (聚合 re-export)
from .config_score import *  # noqa: F401,F403  (聚合 re-export)
from .config_subject import *  # noqa: F401,F403  (聚合 re-export)
from .config_zxf import *  # noqa: F401,F403  (聚合 re-export)
