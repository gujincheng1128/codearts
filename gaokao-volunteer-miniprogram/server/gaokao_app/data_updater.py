# -*- coding: utf-8 -*-
"""高考志愿填报助手 - 联网数据更新模块（DataUpdater 组合入口）。

原本 DataUpdater 是 6043 行的单体类（119 个方法，承载 6 类数据源 + 自动补全 +
守护线程）。v3.13.74 按「数据源 / 职责」把它拆成 7 个 Mixin 子模块：

============  ===========================  ======================================
Mixin          模块                         职责
============  ===========================  ======================================
CoreMixin      data_updater_core.py         通用基建：IO / 去重 / 合并 / 统计
KzyMixin       data_updater_kzy.py          kzhiyuan.com 院校线与专业线
ChsiMixin      data_updater_chsi.py         学信网 chsi.com.cn
Gk100Mixin     data_updater_gk100.py        gk100.com
EolMixin       data_updater_eol.py          eol.cn / gaokao.cn（含全国批次）
AutoMixin      data_updater_auto.py         自动补全编排（多源接力）
WatchdogMixin  data_updater_watchdog.py     长跑守护线程 / 断点续跑
============  ===========================  ======================================

公共常量与模块级辅助函数下沉到 ``data_updater_base``。

**对外 API 零变化**：``DataUpdater`` 仍拥有全部 119 个方法（经 MRO 解析），
构造签名、方法名、返回值完全一致；调用方（``gui.py`` 九个数据管理按钮、
``tests/`` 与各类工具脚本）无需任何改动。

拆分的收益：① 单文件从 6043 行降到 8 个可导航模块；② 数据源之间物理隔离，
改 kzhiyuan 解析器不会再 diff 到学信网代码；③ 每个模块可独立 import 做单测；
④ 消除跨源误改风险。
"""
from __future__ import annotations

from .config import (  # noqa: F401  ← 同上：原模块把这些名字暴露给外部
    APP_DIR,
    CRAWL_BASE_URLS,
    DATA_FILE,
    DEFAULT_PROVINCE,
    HLJ_PROVINCE_CODE,
    HLJ_PROVINCE_ID,
    SSL_VERIFY_ENABLED,
    USER_DATA_DIR,
)
from .data_loader import save_builtin_data  # noqa: F401  ← 工具脚本经 data_updater 取用
from .data_updater_auto import AutoMixin
from .data_updater_base import *  # noqa: F401,F403  ← 向后兼容 re-export
from .data_updater_chsi import ChsiMixin
from .data_updater_core import CoreMixin
from .data_updater_eol import EolMixin
from .data_updater_gk100 import Gk100Mixin
from .data_updater_kzy import KzyMixin
from .data_updater_watchdog import WatchdogMixin


class DataUpdater(CoreMixin, KzyMixin, ChsiMixin, Gk100Mixin, EolMixin,
                  AutoMixin, WatchdogMixin):
    """多数据源高考录取数据抓取/整合器（Mixin 组合壳）。

    各能力由上面的 Mixin 提供，本类只做组合。Mixin 之间的 ``self.xxx`` 互调
    由 MRO 解析，因此沿用单一 `self` 状态（进度回调 / 取消标志 / 临时目录等）。
    """
